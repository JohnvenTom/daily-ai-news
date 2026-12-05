#!/usr/bin/env python3
"""Sentence-level narration: synth each sentence separately, concat with gaps, record timings."""
import argparse
import asyncio
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import edge_tts
import yaml

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "video" / "assets" / "audio"
EPISODE_DIR = ROOT / "data" / "episodes"

GAP_SEC = 0.12


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?；;])", text.strip())
    merged: list[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if merged and len(part) < 8:
            merged[-1] += part
        else:
            merged.append(part)
    return merged or [text.strip()]


def probe(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


async def synth(text: str, voice: str, rate: str, out: Path) -> None:
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(out))
            if out.exists() and out.stat().st_size > 800:
                return
        except Exception as exc:
            print(f"[retry {attempt + 1}] {out.name}: {exc}", file=sys.stderr)
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"edge-tts failed: {text[:20]}")


def silence(gap_file: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
         "-t", str(GAP_SEC), "-c:a", "libmp3lame", "-b:a", "64k", str(gap_file)],
        check=True,
    )


def concat(parts: list[Path], out: Path, gap_file: Path) -> None:
    if len(parts) == 1:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(parts[0]), "-c:a", "libmp3lame", "-b:a", "128k", str(out)], check=True)
        return
    inputs = []
    for i, part in enumerate(parts):
        inputs += ["-i", str(part)]
        if i < len(parts) - 1:
            inputs += ["-i", str(gap_file)]
    labels = "".join(f"[{i}:a]" for i in range(len(inputs) // 2))
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex",
         f"{labels}concat=n={len(inputs) // 2}:v=0:a=1[out]", "-map", "[out]",
         "-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "128k", str(out)],
        check=True,
    )


async def build_scene(text: str, voice: str, rate: str, sid: str, date: str, tmp: Path) -> dict:
    sentences = split_sentences(text)
    files = []
    durations = []
    for i, sentence in enumerate(sentences):
        path = tmp / f"{sid}-{i}.mp3"
        await synth(sentence, voice, rate, path)
        files.append(path)
        durations.append(probe(path))

    gap_file = tmp / "gap.mp3"
    silence(gap_file)
    scene_dir = AUDIO_DIR / date
    scene_dir.mkdir(parents=True, exist_ok=True)
    out = scene_dir / f"{sid}.mp3"
    concat(files, out, gap_file)

    spans = []
    cursor = 0.0
    for sentence, dur in zip(sentences, durations):
        spans.append({"text": sentence, "start": round(cursor, 3), "end": round(cursor + dur, 3)})
        cursor += dur + GAP_SEC
    return {
        "file": f"assets/audio/{date}/{out.name}",
        "duration": round(probe(out), 3),
        "voice": voice,
        "sentences": spans,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--voice-en", default=None)
    ap.add_argument("--rate", default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    ep = json.loads((EPISODE_DIR / f"{args.date}.json").read_text(encoding="utf-8"))
    scenes = [ep["intro"], *ep.get("stories", []), *ep.get("sections", []), ep["outro"]]
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    voice = args.voice or cfg["video"]["voice"]
    voice_en = args.voice_en or cfg["video"].get("voice_en", "en-US-AriaNeural")
    rate = args.rate or cfg["video"]["rate"]
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    tmp = AUDIO_DIR / args.date / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)

    manifest_path = EPISODE_DIR / f"{args.date}.audio.json"
    old = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    old_scenes = old.get("scenes", {})
    manifest = {"date": args.date, "voice": voice, "rate": rate, "gap": GAP_SEC, "scenes": {}}

    async def run():
        for scene in scenes:
            sid = scene["scene"]
            cjk = len(re.findall(r"[一-鿿]", scene["narration"]))
            latin = len(re.findall(r"[A-Za-z]", scene["narration"]))
            scene_voice = voice if cjk >= latin * 0.6 else voice_en
            digest = hashlib.sha1(f"{scene_voice}|{rate}|{scene['narration']}".encode("utf-8")).hexdigest()
            prev = old_scenes.get(sid, {})
            audio_file = AUDIO_DIR / args.date / f"{sid}.mp3"
            if not args.force and prev.get("hash") == digest and audio_file.exists():
                manifest["scenes"][sid] = prev
                print(f"{sid}: reused ({prev.get('duration', 0):.2f}s)")
                continue
            entry = await build_scene(scene["narration"], scene_voice, rate, sid, args.date, tmp)
            entry["hash"] = digest
            manifest["scenes"][sid] = entry
            print(f"{sid}: {entry['duration']:.2f}s / {len(entry['sentences'])} sentences")

    try:
        asyncio.run(run())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(s["duration"] for s in manifest["scenes"].values())
    print(f"narration total: {total:.1f}s -> {manifest_path}")


if __name__ == "__main__":
    main()
