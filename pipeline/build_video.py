#!/usr/bin/env python3
"""Build the pixel-art HyperFrames composition (index.html) for a timed episode."""
import argparse
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIDEO = ROOT / "video"
EPISODES = ROOT / "data" / "episodes"

PALETTE = {
    "yellow": "#ffd93d",
    "cyan": "#4de8ff",
    "magenta": "#ff5bd0",
    "lime": "#a8ff5b",
    "orange": "#ff9a4d",
    "purple": "#9d8cff",
    "red": "#ff5d6c",
    "blue": "#4d9bff",
}

ICONS = {
    "chip": [
        "..a......a..",
        "..a......a..",
        "aaaaaaaaaaaa",
        "a.cccccccc.a",
        "a.c.bbbb.c.a",
        "a.c.b..b.c.a",
        "a.c.b..b.c.a",
        "a.c.bbbb.c.a",
        "a.cccccccc.a",
        "aaaaaaaaaaaa",
        "..a......a..",
        "..a......a..",
    ],
    "robot": [
        "....a..a....",
        "...aa..aa...",
        "....aaaa....",
        "..aaaaaaaa..",
        "..a.bb.bba..",
        "..a.b..b.a..",
        "..a.bb.bba..",
        "..aaaaaaaa..",
        "....a..a....",
        "...a....a...",
        "..aa....aa..",
        "............",
    ],
    "coin": [
        "....aaaa....",
        "..aabbbbaa..",
        ".abb....bba.",
        ".ab..aa..ba.",
        ".ab.aaaa.ba.",
        ".ab..aa..ba.",
        ".abb....bba.",
        "..aabbbbaa..",
        "....aaaa....",
        "............",
        "............",
        "............",
    ],
    "rocket": [
        ".....aa.....",
        "....abba....",
        "....abba....",
        "...aabbaa...",
        "...abbbba...",
        "...abbbba...",
        "..a.abba.a..",
        ".a..abba..a.",
        "a...aaaa...a",
        "....a..a....",
        "...a....a...",
        "............",
    ],
    "cube": [
        "..aaaaaaaa..",
        ".a........a.",
        "a.b......b.a",
        "a.bbbbbbbb.a",
        "a.b......b.a",
        "a.b.aaaa.b.a",
        "a.b.a..a.b.a",
        "a.b.aaaa.b.a",
        "a.b......b.a",
        "a.bbbbbbbb.a",
        ".a........a.",
        "..aaaaaaaa..",
    ],
    "phone": [
        "..aaaaaaaa..",
        "..a.bbbb.a..",
        "..a.b..b.a..",
        "..a.b..b.a..",
        "..a.b..b.a..",
        "..a.b..b.a..",
        "..a.b..b.a..",
        "..a.bbbb.a..",
        "..aaaaaaaa..",
        "....a..a....",
        "....aaaa....",
        "............",
    ],
    "eye": [
        "............",
        "..aaaaaaaa..",
        ".a........a.",
        "a.b......b.a",
        "a.b..aa..b.a",
        "a.b.aaaa.b.a",
        "a.b..aa..b.a",
        "a.b......b.a",
        ".a........a.",
        "..aaaaaaaa..",
        "............",
        "............",
    ],
    "lock": [
        "....aaaa....",
        "...a....a...",
        "...a....a...",
        "..aaaaaaaa..",
        "..abbbbbba..",
        "..ab.ccc.ba.",
        "..ab.c.c.ba.",
        "..ab.ccc.ba.",
        "..abbbbbba..",
        "..aaaaaaaa..",
        "............",
        "............",
    ],
    "car": [
        "............",
        "............",
        "...aaaaaa...",
        "..abbbbbba..",
        ".a.b....b.a.",
        ".a.abbbba.a.",
        "aaaaaaaaaaaa",
        "a.bb....bb.a",
        "a.ab....ba.a",
        "..aa....aa..",
        "..a......a..",
        "............",
    ],
    "chart": [
        "............",
        "..........a.",
        "..........a.",
        "......a...a.",
        "......a...a.",
        "..a...a...a.",
        "..a...a...a.",
        "..a...a...a.",
        "aaaaaaaaaaaa",
        "a..........a",
        "a..........a",
        "............",
    ],
}

