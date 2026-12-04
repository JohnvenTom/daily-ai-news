#!/usr/bin/env python3
"""Publish the finished episode to Bilibili (explicit confirmation required)."""
import asyncio
import json
import sys
from pathlib import Path

import yaml
from bilibili_api import Credential, video_uploader

ROOT = Path(__file__).resolve().parent.parent
SECRETS = ROOT / "secrets" / "bilibili.json"


def load_credential() -> Credential:
    import os

    data = {}
    if SECRETS.exists():
        data = json.loads(SECRETS.read_text(encoding="utf-8"))
    sessdata = os.environ.get("BILI_SESSDATA") or data.get("sessdata")
    bili_jct = os.environ.get("BILI_JCT") or data.get("bili_jct")
    buvid3 = os.environ.get("BILI_BUVID3") or data.get("buvid3")
    buvid4 = os.environ.get("BILI_BUVID4") or data.get("buvid4", "")
    if not (sessdata and bili_jct):
        sys.exit(
            "missing Bilibili credentials. Create secrets/bilibili.json with "
            '{"sessdata":"...","bili_jct":"...","buvid3":"..."} '
            "(export from a logged-in browser; SESSDATA and bili_jct are HttpOnly cookies)."
        )
    return Credential(sessdata=sessdata, bili_jct=bili_jct, buvid3=buvid3, buvid4=buvid4)


def build_desc(ep: dict, date: str) -> str:
    parts = []
    summary = (ep.get("publish") or {}).get("summary") or ep.get("intro", {}).get("narration", "")
    parts.append(summary.strip())
    timeline_path = ROOT / "data" / "episodes" / f"{date}.comment.txt"
    if timeline_path.exists():
        parts.append("⏱ 时间轴\n" + timeline_path.read_text(encoding="utf-8").strip())
    links = []
    for scene in [*ep.get("stories", []), *ep.get("sections", [])]:
        for src in scene.get("sources", []):
            if src.get("link"):
                links.append(f"- {src.get('name', '')}: {src['link']}")
    if links:
        parts.append("📎 来源\n" + "\n".join(dict.fromkeys(links)))
    parts.append(f"像素 AI 日报 · 每天 19:00 更新")
    return "\n\n".join(parts)[:1900]


def publish(date: str, episode: dict, video: Path, confirm: bool = False) -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    bcfg = cfg["publish"]["bilibili"]
    pub = episode.get("publish") or {}
    title = (pub.get("title") or f"AI日报 {episode.get('date_cn', date)}")[:80]
    desc = build_desc(episode, date)
    tags = [t for t in (pub.get("tags") or []) if t][:10] or bcfg["tags"]
    cover = ROOT / "out" / f"{date}-cover.jpg"

    print("Bilibili upload plan")
    print(f"  video : {video}")
    print(f"  cover : {cover if cover.exists() else '(none)'}")
    print(f"  title : {title}")
    print(f"  tags  : {', '.join(tags)}")
    print(f"  tid   : {bcfg['tid']} · 原创={bcfg['copyright']} · 禁止转载={bcfg['no_reprint']}")
    if not confirm:
        sys.exit("Refusing to publish without --yes (explicit confirmation required).")

    async def run():
        cred = load_credential()
        meta = video_uploader.VideoMeta(
            tid=int(bcfg["tid"]),
            title=title,
            desc=desc,
            cover=str(cover) if cover.exists() else "",
            tags=tags,
            original=bool(bcfg["copyright"]),
            no_reprint=bool(bcfg["no_reprint"]),
        )
        page = video_uploader.VideoUploaderPage(path=str(video), title=title)
        uploader = video_uploader.VideoUploader([page], meta, cred, cover=str(cover) if cover.exists() else "")
        result = await uploader.start()
        print("uploaded:", result.get("bvid") or result)

    asyncio.run(run())


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()
    ep = json.loads((ROOT / "data" / "episodes" / f"{args.date}.json").read_text(encoding="utf-8"))
    publish(args.date, ep, ROOT / "out" / f"{args.date}.mp4", confirm=args.yes)
