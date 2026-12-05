#!/usr/bin/env python3
"""Download and crop news images for adaptive layouts."""
import io
import re
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "video" / "assets" / "images"
SIZE = (960, 540)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def _og_image(url: str) -> str:
    try:
        html = requests.get(url, headers={"User-Agent": UA}, timeout=20).text
    except requests.RequestException:
        return ""
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html, re.I)
    if not m:
        m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html, re.I)
    return m.group(1) if m else ""


def _download(url: str, dest: Path) -> bool:
    try:
        resp = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        resp.raise_for_status()
        img = Image.open(io.BytesIO(resp.content))
        img = img.convert("RGB")
        w, h = img.size
        target = SIZE[0] / SIZE[1]
        if w / h > target:
            new_w = int(h * target)
            left = (w - new_w) // 2
            img = img.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target)
            top = (h - new_h) // 2
            img = img.crop((0, top, w, top + new_h))
        img = img.resize(SIZE, Image.LANCZOS)
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.save(dest, "JPEG", quality=86)
        return True
    except Exception:
        return False


def prepare_episode_media(ep: dict, date: str) -> bool:
    """Download images for image-layout stories. Returns True if the episode was modified."""
    changed = False
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    for scene in ep.get("stories", []):
        if scene.get("layout") != "image":
            continue
        date_dir = IMG_DIR / date
        date_dir.mkdir(parents=True, exist_ok=True)
        dest = date_dir / f"{scene.get('no', '00')}.jpg"
        rel = f"assets/images/{date}/{dest.name}"
        if dest.exists():
            if scene.get("image") != rel:
                scene["image"] = rel
                changed = True
            continue
        ok = False
        if scene.get("image_url"):
            ok = _download(scene["image_url"], dest)
        if not ok:
            for src in scene.get("sources", [])[:3]:
                link = src.get("link")
                if not link:
                    continue
                og = _og_image(link)
                if og and _download(og, dest):
                    ok = True
                    break
        if ok:
            scene["image"] = rel
        else:
            scene["layout"] = "data" if (scene.get("stat") or {}).get("value") else (
                "quote" if (scene.get("quote") or {}).get("text") else "text"
            )
        changed = True
    return changed
