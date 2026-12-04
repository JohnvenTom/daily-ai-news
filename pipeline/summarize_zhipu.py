#!/usr/bin/env python3
"""Summarize fetched candidates into a video episode JSON with Zhipu GLM-4-Flash."""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
EPISODE_DIR = ROOT / "data" / "episodes"

API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
ACCENTS = ["yellow", "cyan", "magenta", "lime", "orange", "purple", "red", "blue"]
ICONS = ["chip", "coin", "rocket", "cube", "phone", "eye", "lock", "car", "chart", "robot"]

PROMPT = """你是《像素 AI 日报》的中文主编。根据给定的新闻候选列表，制作今天 8 条要闻的视频脚本。

硬性要求：
1. 只使用候选新闻中的事实，不编造数字或结论；优先选择 AI 领域重要、彼此不重复的新闻，覆盖模型/产品/开源/商业/安全/研究等不同方向。
2. 每条新闻输出：
   - title：中文标题，10-16 个字，适合做视频大标题；
   - section：2 个字分类（如 商业/开源/安全/研究/产品/资本）；
   - kicker：英文栏目词，全大写，如 NVIDIA / OPENAI / QWEN；
   - points：恰好 2 条，每条 [标签(2-4字), 说明(10-16字)]；
   - stat：{value: 不超过 4 个字符的大字数据或关键词, label: 6-10 字说明}；
   - accent：从 {accents} 中按顺序轮换；
   - icon：从 {icons} 中选最贴切的一个；
   - layout：left / right 交替；
   - narration：中文口播稿，70-95 个字，口语化、有信息量，数字读法要适合语音合成（不要用 35B、E4B 这类缩写，写成"三百五十亿"等）；
   - source_idx：该新闻在候选列表中对应的下标（从 0 开始）。
3. intro.narration：60-80 字开场，点出今天最重要的 2-3 件事，再报"八条消息，三分钟看懂"。
4. outro.narration：50-70 字收尾，概括趋势并提示明天早上八点更新。

只输出 JSON（不要 markdown 代码块），结构：
{{"intro":{{"narration":"..."}},"stories":[{{"no":"01","kicker":"...","section":"...","accent":"...","icon":"...","layout":"left","title":"...","points":[["...","..."],["...","..."]],"stat":{{"value":"...","label":"..."}},"narration":"...","source_idx":0}}],"outro":{{"narration":"..."}}}}

候选新闻：
{candidates}
"""


def call_glm(api_key: str, prompt: str, model: str = "glm-4-flash") -> str:
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6,
        },
        timeout=180,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def parse_json(raw: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start : end + 1])


def build_episode(date: str, candidates: list[dict], draft: dict) -> dict:
    stories = []
    for i, story in enumerate(draft.get("stories", [])[:8], start=1):
        idx = int(story.get("source_idx", i - 1))
        src = candidates[idx] if 0 <= idx < len(candidates) else {}
        accent = story.get("accent") if story.get("accent") in ACCENTS else ACCENTS[(i - 1) % len(ACCENTS)]
        icon = story.get("icon") if story.get("icon") in ICONS else "cube"
        stories.append(
            {
                "scene": f"s{i:02d}",
                "no": f"{i:02d}",
                "kicker": str(story.get("kicker", "AI"))[:14].upper(),
                "section": str(story.get("section", "要闻"))[:4],
                "accent": accent,
                "icon": icon,
                "layout": "right" if i % 2 == 0 else "left",
                "title": str(story.get("title", ""))[:22],
                "points": [[str(p[0])[:6], str(p[1])[:20]] for p in story.get("points", [])[:2]],
                "stat": {
                    "value": str(story.get("stat", {}).get("value", "AI"))[:5],
                    "label": str(story.get("stat", {}).get("label", "今日要闻"))[:12],
                },
                "sources": [src.get("source", "RSS")],
                "links": [src.get("link", "")],
                "narration": str(story.get("narration", "")),
            }
        )
    if len(stories) != 8:
        raise ValueError(f"model returned {len(stories)} stories, expected 8")

    day = datetime.strptime(date, "%Y-%m-%d")
    weekdays = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    return {
        "id": date,
        "series": "PIXEL AI DAILY",
        "series_cn": "像素 AI 日报",
        "date_cn": f"{day.month}月{day.day}日",
        "date_short": day.strftime("%Y.%m.%d"),
        "weekday": weekdays[day.weekday()],
        "episode_no": draft.get("episode_no", ""),
        "total_label": "8 条要闻 · 3 分钟",
        "intro": {
            "scene": "intro",
            "kicker": "DAILY BRIEF",
            "title_lines": ["像素 AI 日报", day.strftime("%m.%d")],
            "sub": "8 条要闻 · 3 分钟看完",
            "narration": draft.get("intro", {}).get("narration", ""),
        },
        "stories": stories,
        "outro": {
            "scene": "outro",
            "kicker": "TOMORROW 08:00",
            "title_lines": ["明天早上八点", "继续把 AI 世界看明白"],
            "narration": draft.get("outro", {}).get("narration", ""),
            "source_line": "SOURCE FEED // TECHCRUNCH · WIRED · HACKER NEWS · THE VERGE · THE DECODER",
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--model", default="glm-4-flash")
    args = ap.parse_args()

    api_key = os.environ.get("ZHIPU_API_KEY", "").strip()
    if not api_key:
        sys.exit("ZHIPU_API_KEY is not set; provide a curated episode JSON instead.")

    raw = json.loads((RAW_DIR / f"{args.date}.json").read_text(encoding="utf-8"))
    candidates = raw["items"][:40]
    listing = "\n".join(
        f"[{i}] {c['source']} | {c['title']} | {c['summary'][:140]}" for i, c in enumerate(candidates)
    )
    prompt = PROMPT.format(accents=ACCENTS, icons=ICONS, candidates=listing)

    draft = parse_json(call_glm(api_key, prompt, args.model))
    episode = build_episode(args.date, candidates, draft)
    out = EPISODE_DIR / f"{args.date}.json"
    out.write_text(json.dumps(episode, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
