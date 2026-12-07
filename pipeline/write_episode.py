#!/usr/bin/env python3
"""Write an episode script for exactly the user-selected items, keeping each item's AI layout."""
import itertools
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


TITLE_CAPS = {"text": 8.4, "image": 10.4, "quote": 9.9}
SPACE_WIDTH = 0.3
CLOSING = "，。；：、！？）》」』”’…·,.;:!?)]}"
OPENING = "“‘（《「『([{"
BAD_BREAK_START = set("与和及在将把对为从向的地得")
BAD_BREAK_END = set("与和及的地得在")


def _char_width(ch: str) -> float:
    return 1.0 if "一" <= ch <= "鿿" else 0.55


def _title_tokens(title: str) -> list[dict]:
    title = re.sub(r"\s+", " ", (title or "").strip())
    toks, i, gap = [], 0, False
    while i < len(title):
        ch = title[i]
        if ch == " ":
            gap, i = True, i + 1
            continue
        if ch.isascii() and (ch.isalnum() or ch in ".+-×%/&':_"):
            j = i
            while j < len(title) and title[j].isascii() and (title[j].isalnum() or title[j] in ".+-×%/&':_"):
                j += 1
            while j < len(title) and title[j] in CLOSING:
                j += 1
            text = title[i:j]
        elif ch in OPENING:
            text, j = ch, i + 1
        else:
            j = i + 1
            while j < len(title) and title[j] in CLOSING:
                j += 1
            text = title[i:j]
        toks.append({"text": text, "w": sum(_char_width(c) for c in text), "gap": gap})
        gap, i = False, j
    merged: list[dict] = []
    for tok in toks:
        if merged and all(c in OPENING for c in merged[-1]["text"]):
            merged[-1]["text"] += tok["text"]
            merged[-1]["w"] += tok["w"]
        else:
            merged.append(tok)
    return merged


def _line_width(toks: list[dict], start: int, end: int) -> float:
    width = sum(t["w"] for t in toks[start:end])
    width += SPACE_WIDTH * sum(1 for t in toks[start + 1:end] if t["gap"])
    return width


def _line_text(toks: list[dict], start: int, end: int) -> str:
    out = ""
    for idx in range(start, end):
        if idx > start and toks[idx]["gap"]:
            out += " "
        out += toks[idx]["text"]
    return out


def _break_penalty(toks: list[dict], cut: int) -> float:
    nxt, prev = toks[cut]["text"], toks[cut - 1]["text"]
    pen = 0.0
    if nxt[0] in BAD_BREAK_START:
        pen += 0.6
    if prev[-1] in BAD_BREAK_END:
        pen += 0.6
    if "一" <= prev[-1] <= "鿿" and "一" <= nxt[0] <= "鿿":
        pen += 0.35
    return pen


def _balanced_split(toks: list[dict], lines: int):
    n = len(toks)
    best = None
    for cuts in itertools.combinations(range(1, n), lines - 1):
        bounds = (0, *cuts, n)
        widths = [_line_width(toks, bounds[k], bounds[k + 1]) for k in range(lines)]
        peak = max(widths)
        mean = sum(widths) / lines
        spread = sum((w - mean) ** 2 for w in widths)
        penalty = sum(_break_penalty(toks, cut) for cut in cuts)
        key = (round(peak + penalty, 3), round(spread, 3))
        if best is None or key < best[0]:
            best = (key, cuts)
    return best


def _split_title(title: str, layout: str = "text") -> list[str]:
    toks = _title_tokens(title)
    if not toks:
        return [""]
    cap = TITLE_CAPS.get(layout, 9.5)
    bounds = None
    for lines in range(1, min(3, len(toks)) + 1):
        (peak, _spread), cuts = _balanced_split(toks, lines)
        bounds = (0, *cuts, len(toks))
        if peak <= cap:
            break
    bounds = bounds or (0, len(toks))
    return [_line_text(toks, bounds[k], bounds[k + 1]) for k in range(len(bounds) - 1)]



def _clauses(text: str) -> list[str]:
    parts = re.split(r"(?<=[，。；！？,;!?])", (text or "").strip())
    out = []
    for part in parts:
        part = part.strip().strip("，。；！？,;!? ").strip()
        if part:
            out.append(part)
    return out


DANGLING = ("称", "表示", "显示", "指出", "认为", "说", "宣布", "发布", "计划", "预计", "警告", "要求", "后", "时", "之后", "之前")


def _narration(summary: str, max_chars: int = 118) -> str:
    text = (summary or "").strip()
    if text and text[-1] not in "。！？.!?":
        text += "。"
    if len(text) <= max_chars:
        return text
    clauses = _clauses(text)
    out = ""
    for clause in clauses:
        candidate = f"{out}，{clause}" if out else clause
        if out and len(candidate) > max_chars:
            if out.endswith(DANGLING):
                out = candidate
            break
        out = candidate
    return (out + "。") if out else text[:max_chars] + "。"

