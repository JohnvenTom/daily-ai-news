#!/usr/bin/env python3
"""Write an episode script for exactly the user-selected items, keeping each item's AI layout."""
import sys
from datetime import datetime

from llm import ask_json, config

ICONS = ["chip", "coin", "rocket", "cube", "phone", "eye", "lock", "car", "chart", "robot"]
ACCENTS = ["yellow", "cyan", "magenta", "lime", "orange", "purple", "red", "blue"]
CATEGORY_ICON = {
    "模型": "cube", "产品": "phone", "开源": "rocket", "商业": "coin", "安全": "lock",
    "研究": "eye", "资本": "coin", "工业": "car", "医疗": "phone", "芯片": "chip",
}
LAYOUT_LABEL = {"image": "图文", "data": "数据", "text": "文字", "quote": "引用"}

SYSTEM = "你是《像素 AI 日报》的主编兼配音撰稿人，只输出 JSON。"

PROMPT = """今天是 {date}。以下是用户手动筛选、按播放顺序排好的 {count} 条新闻（版式已由系统基于内容确定，不要更改）：
{items}

请写今天的日报脚本。数字必须写成中文读法（如“三百五十亿”“二零二七年”），不要出现 35B、E4B 这类缩写；英文模型名保留。

输出 JSON：
{{"intro":{{"narration":"60-100 字开场，点出最重要的 2-3 件事，并带出共 {count} 条消息"}},
"stories":[{{"kicker":"英文栏目词，全大写","section":"2 字分类","title_lines":["第一行","第二行"],"points":[["标签","说明"]],"narration":"60-100 字口播稿"}}],
"outro":{{"narration":"50-70 字收尾，概括趋势并提示明晚七点更新"}},
"publish":{{"title":"不超过 80 字的 B 站标题，含日期与 2 个亮点","summary":"80-120 字简介","tags":["AI","人工智能","大模型","AI日报","科技"]}}}}

要求：
- stories 顺序与入选顺序一致，数量必须正好 {count} 条；
- title_lines 每行 4-9 个字，两行加起来能独立成标题；
- points 条数按版式来：图文/数据 1-2 条，文字 2-3 条，引用 1 条；label 2-4 字，说明 8-16 字；
- 每条 narration 只讲这条新闻，不要重复开头结尾；
- 历史标记为“跟进”的新闻，口播要体现“此前报道过、今天有新进展”。"""


def _clean_story(story: dict, item: dict, idx: int) -> dict:
    title_lines = [str(x).strip() for x in (story.get("title_lines") or []) if str(x).strip()]
    if not title_lines:
        title_lines = [item.get("title_cn") or item.get("title_original", "")]
    points = []
    for p in (story.get("points") or [])[:3]:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            points.append([str(p[0])[:6], str(p[1])[:24]])
    if not points:
        points = [["要点", item.get("summary_cn", "")[:20]]]
    layout = item.get("layout", "text")
    return {
        "title_lines": title_lines[:3],
        "title": "".join(title_lines),
        "points": points,
        "kicker": str(story.get("kicker", "AI"))[:14].upper(),
        "section": str(story.get("section", item.get("category", "要闻")))[:4],
        "narration": str(story.get("narration", "")),
        "layout": layout,
        "stat": item.get("stat") or {"value": "", "label": "", "bars": []},
        "quote": item.get("quote") or {"text": "", "who": ""},
        "image_url": item.get("image_url", ""),
        "image": "",
        "icon": item.get("icon") if item.get("icon") in ICONS else CATEGORY_ICON.get(item.get("category"), ICONS[idx % len(ICONS)]),
        "accent": ACCENTS[idx % len(ACCENTS)],
    }


def generate_brief(date: str, ep_no: str, selected: list[dict]) -> dict:
    cfg = config()
    listing = []
    for i, item in enumerate(selected, 1):
        flag = "跟进" if item.get("history_update") else "新事件"
        layout = LAYOUT_LABEL.get(item.get("layout", "text"), "文字")
        listing.append(
            f"{i}. 标题:{item.get('title_cn') or item.get('title_original')} | 分类:{item.get('category')} | "
            f"版式:{layout} | 概要:{item.get('summary_cn')} | 历史:{flag} | "
            f"来源:{','.join(s.get('name','') for s in item.get('sources', []))}"
        )
    prompt = PROMPT.format(date=date, items="\n".join(listing), count=len(selected))
    draft = ask_json(SYSTEM, prompt, role="writer", temperature=0.6)

    day = datetime.strptime(date, "%Y-%m-%d")
    weekdays = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
    ep = {
        "id": date,
        "series": "PIXEL AI DAILY",
        "series_cn": "像素 AI 日报",
        "date_cn": f"{day.month}月{day.day}日",
        "date_short": day.strftime("%Y.%m.%d"),
        "weekday": weekdays[day.weekday()],
        "episode_no": ep_no,
        "intro": {
            "scene": "intro",
            "kicker": "DAILY BRIEF",
            "title_lines": ["像素 AI 日报", day.strftime("%m.%d")],
            "narration": str(draft.get("intro", {}).get("narration", "")),
        },
        "stories": [],
        "outro": {
            "scene": "outro",
            "kicker": "TOMORROW 19:00",
            "title_lines": ["明晚七点", "继续把 AI 世界看明白"],
            "narration": str(draft.get("outro", {}).get("narration", "")),
            "source_line": "",
        },
        "publish": {},
    }

    stories = draft.get("stories", [])
    if len(stories) != len(selected):
        raise RuntimeError(f"writer returned {len(stories)} stories for {len(selected)} selections")
    for i, (item, story) in enumerate(zip(selected, stories), 1):
        clean = _clean_story(story, item, i - 1)
        sources = item.get("sources") or [{"name": item.get("source", ""), "link": item.get("link", "")}]
        ep["stories"].append({
            "scene": f"s{i:02d}",
            "no": f"{i:02d}",
            "sources": sources,
            "source_count": len([s for s in sources if s.get("link")]),
            "history_update": bool(item.get("history_update")),
            "event_id": item.get("event_id", ""),
            "event_key": item.get("event_key", ""),
            **clean,
        })

    names = sorted({s.get("name", "") for st in ep["stories"] for s in st["sources"] if s.get("name")})
    ep["outro"]["source_line"] = "SOURCE // " + " · ".join(names)
    pub = draft.get("publish", {})
    ep["publish"] = {
        "title": str(pub.get("title", ""))[:80],
        "summary": str(pub.get("summary", ""))[:300],
        "tags": [str(t)[:20] for t in (pub.get("tags") or cfg["publish"]["bilibili"]["tags"])][:10],
    }
    return ep


if __name__ == "__main__":
    sys.exit("use app.py / run_daily.py to generate episodes")
