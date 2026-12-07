#!/usr/bin/env python3
"""V3: extract every AI candidate (no score cutoff), cluster events, dedupe by selected history, rank by AI heat."""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime

import store
from llm import ask_json, available, config, provider_name

EXTRACT_SYSTEM = """你是《像素 AI 日报》的编辑助理，负责把候选新闻整理成可筛选的条目。只输出 JSON。"""

EXTRACT_PROMPT = """候选新闻（编号 | 来源 | 标题 | 摘要 | 是否有配图）：
{candidates}

请为每条候选输出：
{{"items":[{{
 "idx":0,
 "title_cn":"10-18 字中文标题",
 "summary_cn":"40-80 字中文概要，只写事实",
 "category":"{categories} 之一",
 "layout":"image | data | text | quote",
 "stat":{{"value":"不超过 6 个字符","label":"6-12 字","bars":[{{"label":"不超过 8 字","value":"不超过 8 字","pct":0-100}}]}},
 "quote":{{"text":"不超过 60 字","who":"不超过 20 字"}}
}}]}}

版式规则：
- 有配图 → 优先 image；无配图不要选 image；
- 摘要里有明确数字、涨幅、价格、跑分、参数 → data；
- 摘要里有明确的人物/公司表态或引语 → quote；
- 其余短讯 → text。
数字与引语必须来自摘要，不得编造；data 的 bars 可选 1–3 条，pct 按数值相对大小估算；stat 只在 data 时填写。必须覆盖全部 {count} 条候选。"""

CLUSTER_SYSTEM = """你是《像素 AI 日报》的主编，负责合并同一事件的报道并对照历史去重。只输出 JSON。"""

CLUSTER_PROMPT = """候选（cid | 标题 | 摘要）：
{items}

最近 {history_days} 天已入选日报的历史事件（id | 日期 | 事件 | 摘要）：
{history}

请完成：
1. 把报道同一事件（即使是不同措辞）的候选合并到一个 group；每条候选必须且只能出现在一个 group 中。
2. 与历史事件对比：同一事件且没有实质新进展 → history_repeat=true；同一事件但有新数字/新决定/新阶段 → history_update=true，并填 history_id；无关则都 false。
3. event_key 用 20 字以内的事件指纹。

输出：
{{"groups":[{{"event_key":"...","cids":["c001","c002"],"history_repeat":false,"history_update":false,"history_id":""}}]}}"""

HEAT_SYSTEM = """你是《像素 AI 日报》的热度编辑，按 AI 圈影响力给事件打分。只输出 JSON。"""

HEAT_PROMPT = """事件列表（event_key | 标题 | 摘要 | 同事件来源数）：
{events}

给每个事件打 0-100 的“AI 圈热度”：
- 热门模型/公司权重高：OpenAI、Anthropic/Claude、Google/Gemini、Meta/Llama、Nvidia、Qwen、DeepSeek、Mistral、Kimi、MiniMax、智谱等；
- 影响面大、多源报道、里程碑式发布、重大安全/政策事件 → 高分；
- 小工具、教程、边缘产品、旧闻综述 → 低分。
输出 {{"heat":{{"event_key":0-100}}}}，必须覆盖全部 {count} 个事件。"""


def _provider_kind(provider: str | None) -> str:
    cfg = config()["llm"]["providers"].get(provider_name(provider), {})
    return cfg.get("kind", "openai")


def _history_context(days: int, end_day: str) -> str:
    events = store.load_history(days, end_day)
    lines = [
        f"{ev.get('id','')} | {ev.get('date','')} | {ev.get('event_key','')} | {str(ev.get('title',''))[:40]} | {str(ev.get('summary',''))[:60]}"
        for ev in events[-80:]
    ]
    return "\n".join(lines) if lines else "（无）"


