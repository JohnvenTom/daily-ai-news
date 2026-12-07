#!/usr/bin/env python3
"""Auto-curate the daily review shortlist: heat order with a per-category cap."""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime

import store
from llm import config


def select(items: list[dict], count: int, per_category: int) -> list[dict]:
    ordered = sorted(
        items,
        key=lambda e: (-float(e.get("heat") or 0), -int(e.get("cluster_size") or 0), e.get("published") or ""),
    )

    def ident(e: dict) -> str:
        return str(e.get("event_id") or e.get("event_key") or e.get("title_cn") or "")

    picked, seen, cats = [], set(), Counter()
    for e in ordered:
        if len(picked) >= count:
            break
        cat = e.get("category") or "其他"
        key = ident(e)
        if key in seen or cats[cat] >= per_category:
            continue
        picked.append(e)
        seen.add(key)
        cats[cat] += 1
    for e in ordered:
        if len(picked) >= count:
            break
        key = ident(e)
        if key in seen:
            continue
        picked.append(e)
        seen.add(key)
    return picked


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--count", type=int, default=None)
    ap.add_argument("--per-category", type=int, default=None)
    args = ap.parse_args()

    cfg = config()["content"]
    count = args.count or int(cfg.get("auto_curate_count", 10))
    per_cat = args.per_category or int(cfg.get("auto_curate_per_category", 2))

    path = store.candidates_path(args.date)
    data = store.load_json(path)
    if not data or not data.get("items"):
        sys.exit(f"no candidates: {path}")
    if data.get("auto_curated"):
        print("already auto-curated; skip")
        return

    full_path = path.with_name("candidates.full.json")
    store.save_json(full_path, data)

    picked = select(data["items"], count, per_cat)
    out = {
        "date": args.date,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "history_days": data.get("history_days", 14),
        "total_candidates": data.get("total_candidates", len(data["items"])),
        "qualified": len(picked),
        "auto_curated": True,
        "curate_rule": f"heat desc, per-category<={per_cat}",
        "items": picked,
    }
    store.save_json(path, out)
    print(f"auto-curated {len(picked)}/{len(data['items'])} -> {path} (full: {full_path.name})")
    for e in picked:
        print(f'  {e.get("heat")} {e.get("category")} | {e.get("title_cn", "")[:48]}')


if __name__ == "__main__":
    main()
