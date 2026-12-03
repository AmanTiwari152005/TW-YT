#!/usr/bin/env python3
"""Music + soft SFX for the "Spot the 5 mistakes" Reel, mastered to -14 LUFS and muxed.

120 BPM, D major (D - A - Bm - G). Hook: light plucks + pad. Countdown: filtered pulse that builds, soft clock
ticks. Reveals: full groove (kick, clap, bass, arp) with a soft marker tone on each mistake. Ask: groove holds.
End card: resolves and rings out. No whooshes, no game-like sounds.
"""
import json
import os
import re
import subprocess
import wave

import numpy as np
from scipy.signal import butter, sosfilt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
SR = 48000
rng = np.random.default_rng(5)


def midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def tv(d):
    return np.arange(int(d * SR)) / SR


def add(buf, t, x, g=1.0):
    s = int(round(t * SR))
    if s >= len(buf) or s + len(x) <= 0:
        return
    if s < 0:
        x, s = x[-s:], 0
    m = min(len(x), len(buf) - s)
    buf[s:s + m] += x[:m] * g


def lp(x, fc):
    return sosfilt(butter(2, min(fc, SR / 2 - 100), "low", fs=SR, output="sos"), x)


def hp(x, fc):
    return sosfilt(butter(2, fc, "high", fs=SR, output="sos"), x)


def reverb(x, secs=1.6, wet=0.25, seed=1):
    r = np.random.default_rng(seed)
    n = int(secs * SR)
    ir = r.standard_normal(n) * np.exp(-np.linspace(0, 6.5, n))
    ir = lp(ir, 7000)
    ir /= np.sqrt(np.sum(ir ** 2))
    L = 1 << int(np.ceil(np.log2(len(x) + n)))
    y = np.fft.irfft(np.fft.rfft(x, L) * np.fft.rfft(ir, L), L)[: len(x)]
    return (1 - wet) * x + wet * y


def pluck(note, dur, cut, v=1.0):
    t = tv(dur)
    f = midi(note)
    x = 2 * (f * t - np.floor(0.5 + f * t)) * 0.45 + np.sin(2 * np.pi * f * t) * 0.6
    x = lp(x, cut)
    return x * np.minimum(t / 0.003, 1) * np.exp(-t / 0.13) * 0.12 * v


def pad(notes, dur, v=1.0):
    t = tv(dur)
    x = np.zeros_like(t)
    for n in notes:
        for det in (-0.004, 0.0, 0.004):
            f = midi(n) * (1 + det)
            x += 2 * (f * t - np.floor(0.5 + f * t))
    x = lp(x, 1500)
    env = np.minimum(t / 0.4, 1) * np.minimum((dur - t) / 0.4, 1)
    return x * env * 0.012 * v


def kick(v=1.0):
    t = tv(0.35)
    ph = 2 * np.pi * np.cumsum(48 + 110 * np.exp(-t / 0.035)) / SR
    return np.sin(ph) * np.exp(-t / 0.17) * 0.9 * v


def clap(v=1.0):
    t = tv(0.25)
    n = hp(rng.standard_normal(len(t)), 1200)
    env = np.exp(-t / 0.06) + 0.6 * np.exp(-np.maximum(t - 0.012, 0) / 0.02) * (t > 0.012)
    return lp(n, 7000) * env * 0.28 * v


def hat(v=1.0, open_=False):
    t = tv(0.3 if open_ else 0.06)
    return hp(rng.standard_normal(len(t)), 7500) * np.exp(-t / (0.09 if open_ else 0.015)) * 0.16 * v


def bass(note, dur, v=1.0):
    t = tv(dur)
    f = midi(note)
    x = np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)
    return lp(x, 500) * np.minimum(t / 0.004, 1) * np.minimum((dur - t) / 0.02, 1) * 0.32 * v


PROG = [(38, [62, 66, 69]), (45, [61, 64, 69]), (47, [62, 66, 71]), (43, [62, 67, 71])]