def _clean_layout(entry: dict, src: dict) -> dict:
    layout = str(entry.get("layout", "text"))
    has_image = bool(src.get("image"))
    stat = entry.get("stat") or {}
    quote = entry.get("quote") or {}
    bars = []
    if isinstance(stat.get("bars"), list):
        for bar in stat["bars"][:3]:
            if not isinstance(bar, dict):
                continue
            try:
                pct = max(1, min(100, int(bar.get("pct", 0))))
            except (TypeError, ValueError):
                pct = 0
            bars.append({
                "label": str(bar.get("label", ""))[:10],
                "value": str(bar.get("value", ""))[:10],
                "pct": pct,
            })
    stat_clean = {
        "value": str(stat.get("value", ""))[:8],
        "label": str(stat.get("label", ""))[:14],
        "bars": [b for b in bars if b["label"] or b["value"]],
    }
    quote_clean = {"text": str(quote.get("text", ""))[:80], "who": str(quote.get("who", ""))[:24]}

    if layout not in ("image", "data", "text", "quote"):
        layout = "text"
    if layout == "image" and not has_image:
        layout = "data" if stat_clean["value"] else ("quote" if quote_clean["text"] else "text")
    if layout == "data" and not stat_clean["value"]:
        layout = "text"
    if layout == "quote" and not quote_clean["text"]:
        layout = "text"

    return {
        "title_cn": str(entry.get("title_cn", "")).strip()[:40] or src["title"][:40],
        "summary_cn": str(entry.get("summary_cn", "")).strip()[:300] or src.get("summary", "")[:160],
        "category": str(entry.get("category", "其他"))[:6],
        "layout": layout,
        "stat": stat_clean if layout == "data" else {"value": "", "label": "", "bars": []},
        "quote": quote_clean if layout == "quote" else {"text": "", "who": ""},
        "image_url": src.get("image", "") if layout == "image" else "",
    }


def extract_all(candidates: list[dict], provider: str | None, cfg: dict) -> list[dict]:
    kind = _provider_kind(provider)
    batch_size = 999 if kind == "mock" else int(cfg["content"].get("score_batch_size", 18))
    categories = " / ".join(cfg["content"]["categories"])
    extracted: dict[int, dict] = {}

    for start in range(0, len(candidates), batch_size):
        batch = candidates[start : start + batch_size]
        listing = "\n".join(
            f"[{i}] {c.get('source','')} | {c.get('title','')} | {str(c.get('summary',''))[:180]} | "
            f"{'有配图' if c.get('image') else '无配图'}"
            for i, c in enumerate(batch)
        )
        prompt = EXTRACT_PROMPT.format(candidates=listing, categories=categories, count=len(batch))
        try:
            result = ask_json(EXTRACT_SYSTEM, prompt, role="filter", provider=provider, temperature=0.3)
        except Exception as exc:
            print(f"[warn] extraction batch failed: {exc}", file=sys.stderr)
            result = {"items": []}
        for entry in result.get("items", []):
            try:
                local = int(entry.get("idx"))
                src = batch[local]
            except (TypeError, ValueError, IndexError):
                continue
            extracted[start + local] = _clean_layout(entry, src)

    items = []
    for i, src in enumerate(candidates):
        if i not in extracted:
            extracted[i] = {
                "title_cn": src["title"][:40],
                "summary_cn": (src.get("summary") or src["title"])[:160],
                "category": "其他",
                "layout": "image" if src.get("image") else "text",
                "stat": {"value": "", "label": "", "bars": []},
                "quote": {"text": "", "who": ""},
                "image_url": src.get("image", ""),
            }
        item = {
            "cid": f"c{i + 1:03d}",
            "source": src.get("source", ""),
            "link": src.get("link", ""),
            "published": src.get("published"),
            "title_original": src["title"],
            **extracted[i],
        }
        items.append(item)
    return items


def cluster(items: list[dict], history_text: str, provider: str | None, cfg: dict) -> list[dict]:
    listing = "\n".join(f"{it['cid']} | {it['title_cn']} | {it['summary_cn'][:80]}" for it in items)
    prompt = CLUSTER_PROMPT.format(items=listing, history=history_text,
                                   history_days=cfg["content"]["history_days"])
    try:
        result = ask_json(CLUSTER_SYSTEM, prompt, role="cluster", provider=provider, temperature=0.2)
        groups = result.get("groups", []) if isinstance(result, dict) else []
    except Exception as exc:
        print(f"[warn] cluster failed, using singletons: {exc}", file=sys.stderr)
        groups = []
    by_id = {it["cid"]: it for it in items}
    seen, clean = set(), []
    for g in groups:
        cids = [c for c in g.get("cids", []) if c in by_id and c not in seen]
        if not cids:
            continue
        seen.update(cids)
        clean.append({
            "event_key": str(g.get("event_key") or by_id[cids[0]]["title_cn"])[:40],
            "cids": cids,
            "history_repeat": bool(g.get("history_repeat")),
            "history_update": bool(g.get("history_update")),
            "history_id": str(g.get("history_id") or ""),
        })
    for it in items:
        if it["cid"] not in seen:
            clean.append({"event_key": it["title_cn"][:40], "cids": [it["cid"]],
                          "history_repeat": False, "history_update": False, "history_id": ""})
    return clean


