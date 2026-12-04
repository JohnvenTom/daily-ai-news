#!/usr/bin/env python3
"""Synthesize a low-volume 8-bit style BGM loop of the exact video length."""
import argparse
import subprocess
import wave
from pathlib import Path

import numpy as np

SR = 44100
BPM = 86
BEAT = 60 / BPM
BAR = BEAT * 4
CHORDS = [
    (110.00, [0, 3, 7, 12, 7, 3, 0, 7]),   # Am
    (87.31, [0, 4, 7, 12, 7, 4, 0, 7]),    # F
    (130.81, [0, 4, 7, 12, 7, 4, 0, 7]),   # C
    (98.00, [0, 4, 7, 12, 7, 4, 0, 7]),    # G
]


def square(freq, dur, duty=0.25, vol=0.5):
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = (t * freq) % 1.0
    wave_ = np.where(phase < duty, 1.0, -1.0)
    env = np.minimum(1.0, np.arange(n) / (SR * 0.004)) * np.exp(-t * 9.0)
    return wave_ * env * vol


def triangle(freq, dur, vol=0.5):
    n = int(SR * dur)
    t = np.arange(n) / SR
    phase = (t * freq) % 1.0
    wave_ = 2.0 * np.abs(2.0 * phase - 1.0) - 1.0
    env = np.minimum(1.0, np.arange(n) / (SR * 0.01)) * np.exp(-t * 2.2)
    return wave_ * env * vol


def render_loop(seconds: float) -> np.ndarray:
    total = int(SR * seconds)
    buf = np.zeros(total, dtype=np.float64)
    rng = np.random.default_rng(20261204)

    bar_idx = 0
    pos = 0.0
    while pos < seconds - 0.1:
        root, arp = CHORDS[bar_idx % len(CHORDS)]
        bar_start = int(pos * SR)
        for step, semis in enumerate(arp):
            t0 = bar_start + int(step * (BEAT / 2) * SR)
            note = square(root * 2 * (2 ** (semis / 12)), BEAT / 2, duty=0.22, vol=0.10)
            end = min(total, t0 + len(note))
            if t0 < total:
                buf[t0:end] += note[: end - t0]
        bass = triangle(root / 2, BAR, vol=0.13)
        end = min(total, bar_start + len(bass))
        if bar_start < total:
            buf[bar_start:end] += bass[: end - bar_start]
        for beat in range(4):
            hat_t = bar_start + int(beat * BEAT * SR * 0.5 + BEAT * SR * 0.25)
            hat_len = int(SR * 0.03)
            end = min(total, hat_t + hat_len)
            if hat_t < total and end > hat_t:
                noise = rng.uniform(-1, 1, end - hat_t) * np.exp(-np.arange(end - hat_t) / (SR * 0.008))
                buf[hat_t:end] += noise * 0.025
        pos += BAR
        bar_idx += 1

    # gentle low-pass (exponential kernel) to tame square-wave harshness
    kernel = np.exp(-np.arange(160) / 45.0)
    kernel /= kernel.sum()
    buf = np.convolve(buf, kernel, mode="same")

    fade = int(SR * 1.5)
    buf[: int(SR * 0.8)] *= np.linspace(0, 1, int(SR * 0.8))
    if len(buf) > fade:
        buf[-fade:] *= np.linspace(1, 0, fade)
    peak = np.max(np.abs(buf)) or 1.0
    return (buf / peak * 0.32).astype(np.float64)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", default="video/assets/audio/bgm.mp3")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    samples = (render_loop(args.duration) * 32767).astype(np.int16)

    wav_path = out.with_suffix(".wav")
    with wave.open(str(wav_path), "wb") as wv:
        wv.setnchannels(1)
        wv.setsampwidth(2)
        wv.setframerate(SR)
        wv.writeframes(samples.tobytes())

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-codec:a", "libmp3lame", "-b:a", "128k", str(out)],
        check=True,
    )
    wav_path.unlink()
    print(f"bgm: {args.duration:.1f}s -> {out}")


if __name__ == "__main__":
    main()
