#!/usr/bin/env python3
"""PIXEL AI DAILY — single web app: start -> fetch/score -> select -> script -> video."""
import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import date as date_cls
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import store
import write_episode
from llm import config as llm_config, provider_name

ROOT = Path(__file__).resolve().parent.parent
PIPE = ROOT / "pipeline"
UI_DIR = PIPE / "review_ui"
OUT = ROOT / "out"
JOBS = ROOT / "data" / "jobs"
JOB_STATE = JOBS / "current.json"

_job_lock = threading.Lock()
_current_job: dict | None = None


def _today() -> str:
    return date_cls.today().isoformat()


def _load_job_state() -> dict | None:
    if not JOB_STATE.exists():
        return None
    try:
        return json.loads(JOB_STATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _save_job_state(job: dict | None) -> None:
    JOBS.mkdir(parents=True, exist_ok=True)
    JOB_STATE.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")


def preflight() -> dict:
    cfg = llm_config()
    name = provider_name()
    prov = cfg["llm"]["providers"].get(name, {})
    kind = prov.get("kind", "")
    key_env = prov.get("api_key_env", "")
    ready = kind == "mock" or bool(os.environ.get(key_env, "").strip())
    bili_file = ROOT / "secrets" / "bilibili.json"
    bili_ready = False
    if bili_file.exists():
        try:
            data = json.loads(bili_file.read_text(encoding="utf-8"))
            bili_ready = bool(data.get("sessdata") and data.get("bili_jct"))
        except json.JSONDecodeError:
            bili_ready = False
    bili_ready = bili_ready or bool(os.environ.get("BILI_SESSDATA") and os.environ.get("BILI_JCT"))
    return {
        "llm": {"provider": name, "kind": kind, "key_env": key_env, "ready": ready},
        "bilibili": {"ready": bili_ready},
    }


def _watch_job(job: dict, proc: subprocess.Popen) -> None:
    code = proc.wait()
    with _job_lock:
        job["status"] = "done" if code == 0 else "failed"
        job["exit_code"] = code
        job["ended_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _save_job_state(job)


def start_job(date: str, kind: str, body: dict) -> dict:
    global _current_job
    with _job_lock:
        if _current_job and _current_job.get("status") == "running":
            raise RuntimeError("another job is running")
        JOBS.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        log_path = JOBS / f"{date}-{kind}-{stamp}.log"
        cmd = [sys.executable, str(PIPE / "run_daily.py"), "--date", date, "--stage", kind]
        if kind == "produce":
            cmd += ["--quality", str(body.get("quality", "standard")), "--workers", str(body.get("workers", 4))]
            if body.get("force"):
                cmd.append("--force")
            if body.get("force_render"):
                cmd.append("--force-render")
        creation = 0x08000000 if os.name == "nt" else 0
        logf = open(log_path, "w", encoding="utf-8")
        proc = subprocess.Popen(
            cmd, cwd=str(ROOT), stdout=logf, stderr=subprocess.STDOUT,
            env=os.environ.copy(), creationflags=creation,
        )
        job = {
            "id": f"{date}-{kind}-{stamp}",
            "date": date,
            "kind": kind,
            "status": "running",
            "pid": proc.pid,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "ended_at": None,
            "log": str(log_path),
            "cmd": cmd,
        }
        _current_job = job
        _save_job_state(job)
    threading.Thread(target=_watch_job, args=(job, proc), daemon=True).start()
    return job


def job_payload() -> dict | None:
    with _job_lock:
        job = dict(_current_job) if _current_job else None
    if not job:
        return None
    tail = []
    log_path = Path(job.get("log", ""))
    if log_path.exists():
        data = log_path.read_bytes()[-10000:].decode("utf-8", errors="ignore")
        tail = data.splitlines()[-40:]
    stage = next((ln for ln in reversed(tail) if ln.startswith(">>")), "")
    if stage:
        stage = stage.replace(">> ", "").split("E:\\GIthub_Project\\Daily_AI\\pipeline\\")[-1]
    job["stage"] = stage
    job["log_tail"] = tail
    return job


class Handler(BaseHTTPRequestHandler):
    server_version = "PixelAIDaily/2.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[app] " + (fmt % args) + "\n")

    def _send(self, code: int, payload: bytes, ctype="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _error(self, msg: str, code=400):
        self._json({"error": msg}, code)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_HEAD(self):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/files/"):
            return self.serve_out(parsed.path[len("/files/"):], head_only=True)
        return self._error("not found", 404)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/state":
            return self.api_state((query.get("date") or [""])[0] or _today())
        if parsed.path == "/api/job":
            return self._json({"job": job_payload()})
        if parsed.path.startswith("/files/"):
            return self.serve_out(parsed.path[len("/files/"):])
        if parsed.path in ("/", "/index.html"):
            return self.serve_file(UI_DIR / "index.html")
        if parsed.path.startswith("/static/"):
            rel = parsed.path[len("/static/"):]
            target = (UI_DIR / rel).resolve()
            if UI_DIR.resolve() not in target.parents:
                return self._error("forbidden", 403)
            return self.serve_file(target)
        return self._error("not found", 404)

    def serve_file(self, path: Path):
        if not path.exists() or not path.is_file():
            return self._error("not found", 404)
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self._send(200, path.read_bytes(), ctype)

    def serve_out(self, name: str, head_only: bool = False):
        name = name.split("?")[0]
        path = (OUT / name).resolve()
        if OUT.resolve() not in path.parents or not path.is_file():
            return self._error("not found", 404)
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        size = path.stat().st_size
        start, end = 0, size - 1
        status = 200
        range_header = self.headers.get("Range")
        if range_header:
            m = re.match(r"bytes=(\d*)-(\d*)", range_header)
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = min(int(m.group(2)), size - 1)
                if start <= end:
                    status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if head_only:
            return
        with path.open("rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def api_state(self, day: str):
        candidates = store.load_json(store.candidates_path(day))
        decisions = store.load_json(store.decisions_path(day))
        episode = store.load_json(store.episode_path(day))
        files = {}
        for label, name in (("video", f"{day}.mp4"), ("cover", f"{day}-cover.jpg"), ("srt", f"{day}.srt")):
            p = OUT / name
            if p.exists():
                st = p.stat()
                files[label] = {"url": f"/files/{name}", "size": st.st_size, "mtime": int(st.st_mtime), "path": str(p)}
        cfg = llm_config()
        self._json({
            "date": day,
            "today": _today(),
            "candidates": candidates,
            "decisions": decisions,
            "episode": episode,
            "files": files,
            "job": job_payload(),
            "preflight": preflight(),
            "max_stories": cfg["content"]["max_stories"],
        })

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self._body()
        except json.JSONDecodeError:
            return self._error("invalid json")
        if parsed.path == "/api/job":
            return self.api_job(body)
        if parsed.path == "/api/script":
            return self.api_script(body)
        if parsed.path == "/api/save":
            return self.api_save(body)
        if parsed.path == "/api/reveal":
            return self.api_reveal(body)
        return self._error("not found", 404)

    def api_job(self, body: dict):
        day = body.get("date") or _today()
        kind = body.get("kind")
        if kind not in ("review", "produce"):
            return self._error("kind must be review|produce")
        if kind == "produce" and not store.episode_path(day).exists():
            return self._error("episode missing; generate the script first")
        if kind == "review" and not preflight()["llm"]["ready"]:
            return self._error(f"LLM provider not configured (missing {preflight()['llm']['key_env']})")
        try:
            job = start_job(day, kind, body)
        except RuntimeError as exc:
            return self._error(str(exc), 409)
        self._json({"job": job})

    def api_script(self, body: dict):
        day = body.get("date") or _today()
        selection = body.get("selected") or []
        candidates = store.load_json(store.candidates_path(day)) or {}
        by_id = {c["cid"]: c for c in candidates.get("items", [])}
        if not selection:
            return self._error("empty selection")
        if len(selection) > int(llm_config()["content"]["max_stories"]):
            return self._error("too many stories")
        items = []
        for sel in selection:
            base = dict(by_id.get(sel.get("cid"), {}))
            if not base:
                continue
            if sel.get("title"):
                base["title"] = str(sel["title"])[:40]
            items.append(base)
        if not items:
            return self._error("unknown cids")
        ep_no = store.next_episode_no(day)
        try:
            episode = write_episode.generate_brief(day, ep_no, items)
        except Exception as exc:
            return self._error(f"script generation failed: {exc}", 500)
        self._json({"episode": episode})

    def api_save(self, body: dict):
        day = body.get("date") or _today()
        episode = body.get("episode") or {}
        decisions = body.get("decisions") or {}
        if not episode.get("id") or episode.get("id") != day:
            return self._error("episode date mismatch")
        if not episode.get("intro", {}).get("narration"):
            return self._error("intro narration empty")
        store.save_json(store.episode_path(day), episode)
        store.save_json(store.decisions_path(day), decisions)
        self._json({"saved": True})

    def api_reveal(self, body: dict):
        target = body.get("target", "video")
        day = body.get("date") or _today()
        path = OUT / (f"{day}.mp4" if target == "video" else f"{day}-cover.jpg")
        if not path.exists():
            return self._error("file not found", 404)
        if os.name == "nt":
            subprocess.Popen(["explorer", "/select,", str(path)])
        self._json({"ok": True})


def _restore_state() -> None:
    global _current_job
    job = _load_job_state()
    if job and job.get("status") == "running":
        job["status"] = "interrupted"
        job["ended_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _save_job_state(job)
    _current_job = job


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=4173)
    ap.add_argument("--date", default=None)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    store.ensure_dirs()
    JOBS.mkdir(parents=True, exist_ok=True)
    _restore_state()
    day = args.date or _today()
    url = f"http://127.0.0.1:{args.port}/?date={day}"
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"PIXEL AI DAILY: {url}")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