STARS = [(0.12, 0.62), (0.31, 0.18), (0.46, 0.79), (0.58, 0.12), (0.67, 0.55), (0.81, 0.33), (0.89, 0.72), (0.22, 0.42)]
GRID_COLORS = ["#ffd93d", "#4de8ff", "#ff5bd0", "#a8ff5b", "#ff9a4d", "#9d8cff", "#4d9bff", "#ff5d6c"]
BLIND_COLORS = ["#ffd93d", "#4de8ff", "#ff5bd0", "#a8ff5b", "#ff9a4d", "#9d8cff"]


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def svg_icon(name: str, accent: str) -> str:
    rows = ICONS.get(name, ICONS["cube"])
    fills = {"a": accent, "b": "#f4f1ff", "c": "#050614"}
    rects = []
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in fills:
                rects.append(f'<rect x="{x}" y="{y}" width="1" height="1" fill="{fills[ch]}"/>')
    return (
        '<svg viewBox="0 0 12 12" width="180" height="180" '
        'xmlns="http://www.w3.org/2000/svg" shape-rendering="crispEdges">'
        + "".join(rects)
        + "</svg>"
    )


def caption_html(text: str) -> str:
    return f'<div class="caption"><div class="cap-inner">{esc(text)}</div></div>'


def stars_html(seed: int) -> str:
    parts = []
    for i, (fx, fy) in enumerate(STARS):
        x = int(fx * 1920)
        y = int((fy + ((seed * 0.13 + i * 0.04) % 0.2)) * 800) + 40
        size = 12 if i % 2 == 0 else 18
        parts.append(f'<i style="left:{x}px;top:{y}px;width:{size}px;height:{size}px"></i>')
    return "".join(parts)


def story_scene(story: dict, accent: str) -> str:
    sid = "sc-" + story["scene"]
    flip = " flip" if story.get("layout") == "right" else ""
    pts = "".join(
        f"<li><span><b>{esc(label)}</b> · {esc(text)}</span></li>" for label, text in story["points"]
    )
    title_lines = story.get("title_lines") or [story["title"]]
    headline_html = "".join(f'<span class="hl-line">{esc(line)}</span>' for line in title_lines)
    sources = " / ".join(story["sources"])
    icon = svg_icon(story["icon"], accent)
    return f"""
<section class="scene story{flip}" id="{sid}" style="--a:{accent}">
  <div class="bg-check" data-layout-ignore></div>
  <div class="ghost-no" data-layout-ignore>{esc(story["no"])}</div>
  <div class="band" data-layout-ignore></div>
  <div class="stars" data-layout-ignore>{stars_html(int(story["no"]))}</div>
  <div class="frame">
    <div class="col-text">
      <div class="meta-row">
        <span class="sec-chip">{esc(story["section"])}</span>
        <span class="kicker">{esc(story["kicker"])}</span>
        <span class="ep">NO.{esc(story["no"])}</span>
      </div>
      <h2 class="headline">{headline_html}</h2>
      <ul class="points">{pts}</ul>
      <div class="source">SOURCE // {esc(sources)}</div>
    </div>
    <div class="col-art">
      <div class="art-panel">
        <div class="art-tag">FIG.{esc(story["no"])} / {esc(story["section"])}</div>
        <div class="icon">{icon}</div>
        <div class="stat-value">{esc(story["stat"]["value"])}</div>
        <div class="stat-label">{esc(story["stat"]["label"])}</div>
        <div class="stripes" data-layout-ignore></div>
      </div>
    </div>
  </div>
  {caption_html(story["narration"])}
</section>
"""


def intro_scene(ep: dict) -> str:
    intro = ep["intro"]
    palette = GRID_COLORS
    chars = []
    idx = 0
    for ch in intro["title_lines"][0]:
        if ch.strip() == "":
            chars.append(" ")
            continue
        chars.append(f'<span class="intro-char" style="color:{palette[idx % len(palette)]}">{esc(ch)}</span>')
        idx += 1
    color_bars = "".join(
        f'<i class="bar" style="background:{c}"></i>' for c in BLIND_COLORS
    )
    return f"""
<section class="scene" id="sc-intro" style="--a:#ffd93d">
  <div class="bg-check" data-layout-ignore></div>
  <div class="ghost-word" data-layout-ignore>PIXEL</div>
  <div class="band" data-layout-ignore></div>
  <div class="stars" data-layout-ignore>{stars_html(3)}</div>
  <div class="frame-intro">
    <div class="intro-left">
      <div class="intro-kicker">
        <span class="sec-chip">DAILY BRIEF</span>
        <span class="ack">MORNING · 08:00</span>
      </div>
      <h1 class="intro-title">
        <span class="intro-line1">{''.join(chars)}</span>
        <span class="intro-date">12.04</span>
      </h1>
      <div class="intro-sub">
        <span class="sub-box">8 条要闻</span>
        <span class="sub-box">3 分钟</span>
        <span class="sub-dim">2026 / {esc(ep["weekday"])}</span>
      </div>
    </div>
    <div class="intro-right">
      <div class="robot">{svg_icon("robot", "#ffd93d")}</div>
      <div class="bars">{color_bars}</div>
    </div>
  </div>
  {caption_html(intro["narration"])}
</section>
"""