def _pick_highlights(selected: list[dict], count: int = 3) -> list[dict]:
    ordered = sorted(selected, key=lambda x: -float(x.get("heat") or 0))

    def entry(item: dict) -> dict:
        return {
            "category": item.get("category") or "其他",
            "title": item.get("title_cn") or item.get("title_original", ""),
            "cid": item.get("cid", ""),
        }

    def ident(item: dict) -> str:
        return str(item.get("cid") or item.get("event_id") or item.get("title_cn") or "")

    picked, seen_cats, seen_ids = [], set(), set()
    for item in ordered:
        if len(picked) >= count:
            break
        cat, key = item.get("category") or "其他", ident(item)
        if cat in seen_cats or key in seen_ids:
            continue
        picked.append(entry(item))
        seen_cats.add(cat)
        seen_ids.add(key)
    for item in ordered:
        if len(picked) >= count:
            break
        key = ident(item)
        if key in seen_ids:
            continue
        picked.append(entry(item))
        seen_ids.add(key)
    return picked


def _local_draft(date: str, selected: list[dict]) -> dict:
    """Template writer used when no LLM key is configured (real summaries, no fabrication)."""
    day = datetime.strptime(date, "%Y-%m-%d")
    max_chars = int(config()["content"].get("narration_max_chars", 118))
    stories = []
    for item in selected:
        title = item.get("title") or item.get("title_cn") or item.get("title_original", "")
        cat = item.get("category", "其他")
        layout = item.get("layout", "text")
        lines = _split_title(title, layout)
        summary = item.get("summary_cn") or item.get("summary") or title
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
            "narration": _narration(summary, max_chars),
        })
    first = (selected[0].get("title_cn") or selected[0].get("title_original", ""))[:24] if selected else ""
    highlights = _pick_highlights(selected)
    intro_narration = f"{day.month}月{day.day}日像素 AI 日报，本期 {len(selected)} 条。先看三条重点，下面快速展开。"
    if not highlights:
        intro_narration = f"{day.month}月{day.day}日像素 AI 日报，本期 {len(selected)} 条，我们直接开始。"
    return {
        "intro": {"narration": intro_narration},
        "stories": stories,
        "outro": {"narration": "以上就是今天的像素 AI 日报。明晚七点见。"},
        "publish": {
            "title": f"AI日报 {day.month}月{day.day}日｜{first} 等 {len(selected)} 条",
            "summary": "；".join(s[:60] for s in (x["narration"] for x in stories[:3])),
            "tags": ["AI", "人工智能", "大模型", "AI日报", "科技"],
        },
    }

PROMPT = """今天是 {date}。以下是用户手动筛选、按播放顺序排好的 {count} 条新闻（版式已由系统基于内容确定，不要更改）：
{items}

今日重点（按热度排序并做了分类去重，开场必须覆盖）：
{highlights}

请写今天的日报脚本。数字必须写成中文读法（如“三百五十亿”“二零二七年”），不要出现 35B、E4B 这类缩写；英文模型名保留。

输出 JSON：
{{"intro":{{"narration":"40-70 字开场，用一句话总括“今日重点”中的事件，再带出共 {count} 条消息"}},
"stories":[{{"kicker":"英文栏目词，全大写","section":"2 字分类","title_lines":["第一行","第二行"],"points":[["标签","说明"]],"narration":"45-70 字口播稿，一句话讲清，节奏快"}}],
"outro":{{"narration":"50-70 字收尾，概括趋势并提示明晚七点更新"}},
"publish":{{"title":"不超过 80 字的 B 站标题，含日期与 2 个亮点","summary":"80-120 字简介","tags":["AI","人工智能","大模型","AI日报","科技"]}}}}

要求：
- stories 顺序与入选顺序一致，数量必须正好 {count} 条；
- title_lines 每行 4-9 个字，两行加起来能独立成标题；
- points 条数按版式来：图文/数据 1-2 条，文字 2-3 条，引用 1 条；label 2-4 字，说明 8-16 字；
- 每条 narration 只讲这条新闻，不要重复开头结尾；
- 历史标记为“跟进”的新闻，口播要体现“此前报道过、今天有新进展”。"""


def _clean_story(story: dict, item: dict, idx: int) -> dict:
    layout = item.get("layout", "text")
    full_title = item.get("title_cn") or item.get("title_original", "")
    title_lines = _split_title(full_title, layout)
    points = []
    for p in (story.get("points") or [])[:3]:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            points.append([str(p[0])[:6], str(p[1])[:40]])
    if not points:
        points = [["要点", item.get("summary_cn", "")[:20]]]
    return {
        "title_lines": title_lines[:3],
        "title": full_title,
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
    highlights = _pick_highlights(selected)
    if available():
        hl_text = "\n".join(f"{i}. [{h['category']}] {h['title']}" for i, h in enumerate(highlights, 1))
        prompt = PROMPT.format(
            date=date, items="\n".join(listing), count=len(selected), highlights=hl_text or "（无）"
        )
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
            "highlights": highlights,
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