def music(total, c):
    bpm = 120
    beat = 60 / bpm
    n = int(total * SR)
    D, B, A, P = (np.zeros(n) for _ in range(4))
    kicks = []
    i = 0
    while i * beat < total - 0.3:
        t = i * beat
        root, ch = PROG[(i // 4) % 4]
        bb = i % 4
        timer = c["timer"] <= t < c["reveal"]
        groove = t >= c["reveal"]
        end = t >= c["end"]
        if bb == 0:
            add(P, t, pad([x - 12 for x in ch], beat * 4, 1.0 if not timer else 0.8))
        arp = [ch[0], ch[1], ch[2], ch[1] + 12]
        cut = 1400 if t < c["timer"] else (900 + 2200 * (t - c["timer"]) / (c["reveal"] - c["timer"]) if timer
                                           else 3200)
        for q in range(4):
            if t < c["timer"] and q % 2:
                continue
            add(A, t + q * beat / 4, pluck(arp[(i * 4 + q) % 4] + 12, beat / 4 * 0.9, cut, 0.9))
        if timer:                                   # tension: pulsing bass 8ths, building
            k = (t - c["timer"]) / (c["reveal"] - c["timer"])
            for q in (0, 1):
                add(B, t + q * beat / 2, bass(root - 12, beat / 2 * 0.8, 0.5 + 0.5 * k))
        if groove:
            g = 1.05 if end else 1.0
            add(D, t, kick(0.9 * g))
            kicks.append(t)
            add(D, t + beat / 2, hat(0.8))
            if bb in (1, 3):
                add(D, t, clap(g))
            for q in (0, 1):
                add(B, t + q * beat / 2, bass(root - 12, beat / 2 * 0.85, 0.9))
            if t >= c["ask"]:
                add(D, t + beat / 2, hat(0.45, True))
        elif t < c["timer"] and bb == 0 and t > 0.4:
            add(D, t, kick(0.35))
        i += 1
    pump = np.ones(n)
    for k in kicks:
        s = int(k * SR)
        m = min(n - s, int(beat * SR))
        if m > 0:
            x = np.arange(m) / SR
            pump[s:s + m] = np.minimum(pump[s:s + m], 1 - 0.35 * np.exp(-x / 0.1))
    A = reverb(A, 1.3, 0.25, 3)
    P = reverb(P, 2.4, 0.4, 4)
    mono = D + (B + A) * pump + P
    side = (A * pump - np.roll(A * pump, 520)) * 0.35 + (P - np.roll(P, 900)) * 0.3
    out = np.stack([mono + side, mono - side], 1)
    out /= np.max(np.abs(out)) + 1e-9
    out = np.tanh(out * 1.3) / np.tanh(1.3)
    g = np.ones(n)
    fi = int(0.08 * SR)
    g[:fi] = np.linspace(0, 1, fi)
    fo = int(1.6 * SR)
    g[-fo:] *= np.linspace(1, 0, fo) ** 1.3
    return out * g[:, None] * 0.6


def sfx(kind):
    if kind == "pop":
        t = tv(0.09)
        f = 520 + 800 * np.exp(-t / 0.015)
        return 0.18 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.025) * np.minimum(t / 0.003, 1)
    if kind == "tick":
        t = tv(0.05)
        return 0.22 * np.sin(2 * np.pi * 1900 * t) * np.exp(-t / 0.008)
    if kind == "mark":
        t = tv(0.5)
        x = np.sin(2 * np.pi * midi(86) * t) + 0.4 * np.sin(2 * np.pi * midi(93) * t)
        return 0.11 * x * np.exp(-t / 0.15) * np.minimum(t / 0.003, 1)
    t = tv(1.2)                                         # ding
    x = sum(a * np.sin(2 * np.pi * midi(nn) * t) for nn, a in ((81, 1), (85, 0.5), (88, 0.4)))
    return 0.12 * x * np.exp(-t / 0.35) * np.minimum(t / 0.004, 1)


def write(path, x):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def run(cmd):
    return subprocess.run(cmd, check=True, capture_output=True, text=True)


def main():
    tl = json.load(open(os.path.join(OUT, "timeline.json")))
    total = tl["total"]
    m = music(total, tl["cues"])
    fx = np.zeros(len(m))
    for e in tl["sfx"]:
        add(fx, e["t"], sfx(e["kind"]))
    mix = m + np.stack([fx, fx], 1) * 0.9
    write(os.path.join(OUT, "mix_raw.wav"), mix / (np.max(np.abs(mix)) + 1e-9) * 0.9)
    src = os.path.join(OUT, "mix_raw.wav")
    meas = run(["ffmpeg", "-hide_banner", "-i", src, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                "-f", "null", "-"]).stderr
    j = json.loads(re.findall(r"\{[^{}]*\}", meas)[-1])
    norm = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
            f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:"
            "linear=true,alimiter=limit=0.84:level=false,aresample=48000")
    run(["ffmpeg", "-hide_banner", "-y", "-i", src, "-af", norm, os.path.join(OUT, "mix.wav")])
    final = os.path.join(OUT, "techwebbed_spot_5_mistakes.mp4")
    run(["ffmpeg", "-hide_banner", "-y", "-i", os.path.join(OUT, "video.mp4"), "-i", os.path.join(OUT, "mix.wav"),
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
         "-shortest", final])
    print("wrote", final)


if __name__ == "__main__":
    main()
