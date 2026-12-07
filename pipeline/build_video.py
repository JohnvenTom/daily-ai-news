#!/usr/bin/env python3
"""Build the pixel-art HyperFrames composition with adaptive layouts, SRT, comment timeline, and cover."""
import argparse
import html
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
VIDEO = ROOT / "video"
EPISODES = ROOT / "data" / "episodes"

PALETTE = {
    "yellow": "#ffd93d", "cyan": "#4de8ff", "magenta": "#ff5bd0", "lime": "#a8ff5b",
    "orange": "#ff9a4d", "purple": "#9d8cff", "red": "#ff5d6c", "blue": "#4d9bff",
}
GRID_COLORS = ["#ffd93d", "#4de8ff", "#ff5bd0", "#a8ff5b", "#ff9a4d", "#9d8cff", "#4d9bff", "#ff5d6c"]
BLIND_COLORS = ["#ffd93d", "#4de8ff", "#ff5bd0", "#a8ff5b", "#ff9a4d", "#9d8cff"]

ICONS = {
    "chip": [
        "..a......a..", "..a......a..", "aaaaaaaaaaaa", "a.cccccccc.a", "a.c.bbbb.c.a",
        "a.c.b..b.c.a", "a.c.b..b.c.a", "a.c.bbbb.c.a", "a.cccccccc.a", "aaaaaaaaaaaa",
        "..a......a..", "..a......a..",
    ],
    "robot": [
        "....a..a....", "...aa..aa...", "....aaaa....", "..aaaaaaaa..", "..a.bb.bba..",
        "..a.b..b.a..", "..a.bb.bba..", "..aaaaaaaa..", "....a..a....", "...a....a...",
        "..aa....aa..", "............",
    ],
    "coin": [
        "....aaaa....", "..aabbbbaa..", ".abb....bba.", ".ab..aa..ba.", ".ab.aaaa.ba.",
        ".ab..aa..ba.", ".abb....bba.", "..aabbbbaa..", "....aaaa....", "............",
        "............", "............",
    ],
    "rocket": [
        ".....aa.....", "....abba....", "....abba....", "...aabbaa...", "...abbbba...",
        "...abbbba...", "..a.abba.a..", ".a..abba..a.", "a...aaaa...a", "....a..a....",
        "...a....a...", "............",
    ],
    "cube": [
        "..aaaaaaaa..", ".a........a.", "a.b......b.a", "a.bbbbbbbb.a", "a.b......b.a",
        "a.b.aaaa.b.a", "a.b.a..a.b.a", "a.b.aaaa.b.a", "a.b......b.a", "a.bbbbbbbb.a",
        ".a........a.", "..aaaaaaaa..",
    ],
    "phone": [
        "..aaaaaaaa..", "..a.bbbb.a..", "..a.b..b.a..", "..a.b..b.a..", "..a.b..b.a..",
        "..a.b..b.a..", "..a.b..b.a..", "..a.bbbb.a..", "..aaaaaaaa..", "....a..a....",
        "....aaaa....", "............",
    ],
    "eye": [
        "............", "..aaaaaaaa..", ".a........a.", "a.b......b.a", "a.b..aa..b.a",
        "a.b.aaaa.b.a", "a.b..aa..b.a", "a.b......b.a", ".a........a.", "..aaaaaaaa..",
        "............", "............",
    ],
    "lock": [
        "....aaaa....", "...a....a...", "...a....a...", "..aaaaaaaa..", "..abbbbbba..",
        "..ab.ccc.ba.", "..ab.c.c.ba.", "..ab.ccc.ba.", "..abbbbbba..", "..aaaaaaaa..",
        "............", "............",
    ],
    "car": [
        "............", "............", "...aaaaaa...", "..abbbbbba..", ".a.b....b.a.",
        ".a.abbbba.a.", "aaaaaaaaaaaa", "a.bb....bb.a", "a.ab....ba.a", "..aa....aa..",
        "..a......a..", "............",
    ],
    "chart": [
        "............", "..........a.", "..........a.", "......a...a.", "......a...a.",
        "..a...a...a.", "..a...a...a.", "..a...a...a.", "aaaaaaaaaaaa", "a..........a",
        "a..........a", "............",
    ],
}

STARS = [(0.12, 0.62), (0.31, 0.18), (0.46, 0.79), (0.58, 0.12), (0.67, 0.55), (0.81, 0.33), (0.89, 0.72), (0.22, 0.42)]


def esc(text) -> str:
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
        '<svg viewBox="0 0 12 12" width="180" height="180" xmlns="http://www.w3.org/2000/svg" '
        'shape-rendering="crispEdges">' + "".join(rects) + "</svg>"
    )


def stars_html(seed: int) -> str:
    parts = []
    for i, (fx, fy) in enumerate(STARS):
        x = int(fx * 1920)
        y = int((fy + ((seed * 0.13 + i * 0.04) % 0.2)) * 800) + 40
        size = 12 if i % 2 == 0 else 18
        parts.append(f'<i style="left:{x}px;top:{y}px;width:{size}px;height:{size}px"></i>')
    return "".join(parts)


