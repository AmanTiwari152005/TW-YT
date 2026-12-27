"""Original score + minimal sound design for "This Video Is Losing You".

Signature: a soft clock tick on every real second (it matches the live timer).
Tension in E minor while viewers are leaving; hard silence on "WAIT."; the
music turns bright (G major) when the solution starts. Everything sits well
under the voice (deep sidechain ducking + EQ pocket), then -14 LUFS master.
"""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000; HERE = R.HERE
T = R.TOTAL + 0.3; N = int(T * SR)
BPM = 120; BEAT = 0.5
rng = np.random.default_rng(21)
ss, se, G = R.seg_s, R.seg_e, R.G_START

def mtof(m): return 440 * 2 ** ((m - 69) / 12)
def lp(x, fc, o=2): b, a = butter(o, min(fc, SR / 2 - 100) / (SR / 2)); return lfilter(b, a, x)
def hp(x, fc, o=2): b, a = butter(o, fc / (SR / 2), "high"); return lfilter(b, a, x)
def bp(x, lo, hi, o=2): b, a = butter(o, [lo / (SR / 2), hi / (SR / 2)], "band"); return lfilter(b, a, x)
def add(buf, sig, t0, g=1.0, pan=0.0):
    i = int(t0 * SR)
    if i < 0: sig = sig[-i:]; i = 0
    if i >= len(buf): return
    sig = sig[: len(buf) - i]; l, r = np.cos((pan + 1) * np.pi / 4) * 1.41, np.sin((pan + 1) * np.pi / 4) * 1.41
    buf[i:i + len(sig), 0] += sig * g * l; buf[i:i + len(sig), 1] += sig * g * r

# ---------------------------------------------------------------- sounds
def tick(bright=1.0):
    n = int(0.05 * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * 2350 * t) * np.exp(-t * 260) + 0.5 * np.sin(2 * np.pi * 3900 * t) * np.exp(-t * 400)
    return (s + bp(rng.normal(0, 1, n), 2000, 6000) * np.exp(-t * 500) * 0.3) * bright
def sub(f, dur=0.45):
    n = int(dur * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.01) * np.exp(-t * 5)
def pad(notes, dur, bright=900):
    n = int(dur * SR); t = np.arange(n) / SR; s = np.zeros(n)
    for m in notes:
        f = mtof(m)
        for det in (-0.18, 0.0, 0.18):
            ph = rng.uniform(0, 1)
            s += 2 * (((f + det) * t + ph) % 1) - 1          # saw
    s = lp(s / (3 * len(notes)), bright, 2)
    return s * np.minimum(1, t / 0.4) * np.minimum(1, (dur - t) / 0.4)
def pluck(f, dur=0.6, tone=3000):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.4 * np.exp(-t * (5 + 2 * k)) for k in range(1, 6))
    return lp(s, tone) * np.minimum(1, t / 0.003)
def kick():
    n = int(0.35 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (50 + 70 * np.exp(-t * 35)) * t) * np.exp(-t * 9)
def shaker(v=1.0):
    n = int(0.06 * SR); t = np.arange(n) / SR
    return hp(rng.normal(0, 1, n), 7000) * np.exp(-t * 70) * 0.3 * v
def thud():
    n = int(0.5 * SR); t = np.arange(n) / SR
    return lp(np.sin(2 * np.pi * (42 + 50 * np.exp(-t * 20)) * t) * np.exp(-t * 7) + rng.normal(0, 1, n) * np.exp(-t * 60) * 0.15, 400)
def chime(notes=(84, 88, 91, 96)):
    out = np.zeros(int(1.4 * SR))
    for i, m in enumerate(notes):
        p = pluck(mtof(m), 1.2, 9000) * 0.5; o = int(i * 0.06 * SR); out[o:o + len(p)] += p[: len(out) - o]
    return out
def ping(m=88):
    n = int(0.5 * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * mtof(m) * t) + 0.3 * np.sin(2 * np.pi * mtof(m + 7) * t)) * np.exp(-t * 9) * np.minimum(1, t / 0.002)
def key_tap():
    n = int(0.04 * SR); t = np.arange(n) / SR
    return bp(rng.normal(0, 1, n), 1500, 5000) * np.exp(-t * 150) * 0.6
def pop():
    n = int(0.08 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (500 + 900 * np.exp(-t * 50)) * t) * np.exp(-t * 45) * 0.5

