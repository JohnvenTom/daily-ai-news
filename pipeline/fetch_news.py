#!/usr/bin/env python3
"""Fetch AI-focused news from RSS sources, dedupe, and store a raw candidate pool."""
import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser
import requests
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"

# AI-focused feeds first; generic tech/science feeds from nocmt/dailynews as backup.
SOURCES = [
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "模型产品"),
    ("VentureBeat AI", "https://venturebeat.com/category/ai/feed/", "模型产品"),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "模型产品"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", "技术"),
    ("MIT Tech Review", "https://www.technologyreview.com/feed/", "研究"),
    ("Wired", "https://www.wired.com/feed/rss", "技术"),
    ("Reuters Tech", "https://www.reutersagency.com/feed/?best-topics=tech&post_type=best", "商业"),
    ("Hacker News", "https://hnrss.org/frontpage?points=200", "社区"),
    ("Engadget", "https://www.engadget.com/rss.xml", "产品"),
    ("The Decoder", "https://the-decoder.com/feed/", "模型产品"),
    ("Import AI", "https://importai.substack.com/feed", "研究"),
    ("机器之心", "https://www.jiqizhixin.com/rss", "中文"),
    ("IT之家", "https://www.ithome.com/rss/", "中文"),
]

AI_KEYWORDS = re.compile(
    r"\b(AI|A\.I\.|artificial intelligence|LLM|large language model|GPT|ChatGPT|Claude|Gemini|"
    r"DeepMind|OpenAI|Anthropic|Nvidia|GPU|TPU|inference|training|agent|agentic|chatbot|"
    r"foundation model|diffusion|transformer|robot|robotics|machine learning|neural|"
    r"multimodal|open[- ]source model|data center)\b|人工智能|大模型|智能体|机器人|算力|芯片",
    re.IGNORECASE,
)

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PixelAIDaily/1.0"


def extract_image(entry, link: str, html_text: str) -> str:
    for key in ("media_content", "media_thumbnail"):
        for media in entry.get(key, []) or []:
            url = media.get("url")
            if url:
                return urljoin(link, url)
    for enc in entry.get("enclosures", []) or []:
        url = enc.get("href") or enc.get("url")
        mime = enc.get("type", "")
        if url and ("image" in mime or not mime):
            return urljoin(link, url)
    for item in entry.get("links", []) or []:
        if item.get("rel") == "enclosure":
            url = item.get("href")
            if url and "image" in item.get("type", ""):
                return urljoin(link, url)
    m = re.search(r"""<img[^>]+src=["']([^"']+)""", html_text or "", re.IGNORECASE)
    return urljoin(link, m.group(1)) if m else ""


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"&[a-z]+;", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_date(entry):
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            return datetime(*parsed[:6], tzinfo=timezone.utc)
    return None


def fetch_one(name_url_cat, limit=20):
    name, url, category = name_url_cat
    try:
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=20)
        feed = feedparser.parse(resp.content)
    except Exception as exc:  # network failures are expected for individual feeds
        print(f"[skip] {name}: {exc}", file=sys.stderr)
        return []
    items = []
    for entry in feed.entries[:limit]:
        title = clean_html(entry.get("title", ""))
        raw_summary = entry.get("summary", entry.get("description", ""))
        summary = clean_html(raw_summary)
        link = entry.get("link", "")
        image = extract_image(entry, link, raw_summary)
        if not title:
            continue
        items.append(
            {
                "title": title,
                "link": link,
                "summary": summary[:600],
                "published": parse_date(entry),
                "source": name,
                "category": category,
                "image": image,
            }
        )
    return items


def similarity_key(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", title.lower())


def is_duplicate(title: str, seen: list[str]) -> bool:
    key = similarity_key(title)
    if not key:
        return True
    for other in seen:
        if key in other or other in key:
            return True
        shorter = min(len(key), len(other))
        if shorter >= 12 and len(set(key) & set(other)) / shorter > 0.82:
            return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    parser.add_argument("--hours", type=int, default=36)
    parser.add_argument("--min-items", type=int, default=40)
    args = parser.parse_args()

    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        batches = list(pool.map(fetch_one, SOURCES))

    cutoff = datetime.now(timezone.utc) - timedelta(hours=args.hours)
    seen, picked = [], []
    for batch in batches:
        for item in batch:
            if item["published"] and item["published"] < cutoff:
                continue
            if "�" in item["title"] or "�" in item["summary"]:
                continue  # broken feed encoding
            if not AI_KEYWORDS.search(item["title"] + " " + item["summary"]):
                continue
            if is_duplicate(item["title"], seen):
                continue
            seen.append(similarity_key(item["title"]))
            picked.append(item)

    picked.sort(key=lambda x: x["published"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    if len(picked) < args.min_items:
        # Source feeds can be sparse on some days; keep the pool usable anyway.
        print(f"[warn] only {len(picked)} AI candidates found", file=sys.stderr)

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / f"{args.date}.json"
    for item in picked:
        item["published"] = item["published"].isoformat() if item["published"] else None
    out.write_text(json.dumps({"date": args.date, "fetched_at": datetime.now().isoformat(), "items": picked}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(picked)} candidates -> {out}")


if __name__ == "__main__":
    main()
