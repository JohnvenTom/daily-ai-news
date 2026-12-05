#!/usr/bin/env python3
"""Write an episode script for exactly the user-selected items, keeping each item's AI layout."""
import re
import sys
from datetime import datetime

from llm import ask_json, available, config

ICONS = ["chip", "coin", "rocket", "cube", "phone", "eye", "lock", "car", "chart", "robot"]
ACCENTS = ["yellow", "cyan", "magenta", "lime", "orange", "purple", "red", "blue"]
CATEGORY_ICON = {
    "模型": "cube", "产品": "phone", "开源": "rocket", "商业": "coin", "安全": "lock",
    "研究": "eye", "资本": "coin", "工业": "car", "医疗": "phone", "芯片": "chip",
}
LAYOUT_LABEL = {"image": "图文", "data": "数据", "text": "文字", "quote": "引用"}

SYSTEM = "你是《像素 AI 日报》的主编兼配音撰稿人，只输出 JSON。"

KICKER = {
    "模型": "MODEL", "产品": "PRODUCT", "开源": "OPEN SOURCE", "商业": "BUSINESS",
    "安全": "SECURITY", "研究": "RESEARCH", "芯片": "CHIP", "医疗": "HEALTH",
    "工业": "INDUSTRY", "资本": "CAPITAL", "其他": "AI",
}


def _split_title(title: str) -> list[str]:
    title = re.sub(r"\s+", " ", (title or "").strip())
    if not title:
        return [""]

    def width(ch: str) -> float:
        return 1.0 if "一" <= ch <= "鿿" else 0.55

    def split_chars(text: str, limit: float) -> list[str]:
        lines, cur, curw = [], "", 0.0
        for ch in text:
            cw = width(ch)
            if cur and curw + cw > limit:
                lines.append(cur.strip())
                cur, curw = "", 0.0
            cur += ch
            curw += cw
        if cur.strip():
            lines.append(cur.strip())
        return lines

    if " " in title:
        lines, cur, curw = [], "", 0.0
        for token in title.split(" "):
            tw = sum(width(c) for c in token)
            if tw > 9:
                if cur:
                    lines.append(cur)
                    cur, curw = "", 0.0
                lines.extend(split_chars(token, 9))
                continue
            sep = 0.5 if cur else 0.0
            if cur and curw + sep + tw > 9:
                lines.append(cur)
                cur, curw = token, tw
            else:
                cur = (cur + " " + token).strip()
                curw += sep + tw
        if cur:
            lines.append(cur)
    else:
        lines = split_chars(title, 9)
    return lines[:3] if len(lines) <= 3 else lines[:2] + [" ".join(lines[2:])]



def _clauses(text: str) -> list[str]:
    parts = re.split(r"(?<=[，。；！？,;!?])", (text or "").strip())
    out = []
    for part in parts:
        part = part.strip().strip("，。；！？,;!? ").strip()
        if part:
            out.append(part)
    return out


def _narration(summary: str) -> str:
    text = (summary or "").strip()
    if text and text[-1] not in "。！？.!?":
        text += "。"
    if len(text) <= 120:
        return text
    clauses = _clauses(text)
    out = ""
    for clause in clauses:
        candidate = f"{out}，{clause}" if out else clause
        if len(candidate) > 118:
            break
        out = candidate
    return (out + "。") if out else text[:118] + "。"

def _local_draft(date: str, selected: list[dict]) -> dict:
    """Template writer used when no LLM key is configured (real summaries, no fabrication)."""
    day = datetime.strptime(date, "%Y-%m-%d")
    stories = []
    for item in selected:
        title = item.get("title") or item.get("title_cn") or item.get("title_original", "")
        lines = _split_title(title)
        summary = item.get("summary_cn") or item.get("summary") or title
        cat = item.get("category", "其他")
        layout = item.get("layout", "text")
        filler = {"报道称", "据悉", "消息称", "OpenAI 表示", "OpenAI 称", "公司表示", "官方表示"}
        points = []
        for clause in _clauses(summary):
            if len(points) >= (2 if layout == "text" else 1):
                break
            if clause in filler or len(clause) < 6:
                continue
            if len(clause) <= 24 and re.search(r"(称|表示|指出|报告称)$", clause):
                continue
            if len(clause) <= 38:
                points.append(["要点" if not points else "进展", clause])
        if not points:
            points = [["要点", title if len(title) <= 38 else "详见本期口播"]]
        stories.append({
            "kicker": KICKER.get(cat, "AI"),
            "section": cat,
            "title_lines": lines,
            "points": points,
            "narration": _narration(summary),
        })
    first = (selected[0].get("title_cn") or selected[0].get("title_original", ""))[:24] if selected else ""
    return {
        "intro": {"narration": f"晚上好，今天是{day.month}月{day.day}日，这里是像素 AI 日报。本期共 {len(selected)} 条要闻，我们直接开始。"},
        "stories": stories,
        "outro": {"narration": "以上就是今天的像素 AI 日报。开源、资本与安全仍在快速变化。明晚七点，继续把 AI 世界看明白。"},
        "publish": {
            "title": f"AI日报 {day.month}月{day.day}日｜{first} 等 {len(selected)} 条",
            "summary": "；".join(s[:60] for s in (x["narration"] for x in stories[:3])),
            "tags": ["AI", "人工智能", "大模型", "AI日报", "科技"],
        },
    }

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
            points.append([str(p[0])[:6], str(p[1])[:40]])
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
    if available():
        prompt = PROMPT.format(date=date, items="\n".join(listing), count=len(selected))
        draft = ask_json(SYSTEM, prompt, role="writer", temperature=0.6)
    else:
        draft = _local_draft(date, selected)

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