def caps_html(sid: str, sentences: list[dict]) -> str:
    caps = "".join(
        f'<div class="cap" id="cap-{sid}-{i}">{esc(s["text"])}</div>' for i, s in enumerate(sentences)
    )
    return f'<div class="caps">{caps}</div>'


def layout_visual(scene: dict, accent: str) -> str:
    layout = scene.get("layout", "text")
    stat = scene.get("stat") or {}
    quote = scene.get("quote") or {}
    icon = svg_icon(scene.get("icon", "cube"), accent)
    section = esc(scene.get("section", ""))
    if layout == "image" and scene.get("image"):
        return f'''
      <div class="image-frame visual">
        <img src="{esc(scene["image"])}" alt="" />
        <div class="photo-tag">PHOTO / {section}</div>
      </div>'''
    if layout == "data" and stat.get("value"):
        bars = ""
        for b in (stat.get("bars") or [])[:3]:
            pct = max(1, min(100, int(b.get("pct", 0))))
            bars += (
                f'<div class="bar-row"><span class="bar-label">{esc(b.get("label", ""))}</span>'
                f'<div class="bar-track"><i style="width:{pct}%"></i></div>'
                f'<span class="bar-value">{esc(b.get("value", ""))}</span></div>'
            )
        return f'''
      <div class="art-panel visual{" has-bars" if bars else ""}">
        <div class="art-tag">DATA / {section}</div>
        <div class="icon">{icon}</div>
        <div class="stat-value">{esc(stat.get("value", ""))}</div>
        <div class="stat-label">{esc(stat.get("label", ""))}</div>
        <div class="bars">{bars}</div>
        <div class="stripes" data-layout-ignore></div>
      </div>'''
    if layout == "quote" and quote.get("text"):
        return f'''
      <div class="quote-panel visual">
        <div class="qmark">\u201c</div>
        <p class="quote-text">{esc(quote.get("text", ""))}</p>
        <div class="quote-who">\u2014 {esc(quote.get("who", ""))}</div>
      </div>'''
    return f'''
      <div class="art-panel text-panel visual">
        <div class="art-tag">TEXT / {section}</div>
        <div class="icon">{icon}</div>
        <div class="text-big">{esc(scene.get("section", "要闻"))}</div>
        <div class="text-sub">NO.{esc(scene.get("no", ""))}</div>
        <div class="stripes" data-layout-ignore></div>
      </div>'''


HEADLINE_BASE = {"text": 104, "image": 84, "quote": 88}
HEADLINE_AVAT = 880


def headline_font(lines: list[str], layout: str) -> int:
    base = HEADLINE_BASE.get(layout, 92)
    maxw = max((sum(1.0 if "一" <= c <= "鿿" else 0.55 for c in line) for line in lines), default=0.0)
    if not maxw or maxw * base <= HEADLINE_AVAT:
        return base
    size = max(56, int(HEADLINE_AVAT / maxw))
    print(f"[warn] headline overflow {maxw:.1f}u -> {size}px: {lines[0][:20]}")
    return size


def story_scene(scene: dict, accent: str, sentences: list[dict], seed: int) -> str:
    sid = "sc-" + scene["scene"]
    layout = scene.get("layout", "text")
    flip = " flip" if seed % 2 == 0 else ""
    title_lines = scene.get("title_lines") or [scene.get("title", "")]
    font_px = headline_font(title_lines, layout)
    headline = "".join(f'<span class="hl-line">{esc(line)}</span>' for line in title_lines)
    pts = "".join(f"<li><span><b>{esc(a)}</b> \u00b7 {esc(b)}</span></li>" for a, b in scene["points"])
    follow = '<span class="follow">跟进</span>' if scene.get("history_update") else ""
    meta = (
        f'<span class="sec-chip">{esc(scene.get("section", "要闻"))}</span>'
        f'<span class="kicker">{esc(scene.get("kicker", "AI"))}</span>{follow}'
        f'<span class="ep">NO.{esc(scene.get("no", ""))}</span>'
    )
    sources = scene.get("sources") or []
    main = sources[0]["name"] if sources else ""
    extra = len(sources) - 1
    source = (
        '<div class="source">SOURCE // ' + esc(main)
        + (f'<span class="src-plus">+{extra} 源</span>' if extra > 0 else "")
        + "</div>"
    )
    return f"""
<section class="scene story layout-{esc(layout)}{flip}" id="{sid}" style="--a:{accent}">
  <div class="bg-check" data-layout-ignore></div>
  <div class="ghost-no" data-layout-ignore>{esc(scene.get("no", ""))}</div>
  <div class="band" data-layout-ignore></div>
  <div class="stars" data-layout-ignore>{stars_html(seed)}</div>
  <div class="frame">
    <div class="col-text">
      <div class="meta-row">{meta}</div>
      <h2 class="headline" style="font-size:{font_px}px">{headline}</h2>
      <ul class="points">{pts}</ul>
      {source}
    </div>
    <div class="col-art">{layout_visual(scene, accent)}</div>
  </div>
  {caps_html(scene["scene"], sentences)}
</section>
"""