def outro_scene(ep: dict) -> str:
    outro = ep["outro"]
    mosaic = "".join(f'<i style="background:{c}"></i>' for c in GRID_COLORS)
    lines = "".join(f'<span class="out-line">{esc(line)}</span>' for line in outro["title_lines"])
    return f"""
<section class="scene" id="sc-outro" style="--a:#9d8cff">
  <div class="bg-check" data-layout-ignore></div>
  <div class="ghost-word" data-layout-ignore>NEXT</div>
  <div class="band" data-layout-ignore></div>
  <div class="stars" data-layout-ignore>{stars_html(9)}</div>
  <div class="frame-outro">
    <div class="out-left">
      <div class="out-kicker"><span class="sec-chip">TOMORROW 08:00</span></div>
      <h2 class="out-title">{lines}</h2>
      <div class="cta"><span class="cta-box">每天 08:00 更新</span><span class="cta-arrow">&#9654;&#9654;</span></div>
      <div class="source-line">{esc(outro["source_line"])}</div>
    </div>
    <div class="out-right">
      <div class="mosaic">{mosaic}</div>
    </div>
  </div>
  {caption_html(outro["narration"])}
</section>
"""


def compute_timing(ep: dict, audio: dict) -> dict:
    order = ["intro"] + [s["scene"] for s in ep["stories"]] + ["outro"]
    swap, audio_start, next_swap = {}, {}, {}
    swap["intro"] = 0.0
    audio_start["intro"] = 0.4
    prev_end = audio_start["intro"] + audio["intro"]["duration"]
    for i, sid in enumerate(order[1:], start=1):
        boundary = prev_end + 0.55
        swap[sid] = round(boundary + 0.35, 3)
        audio_start[sid] = round(boundary + 0.75, 3)
        prev_end = audio_start[sid] + audio[sid]["duration"]
    total = round(prev_end + 2.0, 3)
    for i, sid in enumerate(order):
        next_swap[sid] = swap[order[i + 1]] if i + 1 < len(order) else total
    transitions = []
    for i in range(1, len(order)):
        transitions.append(
            {
                "old": "sc-" + order[i - 1],
                "new": "sc-" + order[i],
                "t": round(next_swap[order[i - 1]] - 0.35, 3),
                "type": "grid" if i in (1, len(order) - 1) else "blinds",
            }
        )
    return {
        "order": order,
        "swap": swap,
        "audio": audio_start,
        "next": next_swap,
        "total": total,
        "transitions": transitions,
    }