def merge_groups(groups: list[dict], items: list[dict], day: str) -> list[dict]:
    by_id = {it["cid"]: it for it in items}
    merged = []
    for g in groups:
        if g["history_repeat"] and not g["history_update"]:
            continue
        members = [by_id[c] for c in g["cids"]]
        members.sort(key=lambda m: (m["layout"] == "image", m["layout"] == "data"), reverse=True)
        rep = members[0]
        seen_sources, sources = set(), []
        for m in members:
            if m["source"] and m["source"] not in seen_sources:
                seen_sources.add(m["source"])
                sources.append({"name": m["source"], "link": m["link"]})
        digest = hashlib.sha1(g["event_key"].encode("utf-8")).hexdigest()[:10]
        event_id = g["history_id"] if g["history_update"] and g["history_id"] else f"{day}-{digest}"
        merged.append({
            "event_id": event_id,
            "event_key": g["event_key"],
            "title_cn": rep["title_cn"],
            "title_original": rep["title_original"],
            "summary_cn": rep["summary_cn"],
            "category": rep["category"],
            "layout": rep["layout"],
            "stat": rep["stat"],
            "quote": rep["quote"],
            "image_url": rep["image_url"],
            "sources": sources,
            "cluster_size": len(members),
            "cluster_titles": [m["title_original"] for m in members],
            "published": max((m.get("published") or "") for m in members),
            "history_update": g["history_update"],
            "members": g["cids"],
        })
    return merged


def rank_heat(events: list[dict], provider: str | None) -> dict[str, float]:
    if not events:
        return {}
    listing = "\n".join(
        f"{e['event_key']} | {e['title_cn']} | {e['summary_cn'][:70]} | {e['cluster_size']}"
        for e in events
    )
    try:
        result = ask_json(HEAT_SYSTEM, HEAT_PROMPT.format(events=listing, count=len(events)),
                          role="heat", provider=provider, temperature=0.3)
        heat = result.get("heat", {}) if isinstance(result, dict) else {}
    except Exception as exc:
        print(f"[warn] heat ranking failed, defaulting to 50: {exc}", file=sys.stderr)
        heat = {}
    out = {}
    for e in events:
        try:
            out[e["event_key"]] = max(0.0, min(100.0, float(heat.get(e["event_key"], 50))))
        except (TypeError, ValueError):
            out[e["event_key"]] = 50.0
    return out


CATEGORY_RULES = [
    ("安全", ["安全", "加密", "黑客", "泄露", "投诉", "breach", "security", "encryption", "cryptography", "hack", "quantum", "量子", "后量子", "bitcoin", "比特币", "vulnerabilit"]),
    ("芯片", ["芯片", "gpu", "nvidia", "台积电", "hbm", "算力", "chip", "半导体", "摩尔线程", "moore threads", "封装", "socamm"]),
    ("医疗", ["医疗", "health", "drug", "制药", "临床", "medicine"]),
    ("工业", ["robotaxi", "自动驾驶", "autonomous", "工业", "制造", "工厂", "数据中心", "data center"]),
    ("商业", ["融资", "ipo", "营收", "revenue", "收购", "acquisition", "deal", "资本", "订阅", "subscription", "payout", "分成", "广告"]),
    ("开源", ["开源", "open source", "权重", "weights"]),
    ("研究", ["研究", "论文", "research", "实验", "benchmark", "arxiv", "study", "mathematics", "conjecture", "proof", "数学", "猜想", "记忆", "agent memory"]),
    ("模型", ["模型", "model", "llm", "distillation", "蒸馏"]),
    ("产品", ["发布", "推出", "browser", "工具", "app", "设备", "launch", "tool"]),
]
HOT_ENTITIES = {
    "openai": 22, "anthropic": 18, "claude": 16, "gemini": 15, "google": 12,
    "nvidia": 16, "meta": 10, "qwen": 12, "deepseek": 12, "mistral": 9,
    "kimi": 9, "minimax": 8, "gpt": 13, "llama": 8, "sora": 8, "cursor": 8,
}
SOURCE_WEIGHTS = {
    "TechCrunch AI": 8, "The Verge AI": 8, "Wired": 7, "The Decoder": 7,
    "Hacker News": 6, "MIT Tech Review": 6, "机器之心": 6, "IT之家": 3,
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9一-鿿]", "", (text or "").lower())