def intro_scene(ep: dict, minutes: int, sentences: list[dict]) -> str:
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
    title_html = (
        f'<span class="intro-line1">{"".join(chars)}</span>'
        f'<span class="intro-date">{esc(intro["title_lines"][1])}</span>'
    )
    sub_boxes = (
        f'<span class="sub-box">{len(ep["stories"])} 条要闻</span>'
        f'<span class="sub-box">{minutes} 分钟</span>'
        f'<span class="sub-dim">{esc(ep["date_short"].replace(".", " / "))}</span>'
    )
    bars = "".join(f'<i class="bar reel" style="background:{c}"></i>' for c in BLIND_COLORS)
    highlights = (intro.get("highlights") or [])[:3]
    if highlights:
        cards = "".join(
            f'<div class="top3-card" style="--a:{BLIND_COLORS[i % len(BLIND_COLORS)]}">'
            f'<span class="top3-cat">{esc(h.get("category", ""))}</span>'
            f'<span class="top3-title">{esc(h.get("title", ""))}</span></div>'
            for i, h in enumerate(highlights)
        )
        right_html = (
            f'<div class="intro-right"><div class="top3">{cards}</div>'
            f'<div class="robot small">{svg_icon("robot", "#ffd93d")}</div></div>'
        )
    else:
        right_html = (
            f'<div class="intro-right"><div class="robot">{svg_icon("robot", "#ffd93d")}</div>'
            f'<div class="bars">{bars}</div></div>'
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
        <span class="sec-chip">{esc(intro.get("kicker", "DAILY BRIEF"))}</span>
        <span class="ack">EVENING \u00b7 19:00</span>
      </div>
      <h1 class="intro-title">{title_html}</h1>
      <div class="intro-sub">{sub_boxes}</div>
    </div>
    {right_html}
  </div>
  {caps_html("intro", sentences)}
</section>
"""


def outro_scene(ep: dict, sentences: list[dict]) -> str:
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
      <div class="out-kicker"><span class="sec-chip">{esc(outro.get("kicker", "TOMORROW 19:00"))}</span></div>
      <h2 class="out-title">{lines}</h2>
      <div class="cta"><span class="cta-box">每天 19:00 更新</span><span class="cta-arrow">&#9654;&#9654;</span></div>
      <div class="source-line">{esc(outro.get("source_line", ""))}</div>
    </div>
    <div class="out-right"><div class="mosaic">{mosaic}</div></div>
  </div>
  {caps_html("outro", sentences)}
</section>
"""


def compute_timing(ep: dict, audio: dict) -> dict:
    scenes = [ep["intro"], *ep.get("stories", []), ep["outro"]]
    order = [s["scene"] for s in scenes]
    swap, audio_start, next_swap = {}, {}, {}
    swap["intro"] = 0.0
    audio_start["intro"] = 0.4
    prev_end = audio_start["intro"] + audio["intro"]["duration"]
    for sid in order[1:]:
        boundary = prev_end + 0.55
        swap[sid] = round(boundary + 0.35, 3)
        audio_start[sid] = round(boundary + 0.75, 3)
        prev_end = audio_start[sid] + audio[sid]["duration"]
    total = round(prev_end + 2.0, 3)
    for i, sid in enumerate(order):
        next_swap[sid] = swap[order[i + 1]] if i + 1 < len(order) else total
    transitions = []
    for i in range(1, len(order)):
        transitions.append({
            "old": "sc-" + order[i - 1],
            "new": "sc-" + order[i],
            "t": round(next_swap[order[i - 1]] - 0.35, 3),
            "type": "grid" if i in (1, len(order) - 1) else "blinds",
        })
    return {"order": order, "swap": swap, "audio": audio_start, "next": next_swap,
            "total": total, "transitions": transitions}


def srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def mmss(sec: float) -> str:
    return f"{int(sec // 60):02d}:{int(sec % 60):02d}"


def cap_texts(scenes_html: str) -> dict:
    result = {}
    for m in re.finditer(r'<div class="cap" id="(cap-[^"]+)">(.*?)</div>', scenes_html, re.S):
        result[m.group(1)] = html.unescape(m.group(2)).strip()
    return result


def build(ep: dict, audio_manifest: dict, cfg: dict):
    manifest = audio_manifest["scenes"]
    timing = compute_timing(ep, manifest)
    minutes = max(1, round(timing["total"] / 60))

    scenes_html = intro_scene(ep, minutes, manifest["intro"]["sentences"])
    scenes_html += "".join(
        story_scene(s, PALETTE[s["accent"]], manifest[s["scene"]]["sentences"], i + 1)
        for i, s in enumerate(ep["stories"])
    )
    scenes_html += outro_scene(ep, manifest["outro"]["sentences"])

    audio_html = []
    for sid in timing["order"]:
        info = manifest[sid]
        audio_html.append(
            f'<audio id="a-{sid}" data-start="{timing["audio"][sid]}" data-duration="{info["duration"]}" '
            f'data-track-index="2" src="{esc(info["file"])}"></audio>'
        )
    audio_html.append(
        f'<audio id="bgm" data-start="0" data-duration="{timing["total"]}" data-track-index="3" '
        f'data-volume="{cfg["video"]["bgm_volume"]}" src="assets/audio/{ep["id"]}/bgm.mp3"></audio>'
    )

    progress = "".join(f'<i id="pg-{i}"></i>' for i in range(len(timing["order"])))
    centers = sorted(
        [(((c - 1.5) ** 2 + (r - 1.5) ** 2) ** 0.5, c, r) for r in range(4) for c in range(4)],
        key=lambda x: x[0],
    )
    grid_cells = "".join(
        f'<i class="cell" style="left:{c * 480}px;top:{r * 270}px;background:{GRID_COLORS[i % len(GRID_COLORS)]}"></i>'
        for i, (_, c, r) in enumerate(centers)
    )
    blinds = "".join(
        f'<i class="strip" style="top:{i * 180}px;background:{BLIND_COLORS[i % len(BLIND_COLORS)]}"></i>'
        for i in range(6)
    )

    captions = []
    for sid in timing["order"]:
        base = timing["audio"][sid]
        for i, sent in enumerate(manifest[sid]["sentences"]):
            captions.append({"el": f"cap-{sid}-{i}",
                             "start": round(base + sent["start"], 3),
                             "end": round(base + sent["end"], 3)})

    data = {
        "order": ["sc-" + s for s in timing["order"]],
        "swap": {"sc-" + k: v for k, v in timing["swap"].items()},
        "audio": {"sc-" + k: v for k, v in timing["audio"].items()},
        "next": {"sc-" + k: v for k, v in timing["next"].items()},
        "total": timing["total"],
        "transitions": timing["transitions"],
        "accents": {"sc-" + s["scene"]: PALETTE[s["accent"]] for s in ep["stories"]},
        "layouts": {"sc-" + s["scene"]: s.get("layout", "text") for s in ep["stories"]},
        "storyIds": ["sc-" + s["scene"] for s in ep["stories"]],
        "flip": {"sc-" + s["scene"]: (i % 2 == 1) for i, s in enumerate(ep["stories"])},
        "captions": captions,
    }

    html_out = (
        TEMPLATE.replace("__TITLE__", f'{esc(ep["series_cn"])} \u00b7 {esc(ep["date_cn"])}')
        .replace("__SCENES__", scenes_html)
        .replace("__AUDIO__", "".join(audio_html))
        .replace("__GRID_CELLS__", grid_cells)
        .replace("__BLINDS__", blinds)
        .replace("__PROGRESS__", progress)
        .replace("__DATA__", json.dumps(data, ensure_ascii=False))
        .replace("__TOTAL__", str(timing["total"]))
        .replace("__DATE__", esc(ep["date_short"]))
        .replace("__WEEKDAY__", esc(ep["weekday"]))
        .replace("__EPNO__", esc(ep["episode_no"]))
        .replace("__TICKER__", esc(ep["outro"].get("source_line", "")))
    )

    texts = cap_texts(scenes_html)
    srt_lines = []
    for idx, cap in enumerate(captions, 1):
        end = cap["end"] + 0.2
        if idx < len(captions) and captions[idx]["start"] < end:
            end = captions[idx]["start"] - 0.02
        srt_lines.append(f"{idx}\n{srt_time(cap['start'])} --> {srt_time(end)}\n{texts.get(cap['el'], '')}\n")
    comments = []
    for scene in [ep["intro"], *ep["stories"], ep["outro"]]:
        sid = scene["scene"]
        label = scene.get("title") or " ".join(scene.get("title_lines", [])) or scene.get("kicker", "")
        comments.append(f"{mmss(timing['swap'][sid])} {label}")

    cover = build_cover(ep, timing)
    return html_out, timing, "\n".join(srt_lines), "\n".join(comments), cover


def build_cover(ep: dict, timing: dict) -> str:
    def colorize(text: str) -> str:
        out = []
        for i, ch in enumerate(text):
            if ch.strip() == "":
                out.append(" ")
            else:
                out.append(f'<span style="color:{GRID_COLORS[i % len(GRID_COLORS)]}">{esc(ch)}</span>')
        return "".join(out)

    def cover_title(story: dict) -> str:
        lines = story.get("title_lines") or [story.get("title", "")]
        text = ""
        for line in lines:
            candidate = f"{text} {line}".strip()
            if text and len(candidate) > 14:
                break
            text = candidate
        return text[:16]

    accents = ["#ffd93d", "#4de8ff", "#ff5bd0"]
    cards = ""
    for i, story in enumerate(ep["stories"][:3]):
        accent = accents[i % len(accents)]
        cards += f'''
      <div class="card">
        <span class="num" style="color:{accent}">{esc(story.get("no", f"{i+1:02d}"))}</span>
        <div class="card-body">
          <div class="cat" style="color:{accent}">{esc(story.get("section", ""))}</div>
          <div class="t">{esc(cover_title(story))}</div>
        </div>
      </div>'''

    brand = colorize("像素 AI 日报")
    date_big = ep["date_short"][5:]
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<style>
@font-face {{ font-family:"Fusion Pixel"; src:url("../fonts/fusion-pixel-zh-hans.woff2") format("woff2"); font-display:block; }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:1146px; height:717px; overflow:hidden; background:#0d0f26; color:#f4f1ff; font-family:"Fusion Pixel"; }}
#cover {{ position:relative; width:1146px; height:717px; overflow:hidden; }}
.chk {{ position:absolute; inset:0; background-image:repeating-linear-gradient(0deg,rgba(244,241,255,.04) 0 10px,transparent 10px 20px),repeating-linear-gradient(90deg,rgba(244,241,255,.03) 0 10px,transparent 10px 20px); }}
.ghost {{ position:absolute; right:-30px; bottom:-60px; font-size:300px; color:#ffd93d; opacity:.08; line-height:1; letter-spacing:-.03em; }}
.band {{ position:absolute; left:-80px; top:420px; width:1400px; height:110px; background:#ffd93d; opacity:.13; transform:rotate(-4deg); }}
.stars i {{ position:absolute; width:12px; height:12px; background:#ffd93d; opacity:.55; }}
.top {{ position:absolute; top:34px; left:48px; right:48px; display:flex; justify-content:space-between; font-size:22px; color:#9d98c7; letter-spacing:.14em; }}
.top b {{ color:#ffd93d; font-weight:400; }}
.left {{ position:absolute; left:48px; top:98px; width:520px; }}
.brand {{ font-size:74px; line-height:1.12; letter-spacing:.02em; text-shadow:6px 6px 0 #050614; }}
.date {{ margin-top:10px; font-size:132px; line-height:.95; letter-spacing:.01em; text-shadow:10px 10px 0 #ff5bd0; font-variant-numeric:tabular-nums; }}
.chips {{ display:flex; gap:12px; margin-top:26px; }}
.chip {{ background:#4de8ff; color:#050614; border:3px solid #050614; box-shadow:5px 5px 0 #050614; padding:8px 14px 10px; font-size:22px; }}
.chip.alt {{ background:#a8ff5b; }}
.sub {{ margin-top:20px; font-size:20px; color:#9d98c7; letter-spacing:.14em; }}
.cards {{ position:absolute; right:44px; top:96px; width:520px; display:flex; flex-direction:column; gap:16px; }}
.card {{ display:flex; gap:14px; align-items:center; background:#151a3c; border:3px solid #050614; box-shadow:7px 7px 0 #050614; padding:14px 16px; min-height:116px; }}
.num {{ font-size:54px; line-height:1; min-width:76px; text-shadow:4px 4px 0 #050614; font-variant-numeric:tabular-nums; }}
.card-body {{ min-width:0; }}
.cat {{ font-size:18px; letter-spacing:.14em; margin-bottom:4px; }}
.t {{ font-size:34px; line-height:1.24; color:#f4f1ff; }}
.bottom {{ position:absolute; left:0; right:0; bottom:0; height:58px; background:#050614; border-top:3px solid #ffd93d; display:flex; align-items:center; justify-content:space-between; padding:0 40px; font-size:20px; color:#9d98c7; letter-spacing:.12em; }}
.bottom b {{ color:#ffd93d; font-weight:400; }}
</style>
<script src="../vendor/gsap.min.js"></script>
</head>
<body>
<div id="cover" data-composition-id="cover" data-width="1146" data-height="717" data-start="0" data-duration="0.2">
  <div class="chk"></div><div class="ghost">AI</div>
  <div class="stars">
    <i style="left:120px;top:70px"></i><i style="left:980px;top:80px;width:16px;height:16px"></i>
    <i style="left:860px;top:600px"></i><i style="left:400px;top:620px;width:15px;height:15px"></i>
  </div>
  <div class="band"></div>
  <div class="top"><span><b>PIXEL</b> AI DAILY</span><span>{esc(ep["date_short"])} / {esc(ep["weekday"])} · {esc(ep["episode_no"])}</span></div>
  <div class="left">
    <div class="brand">{brand}</div>
    <div class="date">{esc(date_big)}</div>
    <div class="chips"><span class="chip">{len(ep["stories"])} 条要闻</span><span class="chip alt">每天 19:00</span></div>
    <div class="sub">DEEP BRIEF · PIXEL AI DAILY</div>
  </div>
  <div class="cards">{cards}
  </div>
  <div class="bottom"><span><b>PIXEL</b> AI DAILY · 今天的 AI 世界，三分钟看明白</span><span>{esc(ep["episode_no"].replace("EP.", "VOL."))}</span></div>
</div>
<script>window.__timelines = window.__timelines || {{}}; window.__timelines["cover"] = gsap.timeline({{ paused: true }});</script>
</body>
</html>
"""


def build_sfx_actions(ep: dict, timing: dict) -> dict:
    acts: list[dict] = []

    def push(action: str, at_sec: float | None = None, **extra) -> None:
        item = {"action": action, **extra}
        if at_sec is not None:
            item["at_sec"] = round(float(at_sec), 3)
        acts.append(item)

    push("whoosh", 0.08, duration_sec=0.7, peak_at_sec=0.35, direction="ltr",
         gain_db=-8, label="开场标题扫入")
    highlights = (ep["intro"].get("highlights") or [])[:3]
    pans = [-0.28, 0.28, 0.0]
    for i, _ in enumerate(highlights):
        push("soft_click", 0.94 + i * 0.12, pan=pans[i], gain_db=-12, label=f"今日重点卡 {i + 1}")
    if highlights:
        push("select", peak_at_sec=1.42, gain_db=-9, label="开场三件事定格")

    for i, tr in enumerate(timing.get("transitions", [])):
        sid = tr["new"][3:] if tr["new"].startswith("sc-") else tr["new"]
        cut = timing["swap"].get(sid)
        if cut is None:
            continue
        push("match_cut", cut, duration_sec=0.6, direction="ltr" if i % 2 == 0 else "rtl",
             gain_db=-7, label=f"切镜 {tr.get('type', '')}".strip())

    for idx, story in enumerate(ep.get("stories", [])):
        sid = story["scene"]
        start = timing["swap"].get(sid)
        if start is None:
            continue
        pan = -0.22 if idx % 2 == 0 else 0.22
        push("soft_click", start + 0.24, pan=pan, gain_db=-12, label=f"{sid} 标题落位")
        push("whoosh", start + 0.34, duration_sec=0.55, peak_at_sec=start + 0.55,
             direction="rtl" if idx % 2 == 0 else "ltr", gain_db=-10, label=f"{sid} 视觉面板滑入")
        offset = {"data": 0.72, "text": 0.58, "quote": 0.5}.get(story.get("layout", "text"))
        if offset is not None:
            push("soft_click", start + offset, pan=pan, gain_db=-12, label=f"{sid} 内容落位")

    outro_start = timing["swap"].get("outro")
    if outro_start is not None:
        push("select", peak_at_sec=outro_start + 1.05, gain_db=-9, label="收尾定格")

    actions = [a for a in acts if a.get("at_sec") is None or 0 <= a["at_sec"] <= timing["total"] - 0.05]
    return {"duration_sec": round(timing["total"], 3), "seed": 42, "actions": actions}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    ep = json.loads((EPISODES / f"{args.date}.json").read_text(encoding="utf-8"))
    audio = json.loads((EPISODES / f"{args.date}.audio.json").read_text(encoding="utf-8"))
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))

    markup, timing, srt, comments, cover = build(ep, audio, cfg)
    (VIDEO / "index.html").write_text(markup, encoding="utf-8")
    (VIDEO / "cover").mkdir(exist_ok=True)
    (VIDEO / "cover" / "cover.html").write_text(cover, encoding="utf-8")
    out_dir = ROOT / "out" / args.date
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "subtitles.srt").write_text(srt, encoding="utf-8")
    (out_dir / "comment.txt").write_text(comments, encoding="utf-8")
    (out_dir / "episode.json").write_text(json.dumps(ep, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "composition.html").write_text(markup, encoding="utf-8")
    (out_dir / "cover.html").write_text(cover, encoding="utf-8")
    (out_dir / "sfx-actions.json").write_text(
        json.dumps(build_sfx_actions(ep, timing), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote index.html + cover.html + srt + comment (total {timing['total']:.1f}s, {len(timing['order'])} scenes)")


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
        font-weight: 400; font-style: normal; font-display: block;
      }
      :root {
        --bg: #0d0f26; --bg2: #151a3c; --bg3: #1d2450; --outline: #050614;
        --ink: #f4f1ff; --dim: #9d98c7;
      }
      * { margin: 0; padding: 0; box-sizing: border-box; }
      html, body {
        width: 1920px; height: 1080px; overflow: hidden;
        background: var(--bg); color: var(--ink); font-family: "Fusion Pixel";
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
        font-size: 360px; line-height: 1; color: var(--a); opacity: 0.07; letter-spacing: 0.02em;
      }
      .band {
        position: absolute; left: -300px; top: 610px; width: 2600px; height: 140px;
        background: var(--a); opacity: 0.16; transform: rotate(-7deg);
      }
      .stars i { position: absolute; background: var(--a); opacity: 0.45; }
      .frame {
        position: absolute; inset: 0; z-index: 5;
        padding: 150px 120px 330px; display: flex; gap: 64px; align-items: center;
      }
      .flip .frame { flex-direction: row-reverse; }
      .col-text { flex: 1.15; min-width: 0; }
      .col-art { flex: 0.85; display: flex; justify-content: center; }
      .meta-row { display: flex; align-items: center; gap: 18px; margin-bottom: 30px; }
      .sec-chip {
        background: var(--a); color: var(--outline); font-size: 26px; line-height: 1;
        padding: 10px 16px 12px; border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline);
      }
      .kicker { font-size: 26px; color: var(--a); letter-spacing: 0.16em; }
      .ep { margin-left: auto; font-size: 24px; color: var(--dim); letter-spacing: 0.12em; }
      .follow {
        font-size: 20px; color: var(--outline); background: #9d8cff;
        border: 3px solid var(--outline); padding: 6px 10px;
      }
      .headline {
        display: flex; flex-direction: column; gap: 6px;
        font-size: 92px; line-height: 1.22; letter-spacing: 0.01em;
        max-width: 940px; text-shadow: 6px 6px 0 var(--outline);
      }
      .hl-line { display: block; white-space: nowrap; }
      .layout-text .headline { font-size: 104px; max-width: 980px; }
      .layout-image .headline { font-size: 84px; max-width: 900px; }
      .layout-text .points li { font-size: 34px; }
      .layout-quote .headline { font-size: 88px; }
      .points { list-style: none; margin-top: 42px; display: flex; flex-direction: column; gap: 20px; max-width: 940px; }
      .points li { display: flex; gap: 18px; align-items: flex-start; font-size: 34px; line-height: 1.45; }
      .points li > span { text-wrap: balance; }
      .points li::before {
        content: ""; flex: 0 0 18px; height: 18px; margin-top: 14px;
        background: var(--a); box-shadow: 4px 4px 0 var(--outline);
      }
      .points b { color: var(--a); font-weight: 400; }
      .source { margin-top: 38px; font-size: 24px; color: var(--dim); letter-spacing: 0.1em; display: flex; align-items: center; gap: 12px; }
      .src-plus {
        font-size: 20px; background: var(--bg3); color: #4de8ff;
        border: 2px solid var(--outline); padding: 2px 8px; letter-spacing: 0.08em;
      }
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
      .image-frame {
        position: relative; width: 660px; height: 440px; overflow: hidden;
        background: var(--bg3); border: 4px solid var(--outline);
        box-shadow: 14px 14px 0 var(--a);
      }
      .image-frame img { width: 100%; height: 100%; object-fit: cover; display: block; transform-origin: center center; }
      .photo-tag {
        position: absolute; left: 16px; bottom: 14px; font-size: 20px; letter-spacing: 0.12em;
        background: var(--outline); color: var(--a); padding: 4px 10px; border: 2px solid var(--a);
      }
      .quote-panel {
        position: relative; width: 640px; min-height: 440px; padding: 42px 44px;
        background: var(--bg2); border: 4px solid var(--outline); box-shadow: 14px 14px 0 var(--a);
      }
      .qmark { font-size: 150px; line-height: 0.7; color: var(--a); opacity: 0.55; }
      .quote-text { font-size: 44px; line-height: 1.34; margin-top: 8px; text-shadow: 4px 4px 0 var(--outline); }
      .quote-who { margin-top: 24px; font-size: 30px; color: var(--a); letter-spacing: 0.06em; }
      .art-panel.has-bars { padding: 30px 34px; }
      .art-panel.has-bars .icon { width: 110px; height: 110px; margin-bottom: 14px; }
      .art-panel.has-bars .icon svg { width: 110px; height: 110px; }
      .art-panel.has-bars .stat-value { font-size: 112px; }
      .art-panel.has-bars .stat-label { font-size: 28px; margin-top: 10px; }
      .bars { position: relative; margin-top: 14px; display: flex; flex-direction: column; gap: 10px; }
      .bar-row { display: flex; align-items: center; gap: 10px; font-size: 20px; color: var(--ink); }
      .bar-label { width: 110px; color: var(--dim); }
      .bar-track { flex: 1; height: 18px; background: var(--bg3); border: 3px solid var(--outline); }
      .bar-track i { display: block; height: 100%; background: var(--a); transform-origin: left center; }
      .bar-value { width: 80px; text-align: right; color: var(--a); }
      .text-panel .text-big { position: relative; margin-top: 40px; font-size: 130px; line-height: 1; color: var(--a); opacity: 0.9; letter-spacing: 0.04em; }
      .text-panel .text-sub { position: relative; margin-top: 18px; font-size: 30px; color: var(--dim); letter-spacing: 0.14em; }
      .caps {
        position: absolute; left: 120px; right: 120px; bottom: 96px; z-index: 20;
        display: grid; justify-items: center; pointer-events: none;
      }
      .cap {
        grid-area: 1 / 1; max-width: 1560px; opacity: 0;
        background: #0b0d20; border: 4px solid var(--outline);
        box-shadow: 8px 8px 0 var(--a); padding: 16px 30px;
        font-size: 38px; line-height: 1.5; letter-spacing: 0.02em; text-align: center;
      }
      .frame-intro {
        position: absolute; inset: 0; z-index: 5;
        padding: 170px 130px 300px; display: flex; gap: 80px; align-items: center;
      }
      .intro-left { flex: 1.25; }
      .intro-kicker { display: flex; align-items: center; gap: 20px; margin-bottom: 36px; }
      .ack { font-size: 26px; color: var(--dim); letter-spacing: 0.14em; }
      .intro-title { display: flex; flex-direction: column; gap: 18px; }
      .intro-line1 { font-size: 120px; line-height: 1.15; letter-spacing: 0.02em; text-shadow: 6px 6px 0 var(--outline); }
      .intro-date {
        font-size: 200px; line-height: 1; color: var(--ink);
        text-shadow: 10px 10px 0 #ff5bd0; letter-spacing: 0.01em; font-variant-numeric: tabular-nums;
      }
      .intro-sub { display: flex; align-items: center; gap: 16px; margin-top: 40px; }
      .sub-box {
        font-size: 30px; color: var(--outline); background: #4de8ff;
        border: 4px solid var(--outline); box-shadow: 6px 6px 0 var(--outline); padding: 12px 18px;
      }
      .sub-box:nth-child(2) { background: #a8ff5b; }
      .sub-dim { font-size: 26px; color: var(--dim); letter-spacing: 0.16em; margin-left: 10px; }
      .intro-right { flex: 0.75; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 26px; }
      .top3 { display: flex; flex-direction: column; gap: 14px; width: 100%; }
      .top3-card {
        display: flex; gap: 14px; align-items: flex-start;
        background: rgba(13, 15, 38, 0.72); border: 4px solid var(--outline);
        box-shadow: 6px 6px 0 var(--outline); padding: 14px 16px;
      }
      .top3-cat {
        flex: 0 0 auto; font-size: 20px; line-height: 1; padding: 8px 10px;
        background: var(--a); color: var(--outline); border: 3px solid var(--outline);
      }
      .top3-title { font-size: 24px; line-height: 1.35; color: var(--ink); }
      .robot.small svg { width: 140px; height: 140px; }
      .robot svg { width: 300px; height: 300px; image-rendering: pixelated; }
      .bars-legend { display: flex; flex-direction: column; gap: 14px; }
      .bar.reel { display: block; width: 300px; height: 26px; transform-origin: left center; }
      .frame-outro {
        position: absolute; inset: 0; z-index: 5;
        padding: 170px 130px 300px; display: flex; gap: 90px; align-items: center;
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

      T.order.forEach(function (id, i) { if (i > 0) tl.set("#" + id, { opacity: 0 }, 0); });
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
        tl.fromTo("#sc-intro .intro-date", { opacity: 0, scale: 1.15 }, { opacity: 1, scale: 1, duration: 0.5, ease: "power4.out" }, S + 0.5);
        tl.fromTo("#sc-intro .intro-sub > *", { opacity: 0, y: 18 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(3)", stagger: 0.09 }, S + 0.7);
        tl.fromTo("#sc-intro .top3-card", { opacity: 0, x: 42 }, { opacity: 1, x: 0, duration: 0.36, ease: "steps(4)", stagger: 0.12 }, S + 0.9);
        tl.fromTo("#sc-intro .robot svg", { scale: 0, rotation: -10 }, { scale: 1, rotation: 0, duration: 0.5, ease: "back.out(1.5)" }, S + 0.55);
        tl.fromTo("#sc-intro .bar", { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: "steps(5)", stagger: 0.08 }, S + 0.4);
        tl.to("#sc-intro .ghost-word", { y: -20, duration: 3.4, repeat: 3, yoyo: true, ease: "sine.inOut" }, S + 0.4);
        tl.to("#sc-intro .band", { x: 26, duration: 2.8, repeat: 3, yoyo: true, ease: "sine.inOut" }, S + 0.3);
      }

      function enterStory(id, S, dir, idx) {
        const a = "#" + id;
        const layout = T.layouts[id];
        tl.fromTo(a + " .meta-row > *", { opacity: 0, y: -24 }, { opacity: 1, y: 0, duration: 0.26, ease: "steps(4)", stagger: 0.07 }, S + 0.12);
        tl.fromTo(a + " .headline", { opacity: 0, x: dir * -70, clipPath: "inset(0 100% 0 0)" }, { opacity: 1, x: 0, clipPath: "inset(0% 0% 0% 0%)", duration: 0.6, ease: "power4.out" }, S + 0.24);
        tl.fromTo(a + " .points li", { opacity: 0, x: dir * -46 }, { opacity: 1, x: 0, duration: 0.36, ease: "power3.out", stagger: 0.12 }, S + 0.5);
        tl.fromTo(a + " .source", { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(3)" }, S + 0.72);
        tl.fromTo(a + " .visual", { opacity: 0, x: dir * -120, scale: 0.95 }, { opacity: 1, x: 0, scale: 1, duration: 0.55, ease: "steps(8)" }, S + 0.34);
        if (layout === "data" || layout === "text") {
          tl.fromTo(a + " .icon svg", { scale: 0, rotation: -6 }, { scale: 1, rotation: 0, duration: 0.4, ease: "back.out(1.7)" }, S + 0.58);
        }
        if (layout === "data") {
          tl.fromTo(a + " .stat-value", { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.42, ease: "expo.out" }, S + 0.66);
          tl.fromTo(a + " .stat-label", { opacity: 0 }, { opacity: 1, duration: 0.25, ease: "steps(2)" }, S + 0.86);
        }
        if (layout === "image") {
          const kb = Math.max(3, (T.next[id] - S) - 0.9);
          tl.fromTo(a + " .image-frame img", { scale: 1.02 }, { scale: 1.08, duration: kb, ease: "none" }, S + 0.5);
        } else if (layout === "data") {
          tl.fromTo(a + " .bar-track i", { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: "steps(6)", stagger: 0.1 }, S + 0.72);
        } else if (layout === "quote") {
          tl.fromTo(a + " .quote-text", { opacity: 0, clipPath: "inset(0 0 100% 0)" }, { opacity: 1, clipPath: "inset(0% 0% 0% 0%)", duration: 0.6, ease: "power4.out" }, S + 0.5);
          tl.fromTo(a + " .quote-who", { opacity: 0, y: 16 }, { opacity: 1, y: 0, duration: 0.3, ease: "steps(3)" }, S + 0.8);
        } else {
          tl.fromTo(a + " .text-big", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.45, ease: "expo.out" }, S + 0.55);
        }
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

      T.captions.forEach(function (cap) {
        tl.fromTo("#" + cap.el, { opacity: 0 }, { opacity: 1, duration: 0.16, ease: "steps(3)" }, Math.max(0.05, cap.start - 0.06));
        tl.to("#" + cap.el, { opacity: 0, duration: 0.1, ease: "steps(2)" }, cap.end + 0.05);
        tl.set("#" + cap.el, { opacity: 0, visibility: "hidden" }, cap.end + 0.16);
      });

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


if __name__ == "__main__":
    main()
