#!/usr/bin/env python3
"""Staged daily pipeline: review (fetch+score) -> produce (tts+build+render) -> publish."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))

import store  # noqa: E402
from build_video import compute_timing  # noqa: E402
from images import prepare_episode_media  # noqa: E402

FRAMES_CACHE = ROOT / ".cache" / "hf"
RENDER_TMP = ROOT / ".cache" / "tmp"


def config() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def render_env() -> dict:
    env = os.environ.copy()
    # Use HyperFrames' pinned headless shell (faster + deterministic); only relocate caches.
    env.setdefault("HYPERFRAMES_EXTRACT_CACHE_DIR", str(FRAMES_CACHE))
    RENDER_TMP.mkdir(parents=True, exist_ok=True)
    env["TEMP"] = str(RENDER_TMP)
    env["TMP"] = str(RENDER_TMP)
    return env


def run(cmd: list, env=None, cwd=None) -> None:
    print(">>", " ".join(str(c) for c in cmd), flush=True)
    cmd = [str(c) for c in cmd]
    if os.name == "nt" and cmd[0] in ("npx", "npm"):
        cmd = ["cmd", "/c", *cmd]
    subprocess.run(cmd, check=True, env=env, cwd=cwd)


def hyperframes(args: list) -> None:
    FRAMES_CACHE.mkdir(parents=True, exist_ok=True)
    run(["npx", "hyperframes", *args, "--frames-cache-dir", str(FRAMES_CACHE)], env=render_env(), cwd=ROOT / "video")


def stage_review(date: str, provider: str | None, skip_fetch: bool, curate: bool = False) -> None:
    store.ensure_dirs()
    if not skip_fetch:
        run([sys.executable, PIPE / "fetch_news.py", "--date", date])
    cmd = [sys.executable, PIPE / "score_candidates.py", "--date", date]
    if provider:
        cmd += ["--provider", provider]
    run(cmd)
    if curate:
        cfg = config()["content"]
        run([
            sys.executable, PIPE / "curate_candidates.py", "--date", date,
            "--count", str(cfg.get("auto_curate_count", 10)),
            "--per-category", str(cfg.get("auto_curate_per_category", 2)),
        ])
    print(f"\nnext: double-click 启动.bat (web flow)")


def mix_sfx(date: str, video: Path) -> None:
    actions = ROOT / "out" / date / "sfx-actions.json"
    skill = Path.home() / ".qoder" / "skills" / "shouzhuo-sfx" / "scripts" / "render_sfx.py"
    if not actions.exists() or not skill.exists():
        print(f"sfx: skipped (actions={actions.exists()} skill={skill.exists()})")
        return
    wav = ROOT / "out" / date / "sfx.wav"
    mixed = ROOT / "out" / date / "video-sfx.mp4"
    try:
        run([sys.executable, str(skill), str(actions), "--out", str(wav),
             "--video", str(video), "--out-video", str(mixed)])
        mixed.replace(video)
        print(f"sfx: mixed -> {video}")
    except Exception as exc:
        print(f"[warn] sfx mix failed: {exc}")


def stage_produce(date: str, quality: str, workers: int, skip_render: bool, force: bool, force_render: bool) -> None:
    cfg = config()
    ep_path = store.episode_path(date)
    if not ep_path.exists():
        sys.exit(f"episode missing: {ep_path} (finish the review step first)")
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    if prepare_episode_media(ep, date):
        store.save_json(ep_path, ep)
        print("media: episode updated with local images")
    else:
        print("media: reused")

    tts_cmd = [
        sys.executable, PIPE / "tts_scenes.py", "--date", date,
        "--voice", cfg["video"]["voice"], "--rate", cfg["video"]["rate"],
    ]
    if force:
        tts_cmd.append("--force")
    run(tts_cmd)
    audio = json.loads(store.audio_manifest_path(date).read_text(encoding="utf-8"))
    timing = compute_timing(ep, audio["scenes"])

    out_dir = ROOT / "out" / date
    out_dir.mkdir(parents=True, exist_ok=True)
    bgm = ROOT / "video" / "assets" / "audio" / date / "bgm.mp3"
    bgm.parent.mkdir(parents=True, exist_ok=True)
    bgm_ok = False
    if bgm.exists() and not force:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(bgm)],
            capture_output=True, text=True,
        )
        try:
            bgm_ok = abs(float(probe.stdout.strip()) - timing["total"]) < 0.2
        except ValueError:
            bgm_ok = False
    if not bgm_ok:
        run([
            sys.executable, PIPE / "make_bgm.py", "--duration", f"{timing['total']:.2f}",
            "--out", str(bgm),
        ])
    run([sys.executable, PIPE / "build_video.py", "--date", date])
    cover = ROOT / "out" / date / "cover.jpg"
    if force or not cover.exists() or cover.stat().st_mtime < ep_path.stat().st_mtime:
        render_cover(date)
    else:
        print(f"cover: reused out/{date}/cover.jpg")
    store.append_history(history_events(ep))
    print(f"episode: {timing['total']:.1f}s · thumbnails and SRT ready")

    if not skip_render:
        out = ROOT / "out" / date / "video.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        hyperframes(["render", "--quality", quality, "--workers", str(workers),
                     "--no-browser-gpu", "--output", str(out)])
        if cfg["video"].get("sfx", True):
            mix_sfx(date, out)
        print(f"\nvideo: {out}")
    print(f"\nnext: python pipeline/run_daily.py --date {date} --stage publish")


def render_cover(date: str) -> None:
    frames = ROOT / "out" / date / "cover_frames"
    if frames.exists():
        for f in frames.glob("*.png"):
            f.unlink()
    hyperframes(["render", "--composition", "cover/cover.html", "--format", "png-sequence",
                 "--fps", "2", "--end", "0.6", "--workers", "1",
                 "--no-browser-gpu", "--output", str(frames)])
    pngs = sorted(frames.glob("*.png"))
    if not pngs:
        raise RuntimeError("cover render produced no frames")
    cover = ROOT / "out" / date / "cover.jpg"
    from PIL import Image
    img = Image.open(pngs[0]).convert("RGBA")
    bg = Image.new("RGBA", img.size, (13, 15, 38, 255))
    bg.alpha_composite(img)
    bg.convert("RGB").save(cover, "JPEG", quality=90)
    import shutil
    shutil.rmtree(frames, ignore_errors=True)
    print(f"cover: {cover}")


def history_events(ep: dict) -> list[dict]:
    events = []
    for scene in [*ep.get("stories", []), *ep.get("sections", [])]:
        if not scene.get("event_id"):
            continue
        events.append({
            "id": scene["event_id"],
            "date": ep["id"],
            "event_key": scene.get("event_key", ""),
            "title": "".join(scene.get("title_lines", [])),
            "summary": (scene.get("narration") or "")[:120],
            "sources": [s.get("name", "") for s in scene.get("sources", [])],
            "mode": ep.get("mode", "brief"),
        })
    return events


def stage_publish(date: str, yes: bool) -> None:
    import publish_bilibili

    video = ROOT / "out" / date / "video.mp4"
    if not video.exists():
        sys.exit(f"video missing: {video}")
    episode = json.loads(store.episode_path(date).read_text(encoding="utf-8"))
    publish_bilibili.publish(date, episode, video, confirm=yes)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--stage", choices=["review", "produce", "publish"], default="review")
    ap.add_argument("--provider", default=None)
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--curate", action="store_true", help="auto-pick the daily shortlist after scoring")
    ap.add_argument("--quality", default="standard", choices=["draft", "standard", "high"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--force-render", action="store_true")
    ap.add_argument("--yes", action="store_true", help="publish without an extra confirmation prompt")
    args = ap.parse_args()

    if args.stage == "review":
        stage_review(args.date, args.provider, args.skip_fetch, args.curate)
    elif args.stage == "produce":
        stage_produce(args.date, args.quality, args.workers, args.skip_render, args.force, args.force_render)
    else:
        stage_publish(args.date, args.yes)


if __name__ == "__main__":
    main()
