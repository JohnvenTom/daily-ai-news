#!/usr/bin/env python3
"""Generate narration audio per scene with edge-tts and record durations."""
import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

import edge_tts

ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = ROOT / "video" / "assets" / "audio"
EPISODE_DIR = ROOT / "data" / "episodes"


def probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


async def synth(text: str, voice: str, rate: str, out: Path) -> None:
    for attempt in range(3):
        try:
            await edge_tts.Communicate(text, voice, rate=rate).save(str(out))
            if out.exists() and out.stat().st_size > 1000:
                return
        except Exception as exc:
            print(f"[retry {attempt + 1}] {out.name}: {exc}", file=sys.stderr)
            await asyncio.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"edge-tts failed for {out.name}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--voice", default="zh-CN-YunxiNeural")
    ap.add_argument("--rate", default="+8%")
    args = ap.parse_args()

    episode = json.loads((EPISODE_DIR / f"{args.date}.json").read_text(encoding="utf-8"))
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    scenes = [episode["intro"], *episode["stories"], episode["outro"]]
    manifest = {"date": args.date, "voice": args.voice, "rate": args.rate, "scenes": {}}

    async def run():
        for scene in scenes:
            sid = scene["scene"]
            out = AUDIO_DIR / f"{args.date}-{sid}.mp3"
            await synth(scene["narration"], args.voice, args.rate, out)
            manifest["scenes"][sid] = {
                "file": f"assets/audio/{out.name}",
                "duration": round(probe_duration(out), 3),
                "text": scene["narration"],
            }
            print(f"{sid}: {manifest['scenes'][sid]['duration']:.2f}s")

    asyncio.run(run())
    manifest_path = EPISODE_DIR / f"{args.date}.audio.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(s["duration"] for s in manifest["scenes"].values())
    print(f"narration total: {total:.1f}s -> {manifest_path}")


if __name__ == "__main__":
    main()