def _sim(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    ca = set(re.findall(r"[a-z0-9]+|[一-鿿]", a))
    cb = set(re.findall(r"[a-z0-9]+|[一-鿿]", b))
    if not ca or not cb:
        return 0.0
    return len(ca & cb) / len(ca | cb)


ENTITIES = [
    "openai", "anthropic", "claude", "gpt", "chatgpt", "gemini", "google", "deepseek", "qwen", "alibaba",
    "kimi", "moonshot", "minimax", "mistral", "meta", "llama", "microsoft", "apple", "amazon", "nvidia",
    "jensen", "tesla", "musk", "spacex", "colossus", "xpeng", "小鹏", "baidu", "bytedance", "字节", "tencent",
    "腾讯", "douyin", "抖音", "youtube", "doordash", "ai2", "摩尔线程", "moore threads", "hugging face",
    "intel", "amd", "samsung", "sk hynix", "苹果", "谷歌", "微软", "英伟达", "阿里", "百度", "华为", "字节跳动", "闫俊杰",
]
TOPICS = {
    "crypto": ["cryptography", "encryption", "encrypted", "quantum", "crypto", "bitcoin", "rsa", "pqc", "加密", "后量子", "量子", "比特币"],
    "event": ["伙伴日", "发布会", "大会", "summit", "keynote", "interview", "访谈", "announce"],
    "agent": ["agent", "agentic", "智能体", "memory", "记忆"],
    "robot": ["robotaxi", "autonomous", "self-driving", "自动驾驶", "robot", "机器人"],
    "video": ["video", "视频", "sora"],
    "chip": ["gpu", "hbm", "chip", "芯片", "半导体", "封装", "算力", "data center", "数据中心"],
    "policy": ["congress", "senate", "parliament", "testimony", "hearing", "听证", "议会", "国会", "regulation", "监管", "立法"],
    "money": ["revenue", "funding", "ipo", "营收", "融资", "估值", "investment", "投资", "payout", "分成", "subscription", "订阅"],
    "breach": ["breach", "hack", "leak", "泄露", "攻击", "attack"],
    "model": ["frontier model", "new model", "蒸馏", "distillation", "benchmark", "权重"],
}


def _signature(text: str) -> tuple[set[str], set[str]]:
    low = (text or "").lower()
    ents = {e for e in ENTITIES if e in low}
    topics = {name for name, words in TOPICS.items() if any(w in low for w in words)}
    return ents, topics


def _day_gap(a: str, b: str) -> int:
    try:
        return abs((datetime.strptime(a, "%Y-%m-%d") - datetime.strptime(b, "%Y-%m-%d")).days)
    except (TypeError, ValueError):
        return 99


def _related(text_a: str, text_b: str) -> bool:
    sim_t = _sim(text_a, text_b)
    if sim_t >= 0.62:
        return True
    ea, ta = _signature(text_a)
    eb, tb = _signature(text_b)
    shared_e, shared_t = ea & eb, ta & tb
    return bool(shared_e and shared_t and (sim_t >= 0.3 or len(shared_e) >= 2))


def _category(text: str) -> str:
    low = (text or "").lower()
    for name, words in CATEGORY_RULES:
        if any(w in low for w in words):
            return name
    return "产品"


def _first_number(text: str) -> str:
    m = re.search(r"\d[\d,.]*\s*(?:亿|万|%|美元|GB|TB|小时|h)?", text or "")
    return m.group(0).strip() if m else ""


def heuristic_extract(candidates: list[dict]) -> list[dict]:
    items = []
    for i, src in enumerate(candidates):
        text = f"{src.get('title','')} {src.get('summary','')}"
        layout = "text"
        stat = {"value": "", "label": "", "bars": []}
        quote = {"text": "", "who": ""}
        if src.get("image"):
            layout = "image"
        num = _first_number(src.get("summary", ""))
        if layout != "image" and num:
            layout = "data"
            stat = {"value": num[:8], "label": "关键数字", "bars": []}
        if layout == "text":
            m = re.search(r"[\"“]([^\"”]{8,60})[\"”]", text)
            if m:
                layout = "quote"
                quote = {"text": m.group(1), "who": ""}
        items.append({
            "cid": f"c{i + 1:03d}",
            "source": src.get("source", ""),
            "link": src.get("link", ""),
            "published": src.get("published"),
            "title_original": src["title"],
            "title_cn": src["title"][:40],
            "summary_cn": (src.get("summary") or src["title"])[:160],
            "category": _category(text),
            "layout": layout,
            "stat": stat,
            "quote": quote,
            "image_url": src.get("image", "") if layout == "image" else "",
        })
    return items


def heuristic_groups(items: list[dict], history: list[dict], day: str = "") -> list[dict]:
    groups, used = [], set()
    for i, it in enumerate(items):
        if it["cid"] in used:
            continue
        used.add(it["cid"])
        members = [it]
        text = f"{it['title_original']} {it['summary_cn']}"
        for other in items[i + 1:]:
            if other["cid"] in used:
                continue
            other_text = f"{other['title_original']} {other['summary_cn']}"
            if _related(text, other_text) or _sim(it["summary_cn"], other["summary_cn"]) >= 0.7:
                members.append(other)
                used.add(other["cid"])
        key = it["title_cn"][:40]
        member_text = " ".join(f"{m['title_original']} {m['summary_cn']}" for m in members)
        g_ents, g_topics = _signature(member_text)
        repeat, hist_id = False, ""
        for ev in history:
            targets = [ev.get("title", ""), ev.get("event_key", "")]
            title_hit = any(t and (_sim(key, t) >= 0.85 or _sim(it["title_original"], t) >= 0.85) for t in targets)
            h_ents, h_topics = _signature(f"{ev.get('title', '')} {ev.get('event_key', '')} {ev.get('summary', '')}")
            sig_hit = bool(g_ents & h_ents) and bool(g_topics & h_topics) and _day_gap(day, ev.get("date", "")) <= 2
            if title_hit or sig_hit:
                repeat, hist_id = True, ev.get("id", "")
                break
        groups.append({
            "event_key": key,
            "cids": [m["cid"] for m in members],
            "history_repeat": repeat,
            "history_update": False,
            "history_id": hist_id,
        })
    return groups


def heuristic_heat(merged: list[dict]) -> None:
    for event in merged:
        text = f"{event['title_cn']} {event['summary_cn']}".lower()
        heat = 25 + event["cluster_size"] * 7
        heat += sum(weight for word, weight in HOT_ENTITIES.items() if word in text)
        main = event["sources"][0]["name"] if event.get("sources") else ""
        heat += SOURCE_WEIGHTS.get(main, 2)
        if re.search(r"\d", text):
            heat += 6
        event["heat"] = round(min(100.0, heat), 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--provider", default=None)
    args = ap.parse_args()

    cfg = config()
    raw = store.load_json(store.RAW / f"{args.date}.json")
    if not raw or not raw.get("items"):
        sys.exit(f"no raw candidates: {store.RAW / f'{args.date}.json'}")
    candidates = raw["items"]

    local = not available(args.provider)
    history_events = store.load_history(int(cfg["content"]["history_days"]), args.date)
    if local:
        print("[local mode] no LLM key: heuristic extract/cluster/heat", file=sys.stderr)
        items = heuristic_extract(candidates)
        groups = heuristic_groups(items, history_events, args.date)
        merged = merge_groups(groups, items, args.date)
        heuristic_heat(merged)
    else:
        items = extract_all(candidates, args.provider, cfg)
        history_text = _history_context(int(cfg["content"]["history_days"]), args.date)
        groups = cluster(items, history_text, args.provider, cfg)
        merged = merge_groups(groups, items, args.date)
        heat = rank_heat(merged, args.provider)
        for event in merged:
            event["heat"] = round(heat.get(event["event_key"], 50.0), 1)
    merged.sort(key=lambda e: (e["heat"], e["cluster_size"], e.get("published") or ""), reverse=True)
    cap = int(cfg["content"].get("max_candidates_for_review", 200))
    merged = merged[:cap]
    for i, event in enumerate(merged, 1):
        event["cid"] = f"c{i:02d}"

    out = {
        "date": args.date,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "history_days": cfg["content"]["history_days"],
        "total_candidates": len(candidates),
        "qualified": len(merged),
        "items": merged,
    }
    store.save_json(store.candidates_path(args.date), out)
    print(f"extracted {len(items)} · events {len(merged)} · ranked by AI heat -> {store.candidates_path(args.date)}")


if __name__ == "__main__":
    main()