def build(ep: dict, audio_manifest: dict) -> str:
    timing = compute_timing(ep, audio_manifest["scenes"])
    scenes_html = intro_scene(ep) + "".join(
        story_scene(s, PALETTE[s["accent"]]) for s in ep["stories"]
    ) + outro_scene(ep)

    audio_html = []
    for sid in timing["order"]:
        info = audio_manifest["scenes"][sid]
        audio_html.append(
            f'<audio id="a-{sid}" data-start="{timing["audio"][sid]}" '
            f'data-duration="{info["duration"]}" data-track-index="2" '
            f'src="{esc(info["file"])}"></audio>'
        )
    audio_html.append(
        f'<audio id="bgm" data-start="0" data-duration="{timing["total"]}" '
        f'data-track-index="3" data-volume="0.1" src="assets/audio/bgm.mp3"></audio>'
    )

    progress = "".join(f'<i id="pg-{i}"></i>' for i in range(len(timing["order"])))

    grid_cells = []
    centers = []
    for r in range(4):
        for c in range(4):
            dist = ((c - 1.5) ** 2 + (r - 1.5) ** 2) ** 0.5
            centers.append((dist, c, r))
    centers.sort(key=lambda x: x[0])
    for i, (_, c, r) in enumerate(centers):
        grid_cells.append(
            f'<i class="cell" style="left:{c * 480}px;top:{r * 270}px;background:{GRID_COLORS[i % len(GRID_COLORS)]}"></i>'
        )
    blinds = "".join(
        f'<i class="strip" style="top:{i * 180}px;background:{BLIND_COLORS[i % len(BLIND_COLORS)]}"></i>'
        for i in range(6)
    )

    data = {
        "order": ["sc-" + s for s in timing["order"]],
        "swap": {("sc-" + k): v for k, v in timing["swap"].items()},
        "audio": {("sc-" + k): v for k, v in timing["audio"].items()},
        "next": {("sc-" + k): v for k, v in timing["next"].items()},
        "total": timing["total"],
        "transitions": timing["transitions"],
        "accents": {("sc-" + s["scene"]): PALETTE[s["accent"]] for s in ep["stories"]},
        "flip": {("sc-" + s["scene"]): s.get("layout") == "right" for s in ep["stories"]},
        "storyIds": ["sc-" + s["scene"] for s in ep["stories"]],
    }

    html_out = (
        TEMPLATE.replace("__TITLE__", f'{esc(ep["series_cn"])} · {esc(ep["date_cn"])}')
        .replace("__SCENES__", scenes_html)
        .replace("__AUDIO__", "".join(audio_html))
        .replace("__GRID_CELLS__", "".join(grid_cells))
        .replace("__BLINDS__", blinds)
        .replace("__PROGRESS__", progress)
        .replace("__DATA__", json.dumps(data, ensure_ascii=False))
        .replace("__TOTAL__", str(timing["total"]))
        .replace("__DATE__", esc(ep["date_short"]))
        .replace("__WEEKDAY__", esc(ep["weekday"]))
        .replace("__EPNO__", esc(ep["episode_no"]))
        .replace("__TICKER__", esc(ep["outro"]["source_line"]))
    )
    return html_out, timing