# ---------------------------------------------------------------- arrangement
WAIT0, WAIT1 = ss(1) - 0.02, ss(2) - 0.05
SOLVE = G[11]
L = np.zeros((N, 2))
EM = [(40, [52, 55, 59, 62]), (36, [52, 55, 60, 64]), (45, [57, 60, 64, 67]), (47, [54, 57, 59, 63])]   # Em C Am B
GM = [(43, [55, 59, 62, 66]), (40, [55, 59, 64, 67]), (36, [55, 60, 64, 67]), (38, [54, 57, 62, 66])]   # G Em C D
bar = 4 * BEAT
for b in range(int(T / bar) + 1):
    t0 = b * bar
    solve = t0 >= SOLVE - 0.01
    root, notes = (GM if solve else EM)[b % 4]
    add(L, pad(notes, bar + 0.5, 1400 if solve else 800), t0, 0.10 if solve else 0.09)
    for k in range(8):  # eighth-note sub pulse
        tk = t0 + k * BEAT / 2
        if not solve:
            add(L, sub(mtof(root - 12 + 12), 0.22), tk, 0.10 if k % 2 else 0.16)
        else:
            if k % 2 == 0: add(L, sub(mtof(root), 0.3), tk, 0.12)
    if solve:
        arp = [0, 1, 2, 3, 2, 1, 2, 3]
        for k in range(8):
            add(L, pluck(mtof(notes[arp[k]] + 12), 0.5, 3500), t0 + k * BEAT / 2, 0.07, -0.3 + 0.6 * (k % 2))
        for k in range(4): add(L, kick(), t0 + k * BEAT, 0.22)
        for k in range(8): add(L, shaker(0.8 if k % 2 else 0.4), t0 + k * BEAT / 2, 0.12, 0.3)
# feed section: tension hats accelerate
fs, fe = G[10], G[11]
tt = fs
while tt < fe:
    k = (tt - fs) / (fe - fs)
    add(L, shaker(0.5 + 0.8 * k), tt, 0.16, 0.2); tt += 0.25 - 0.125 * k
# the signature tick: every real second, all the way (not during WAIT)
for s in range(int(T) + 1):
    if WAIT0 - 0.05 < s < WAIT1: continue
    add(L, tick(1.0 if s % 5 else 1.4), float(s), 0.10, 0.25)

# hard silence on WAIT
t = np.arange(N) / SR
gate = np.ones(N); a, b = int(WAIT0 * SR), int(WAIT1 * SR)
gate[a:b] = 0; fade = int(0.25 * SR); gate[b:b + fade] = np.linspace(0, 1, fade)
L *= gate[:, None]
# hook a touch quieter, outro fade into loop (the loop tail starts the pulse again)
L *= np.where(t < WAIT0, 0.8, 1.0)[:, None]

# room
n = int(1.1 * SR); tir = np.arange(n) / SR
ir = rng.normal(0, 1, (n, 2)) * np.exp(-tir * 5)[:, None]; ir[:int(0.01 * SR)] = 0; ir[0] = 1
ir = ir / np.abs(ir).sum(0).max() * 5
wet = np.stack([fftconvolve(L[:, c], ir[:, c])[:N] for c in range(2)], 1)
mus = np.tanh((L * 0.85 + wet * 0.2) * 1.4) / np.tanh(1.4)

# ---------------------------------------------------------------- sound design (few, soft, on-picture)
SFX = np.zeros((N, 2))
add(SFX, thud(), WAIT0, 0.9)                                  # WAIT impact
add(SFX, pop(), ss(2) + 0.05, 0.5, 0.3)                        # green check
for g in (10, 12, 14): add(SFX, thud() * 0.7, ss(g), 0.55)     # GONE stamps
add(SFX, pop(), ss(20), 0.5)                                   # thumb stops
add(SFX, chime(), se(24) - 0.15, 0.45)                         # 0%
for i in range(3): add(SFX, ping(86 + i * 3), G[16] + 0.65 + i * 0.35, 0.28, -0.2 + 0.2 * i)  # notifications
for i in range(4): add(SFX, key_tap(), G[17] + 0.6 + i * 0.15, 0.35)                           # typing STAY

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, x.astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", SFX)
if os.environ.get("MUSIC_ONLY"): sys.exit(0)

# ---------------------------------------------------------------- mix + master
vo = os.path.join(HERE, "out", "vo.wav"); vid = os.path.join(HERE, "out", "video_noaudio.mp4")
out = os.path.join(HERE, "out", "techwebbed_this_video_is_losing_you.mp4"); tmp = os.path.join(HERE, "out", "mix.wav")
fc = ("[1:a]aformat=channel_layouts=stereo,highpass=f=70,equalizer=f=3000:t=q:w=1.2:g=1.5,"
      "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=140[vo];[vo]asplit=2[v1][v2];"
      "[2:a]volume=0.13,equalizer=f=2500:t=q:w=1.4:g=-5,lowpass=f=9000[m];"
      "[m][v2]sidechaincompress=threshold=0.02:ratio=9:attack=20:release=450[md];[3:a]volume=0.2[sx];"
      "[v1][md][sx]amix=inputs=3:normalize=0:duration=longest,alimiter=limit=0.95[mix]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", vo, "-i", os.path.join(HERE, "out", "music.wav"),
                "-i", os.path.join(HERE, "out", "sfx.wav"), "-filter_complex", fc, "-map", "[mix]", "-t", f"{R.TOTAL:.3f}", tmp], check=True)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
js = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
gain = -14.0 - float(js["input_i"])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out], check=True)
print("wrote", out)
