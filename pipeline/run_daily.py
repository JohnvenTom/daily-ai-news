#!/usr/bin/env python3
"""One-shot daily pipeline: fetch -> (summarize) -> tts -> bgm -> build -> (render)."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
sys.path.insert(0, str(PIPE))
from build_video import compute_timing  # noqa: E402


def run(cmd: list[str]) -> None:
    print(">>", " ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--skip-fetch", action="store_true")
    ap.add_argument("--skip-summarize", action="store_true", help="use the curated episode JSON as-is")
    ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--quality", default="standard", choices=["draft", "standard", "high"])
    args = ap.parse_args()

    date = args.date
    if not args.skip_fetch:
        run([sys.executable, PIPE / "fetch_news.py", "--date", date])
    if not args.skip_summarize:
        if not os.environ.get("ZHIPU_API_KEY"):
            sys.exit("ZHIPU_API_KEY missing: curate data/episodes/<date>.json and pass --skip-summarize.")
        run([sys.executable, PIPE / "summarize_zhipu.py", "--date", date])

    episode_path = ROOT / "data" / "episodes" / f"{date}.json"
    if not episode_path.exists():
        sys.exit(f"episode JSON missing: {episode_path}")

    # Re-render audio every run; narration edits always take effect.
    run([sys.executable, PIPE / "tts_scenes.py", "--date", date])

    ep = json.loads(episode_path.read_text(encoding="utf-8"))
    audio = json.loads((ROOT / "data" / "episodes" / f"{date}.audio.json").read_text(encoding="utf-8"))
    timing = compute_timing(ep, audio["scenes"])
    run([
        sys.executable, PIPE / "make_bgm.py",
        "--duration", f"{timing['total']:.2f}",
        "--out", str(ROOT / "video" / "assets" / "audio" / "bgm.mp3"),
    ])
    run([sys.executable, PIPE / "build_video.py", "--date", date])

    print(f"\npreview: cd video && npx hyperframes preview")
    print(f"episode total: {timing['total']:.1f}s")

    if not args.skip_render:
        out = ROOT / "out" / f"{date}.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["npx", "hyperframes", "render", "--quality", args.quality, "--output", str(out)],
            cwd=ROOT / "video", check=True,
        )


if __name__ == "__main__":
    main()
