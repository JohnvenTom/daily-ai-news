#!/usr/bin/env python3
"""Local stores: candidates, review decisions, episodes, and event history."""
import json
from datetime import date as date_cls, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
REVIEWS = DATA / "reviews"
EPISODES = DATA / "episodes"
HISTORY_DIR = DATA / "history"
HISTORY_FILE = HISTORY_DIR / "events.jsonl"
STATE_FILE = DATA / "state.json"


def ensure_dirs() -> None:
    for p in (RAW, REVIEWS, EPISODES, HISTORY_DIR):
        p.mkdir(parents=True, exist_ok=True)


def load_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def review_dir(day: str) -> Path:
    return REVIEWS / day


def candidates_path(day: str) -> Path:
    return review_dir(day) / "candidates.json"


def decisions_path(day: str) -> Path:
    return review_dir(day) / "decisions.json"


def episode_path(day: str) -> Path:
    return EPISODES / f"{day}.json"


def audio_manifest_path(day: str) -> Path:
    return EPISODES / f"{day}.audio.json"


def load_history(days: int = 14, end_day: str | None = None) -> list[dict]:
    """Return events inside the look-back window (inclusive)."""
    if not HISTORY_FILE.exists():
        return []
    end = datetime.strptime(end_day, "%Y-%m-%d").date() if end_day else date_cls.today()
    start = end - timedelta(days=days - 1)
    events = []
    for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        try:
            day = datetime.strptime(ev["date"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            continue
        if start <= day <= end:
            events.append(ev)
    return events


def append_history(events: list[dict]) -> int:
    """Append events, skipping ids already present. Returns number written."""
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    existing = set()
    if HISTORY_FILE.exists():
        for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines():
            try:
                existing.add(json.loads(line)["id"])
            except (json.JSONDecodeError, KeyError):
                continue
    fresh = [e for e in events if e.get("id") and e["id"] not in existing]
    if fresh:
        with HISTORY_FILE.open("a", encoding="utf-8") as fh:
            for ev in fresh:
                fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
    return len(fresh)


def next_episode_no(day: str) -> str:
    """Stable EP number per air date; consecutive for new dates."""
    state = load_json(STATE_FILE, {"last": 0, "by_date": {}})
    if day in state.get("by_date", {}):
        return f"EP.{state['by_date'][day]:03d}"
    state["last"] = int(state.get("last", 0)) + 1
    state.setdefault("by_date", {})[day] = state["last"]
    save_json(STATE_FILE, state)
    return f"EP.{state['last']:03d}"