TEMPLATE = r"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <title>__TITLE__</title>
    <style>
      @font-face {
        font-family: "Fusion Pixel";
        src: url("fonts/fusion-pixel-zh-hans.woff2") format("woff2");
        font-weight: 400;
        font-style: normal;
        font-display: block;
      }
      :root {
        --bg: #0d0f26;
        --bg2: #151a3c;
        --bg3: #1d2450;
        --outline: #050614;
        --ink: #f4f1ff;
        --dim: #9d98c7;
      }
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body {
        width: 1920px; height: 1080px; overflow: hidden;
        background: var(--bg); color: var(--ink);
        font-family: "Fusion Pixel";
      }
      #root { position: relative; width: 1920px; height: 1080px; overflow: hidden; background: var(--bg); }
      .scene { position: absolute; inset: 0; overflow: hidden; opacity: 0; }
      #sc-intro { opacity: 1; }
      .bg-check {
        position: absolute; inset: 0;
        background-image:
          repeating-linear-gradient(0deg, rgba(244, 241, 255, 0.035) 0 12px, transparent 12px 24px),
          repeating-linear-gradient(90deg, rgba(244, 241, 255, 0.025) 0 12px, transparent 12px 24px);
      }
      .ghost-no {
        position: absolute; right: -30px; top: -150px;
        font-size: 520px; line-height: 1; color: var(--a); opacity: 0.09;
        letter-spacing: -0.04em; font-variant-numeric: tabular-nums;
      }
      .ghost-word {
        position: absolute; left: -40px; bottom: -170px;
        font-size: 360px; line-height: 1; color: var(--a); opacity: 0.07;
        letter-spacing: 0.02em;
      }
      .band {
        position: absolute; left: -300px; top: 610px; width: 2600px; height: 140px;
        background: var(--a); opacity: 0.16; transform: rotate(-7deg);
      }
      .stars i { position: absolute; background: var(--a); opacity: 0.45; }
      .frame {
        position: absolute; inset: 0; z-index: 5;
        padding: 150px 120px 330px;
        display: flex; gap: 64px; align-items: center;
      }
      .flip .frame { flex-direction: row-reverse; }
      .col-text { flex: 1.15; min-width: 0; }
      .col-art { flex: 0.85; display: flex; justify-content: center; }
      .meta-row { display: flex; align-items: center; gap: 18px; margin-bottom: 30px; }
      .sec-chip {
        background: var(--a); color: var(--outline);
        font-size: 26px; line-height: 1; padding: 10px 16px 12px;
        border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline);
      }
      .kicker { font-size: 26px; color: var(--a); letter-spacing: 0.16em; }
      .ep { margin-left: auto; font-size: 24px; color: var(--dim); letter-spacing: 0.12em; }
      .headline {
        display: flex; flex-direction: column; gap: 6px;
        font-size: 92px; line-height: 1.22; letter-spacing: 0.01em;
        max-width: 940px; text-shadow: 6px 6px 0 var(--outline);
      }
      .hl-line { display: block; white-space: nowrap; }
      .points { list-style: none; margin-top: 42px; display: flex; flex-direction: column; gap: 20px; max-width: 880px; }
      .points li { display: flex; gap: 18px; align-items: flex-start; font-size: 36px; line-height: 1.4; }
      .points li::before {
        content: ""; flex: 0 0 18px; height: 18px; margin-top: 14px;
        background: var(--a); box-shadow: 4px 4px 0 var(--outline);
      }
      .points b { color: var(--a); font-weight: 400; }
      .source { margin-top: 38px; font-size: 24px; color: var(--dim); letter-spacing: 0.1em; }
      .art-panel {
        position: relative; width: 640px; height: 560px;
        background: var(--bg2); border: 4px solid var(--outline);
        box-shadow: 14px 14px 0 var(--a); padding: 40px; overflow: hidden;
      }
      .art-tag { position: absolute; top: 24px; right: 26px; font-size: 22px; color: var(--dim); letter-spacing: 0.12em; }
      .icon { position: relative; width: 180px; height: 180px; margin-bottom: 30px; }
      .icon svg { width: 180px; height: 180px; image-rendering: pixelated; }
      .stat-value {
        position: relative; font-size: 150px; line-height: 1; color: var(--a);
        text-shadow: 8px 8px 0 var(--outline); font-variant-numeric: tabular-nums;
      }
      .stat-label { position: relative; margin-top: 16px; font-size: 32px; letter-spacing: 0.12em; }
      .stripes {
        position: absolute; right: -40px; bottom: -40px; width: 300px; height: 300px;
        background: repeating-linear-gradient(45deg, var(--a) 0 24px, transparent 24px 48px);
        opacity: 0.16;
      }
      .caption {
        position: absolute; left: 120px; right: 120px; bottom: 100px; z-index: 20;
        display: flex; justify-content: center;
      }
      .cap-inner {
        max-width: 1660px; background: #0b0d20; border: 4px solid var(--outline);
        box-shadow: 8px 8px 0 var(--a); padding: 20px 34px;
        font-size: 40px; line-height: 1.5; letter-spacing: 0.02em; text-align: center;
      }
      .frame-intro {
        position: absolute; inset: 0; z-index: 5;
        padding: 170px 130px 300px;
        display: flex; gap: 80px; align-items: center;
      }
      .intro-left { flex: 1.25; }
      .intro-kicker { display: flex; align-items: center; gap: 20px; margin-bottom: 36px; }
      .sec-chip { background: var(--a); color: var(--outline); border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline); font-size: 26px; line-height: 1; padding: 10px 16px 12px; }
      .ack { font-size: 26px; color: var(--dim); letter-spacing: 0.14em; }
      .intro-title { display: flex; flex-direction: column; gap: 18px; }
      .intro-line1 { font-size: 120px; line-height: 1.15; letter-spacing: 0.02em; text-shadow: 6px 6px 0 var(--outline); }
      .intro-date {
        font-size: 200px; line-height: 1; color: var(--ink);
        text-shadow: 10px 10px 0 #ff5bd0; letter-spacing: 0.01em;
        font-variant-numeric: tabular-nums;
      }
      .intro-sub { display: flex; align-items: center; gap: 16px; margin-top: 40px; }
      .sub-box {
        font-size: 30px; color: var(--outline); background: #4de8ff;
        border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline);
        padding: 12px 18px;
      }
      .sub-box:nth-child(2) { background: #a8ff5b; }
      .sub-dim { font-size: 26px; color: var(--dim); letter-spacing: 0.16em; margin-left: 10px; }
      .intro-right { flex: 0.75; display: flex; flex-direction: column; align-items: center; gap: 40px; }
      .robot svg { width: 300px; height: 300px; image-rendering: pixelated; }
      .bars { display: flex; flex-direction: column; gap: 14px; }
      .bar { display: block; width: 300px; height: 26px; transform-origin: left center; }
      .frame-outro {
        position: absolute; inset: 0; z-index: 5;
        padding: 170px 130px 300px;
        display: flex; gap: 90px; align-items: center;
      }
      .out-left { flex: 1.2; }
      .out-kicker { margin-bottom: 36px; }
      .out-title { display: flex; flex-direction: column; gap: 10px; }
      .out-line { font-size: 88px; line-height: 1.3; text-shadow: 6px 6px 0 var(--outline); }
      .cta { display: flex; align-items: center; gap: 20px; margin-top: 46px; }
      .cta-box {
        font-size: 32px; color: var(--outline); background: #9d8cff;
        border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline); padding: 14px 22px;
      }
      .cta-arrow { font-size: 36px; color: #4de8ff; letter-spacing: 0.1em; }
      .source-line { margin-top: 42px; font-size: 20px; color: var(--dim); letter-spacing: 0.08em; max-width: 940px; }
      .out-right { flex: 0.8; display: flex; justify-content: center; }
      .mosaic { display: grid; grid-template-columns: repeat(4, 140px); gap: 18px; }
      .mosaic i { display: block; width: 140px; height: 140px; border: 4px solid var(--outline); box-shadow: 8px 8px 0 var(--outline); }
      #chrome { position: absolute; inset: 0; z-index: 60; pointer-events: none; }
      .topbar {
        position: absolute; top: 44px; left: 120px; right: 120px;
        display: flex; justify-content: space-between; align-items: flex-start;
      }
      .logo { font-size: 30px; letter-spacing: 0.1em; }
      .logo b { color: #ffd93d; font-weight: 400; }
      .top-right { display: flex; flex-direction: column; align-items: flex-end; gap: 12px; }
      .date { font-size: 22px; color: var(--dim); letter-spacing: 0.16em; }
      .live { display: flex; align-items: center; gap: 10px; font-size: 20px; color: #ff5d6c; letter-spacing: 0.2em; }
      .live i { display: inline-block; width: 14px; height: 14px; background: #ff5d6c; }
      #progress { display: flex; gap: 8px; }
      #progress i { display: block; width: 26px; height: 10px; background: #2a3060; border: 2px solid var(--outline); }
      .ticker {
        position: absolute; left: 0; right: 0; bottom: 0; height: 56px; z-index: 60;
        background: var(--outline); border-top: 4px solid #ffd93d;
        display: flex; align-items: center; padding: 0 36px;
      }
      .ticker span { font-size: 22px; color: var(--dim); letter-spacing: 0.16em; white-space: nowrap; }
      #scan {
        position: absolute; inset: 0; z-index: 55; pointer-events: none; opacity: 0.5;
        background: repeating-linear-gradient(0deg, rgba(255, 255, 255, 0.05) 0 2px, transparent 2px 6px);
      }
      #wipe-grid { position: absolute; inset: 0; z-index: 90; pointer-events: none; }
      #wipe-grid .cell { position: absolute; width: 480px; height: 270px; opacity: 0; }
      #wipe-blinds { position: absolute; inset: 0; z-index: 90; pointer-events: none; overflow: hidden; }
      #wipe-blinds .strip { position: absolute; left: 0; width: 1920px; height: 180px; }
      #fade { position: absolute; inset: 0; z-index: 95; background: #050614; opacity: 0; pointer-events: none; }
    </style>
    <script src="vendor/gsap.min.js"></script>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="__TOTAL__" data-width="1920" data-height="1080">
      __SCENES__
      <div id="scan" data-layout-ignore></div>
      <div id="chrome">
        <div class="topbar">
          <div class="logo"><b>PIXEL</b> AI DAILY</div>
          <div class="top-right">
            <span class="date">__DATE__ / __WEEKDAY__ · __EPNO__</span>
            <div id="progress">__PROGRESS__</div>
            <div class="live"><i id="live-dot"></i>LIVE</div>
          </div>
        </div>
        <div class="ticker"><span>__TICKER__</span></div>
      </div>
      <div id="wipe-grid" data-layout-ignore>__GRID_CELLS__</div>
      <div id="wipe-blinds" data-layout-ignore>__BLINDS__</div>
      <div id="fade" data-layout-ignore></div>
      __AUDIO__
    </div>
    <script>
      const T = __DATA__;
      const tl = gsap.timeline({ paused: true });
      window.__timelines = window.__timelines || {};

      const gridCells = document.querySelectorAll("#wipe-grid .cell");
      const strips = document.querySelectorAll("#wipe-blinds .strip");

      T.order.forEach(function (id, i) {
        if (i > 0) tl.set("#" + id, { opacity: 0 }, 0);
      });
      gridCells.forEach(function (c) { tl.set(c, { opacity: 0 }, 0); });
      strips.forEach(function (s) { tl.set(s, { x: -1920 }, 0); });

      function gridDissolve(oldId, newId, at) {
        gridCells.forEach(function (c, i) {
          tl.fromTo(c, { opacity: 0 }, { opacity: 1, duration: 0.08, ease: "steps(2)" }, at + i * 0.016);
        });
        const cover = at + (gridCells.length - 1) * 0.016 + 0.08;
        tl.set("#" + oldId, { opacity: 0 }, cover);
        tl.set("#" + newId, { opacity: 1 }, cover);
        gridCells.forEach(function (c, i) {
          tl.to(c, { opacity: 0, duration: 0.12, ease: "steps(2)" }, cover + 0.05 + i * 0.014);
        });
      }
      function blindsWipe(oldId, newId, at) {
        strips.forEach(function (s, i) {
          tl.fromTo(s, { x: -1920 }, { x: 0, duration: 0.16, ease: "power4.inOut" }, at + i * 0.03);
        });
        const cover = at + (strips.length - 1) * 0.03 + 0.16;
        tl.set("#" + oldId, { opacity: 0 }, cover);
        tl.set("#" + newId, { opacity: 1 }, cover);
        strips.forEach(function (s, i) {
          tl.to(s, { x: 1920, duration: 0.16, ease: "power4.inOut" }, cover + 0.05 + i * 0.03);
        });
      }

      function enterIntro(S) {
        tl.fromTo("#sc-intro .intro-kicker > *", { opacity: 0, y: -22 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(4)", stagger: 0.08 }, S + 0.15);
        tl.fromTo("#sc-intro .intro-char", { opacity: 0, y: 80, scale: 0.9 }, { opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "steps(6)", stagger: 0.05 }, S + 0.25);
        tl.fromTo("#sc-intro .intro-date", { opacity: 0, scale: 1.3 }, { opacity: 1, scale: 1, duration: 0.5, ease: "power4.out" }, S + 0.5);
        tl.fromTo("#sc-intro .intro-sub > *", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(3)", stagger: 0.09 }, S + 0.7);
        tl.fromTo("#sc-intro .robot svg", { scale: 0, rotation: -10 }, { scale: 1, rotation: 0, duration: 0.5, ease: "back.out(1.5)" }, S + 0.55);
        tl.fromTo("#sc-intro .bar", { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "steps(5)", stagger: 0.08 }, S + 0.4);
        tl.fromTo("#sc-intro .cap-inner", { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.26, ease: "steps(3)" }, T.audio["sc-intro"] - 0.15);
        tl.to("#sc-intro .ghost-word", { y: -20, duration: 3.4, repeat: 3, yoyo: true, ease: "sine.inOut" }, S + 0.4);
        tl.to("#sc-intro .band", { x: 26, duration: 2.8, repeat: 3, yoyo: true, ease: "sine.inOut" }, S + 0.3);
      }

      function enterStory(id, S, dir, idx) {
        const a = "#" + id;
        tl.fromTo(a + " .meta-row > *", { opacity: 0, y: -24 }, { opacity: 1, y: 0, duration: 0.26, ease: "steps(4)", stagger: 0.07 }, S + 0.12);
        tl.fromTo(a + " .headline", { opacity: 0, x: dir * -70, clipPath: "inset(0 100% 0 0)" }, { opacity: 1, x: 0, clipPath: "inset(0% 0% 0% 0%)", duration: 0.6, ease: "power4.out" }, S + 0.24);
        tl.fromTo(a + " .points li", { opacity: 0, x: dir * -46 }, { opacity: 1, x: 0, duration: 0.36, ease: "power3.out", stagger: 0.12 }, S + 0.5);
        tl.fromTo(a + " .source", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(3)" }, S + 0.72);
        tl.fromTo(a + " .art-panel", { opacity: 0, x: dir * -120, scale: 0.94 }, { opacity: 1, x: 0, scale: 1, duration: 0.55, ease: "steps(8)" }, S + 0.34);
        tl.fromTo(a + " .icon svg", { scale: 0, rotation: -6 }, { scale: 1, rotation: 0, duration: 0.4, ease: "back.out(1.7)" }, S + 0.58);
        tl.fromTo(a + " .stat-value", { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.42, ease: "expo.out" }, S + 0.66);
        tl.fromTo(a + " .stat-label", { opacity: 0 }, { opacity: 1, duration: 0.25, ease: "steps(2)" }, S + 0.86);
        tl.fromTo(a + " .cap-inner", { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.26, ease: "steps(3)" }, T.audio[id] - 0.15);
        const span = T.next[id] - S;
        tl.to(a + " .ghost-no", { y: idx % 2 === 0 ? -18 : 16, duration: 3.1, repeat: Math.max(1, Math.ceil(span / 3.1) - 1), yoyo: true, ease: "sine.inOut" }, S + 0.5);
        tl.to(a + " .band", { x: idx % 3 === 0 ? 30 : -24, duration: 2.7, repeat: Math.max(1, Math.ceil(span / 2.7) - 1), yoyo: true, ease: "sine.inOut" }, S + 0.4);
        tl.to(a + " .stars i", { opacity: idx % 2 === 0 ? 0.15 : 0.75, duration: 0.9, repeat: Math.max(1, Math.ceil(span / 0.9) - 1), yoyo: true, stagger: 0.07, ease: "steps(2)" }, S + 0.6);
      }

      function enterOutro(S) {
        tl.fromTo("#sc-outro .out-kicker > *", { opacity: 0, y: -20 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(4)" }, S + 0.15);
        tl.fromTo("#sc-outro .out-line", { opacity: 0, x: -60, clipPath: "inset(0 100% 0 0)" }, { opacity: 1, x: 0, clipPath: "inset(0% 0% 0% 0%)", duration: 0.55, ease: "power4.out", stagger: 0.12 }, S + 0.26);
        tl.fromTo("#sc-outro .mosaic i", { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.26, ease: "steps(3)", stagger: 0.05 }, S + 0.5);
        tl.fromTo("#sc-outro .cta", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.32, ease: "power3.out" }, S + 0.82);
        tl.fromTo("#sc-outro .source-line", { opacity: 0 }, { opacity: 1, duration: 0.3, ease: "steps(2)" }, S + 1.0);
        tl.fromTo("#sc-outro .cap-inner", { opacity: 0, y: 22 }, { opacity: 1, y: 0, duration: 0.26, ease: "steps(3)" }, T.audio["sc-outro"] - 0.15);
        tl.to("#sc-outro .ghost-word", { y: -18, duration: 3.2, repeat: 3, yoyo: true, ease: "sine.inOut" }, S + 0.4);
      }

      T.transitions.forEach(function (tr) {
        if (tr.type === "grid") gridDissolve(tr.old, tr.new, tr.t);
        else blindsWipe(tr.old, tr.new, tr.t);
      });

      tl.fromTo(".topbar", { opacity: 0, y: -22 }, { opacity: 1, y: 0, duration: 0.35, ease: "steps(4)" }, 0.15);
      tl.fromTo(".ticker", { opacity: 0 }, { opacity: 1, duration: 0.3, ease: "steps(2)" }, 0.3);

      enterIntro(T.swap["sc-intro"]);
      T.storyIds.forEach(function (id, i) {
        enterStory(id, T.swap[id], T.flip[id] ? 1 : -1, i);
      });
      enterOutro(T.swap["sc-outro"]);

      T.order.forEach(function (id, i) {
        if (i === 0) return;
        tl.to("#pg-" + i, { backgroundColor: (T.accents[id] || "#9d8cff"), duration: 0.12, ease: "steps(2)" }, T.swap[id]);
      });
      tl.to("#pg-0", { backgroundColor: "#ffd93d", duration: 0.12, ease: "steps(2)" }, 0.2);
      tl.to("#live-dot", { opacity: 0.1, duration: 0.6, repeat: Math.ceil(T.total / 1.2), yoyo: true, ease: "steps(2)" }, 0.4);
      tl.to("#fade", { opacity: 1, duration: 0.9, ease: "power2.in" }, T.total - 1.0);

      window.__timelines["main"] = tl;
      tl.seek(0);
    </script>
  </body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    args = ap.parse_args()

    ep = json.loads((EPISODES / f"{args.date}.json").read_text(encoding="utf-8"))
    audio = json.loads((EPISODES / f"{args.date}.audio.json").read_text(encoding="utf-8"))
    markup, timing = build(ep, audio)
    out = VIDEO / "index.html"
    out.write_text(markup, encoding="utf-8")
    print(f"wrote {out} (total {timing['total']:.1f}s)")


if __name__ == "__main__":
    main()
