"""Original night-time score + sparse sound design for the A vs B Reel.

Warm FM electric piano (late-night feel), soft sub on the downbeat, a quiet
music-box arpeggio only in the recap. Few SFX, each tied to a story beat.
Mixed well under the voice (sidechain + EQ pocket), mastered to -14 LUFS.
"""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000; HERE = R.HERE
T = R.TOTAL + 0.3; N = int(T * SR)
BAR = 3.0                      # 80 BPM, 4/4
rng = np.random.default_rng(42)
ss, se = R.ss, R.se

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

def ep(f, dur, vel=1.0):
    """FM electric piano note."""
    n = int(dur * SR); t = np.arange(n) / SR
    idx = 1.6 * vel * np.exp(-t * 3.0) + 0.15
    s = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    tine = 0.18 * vel * np.sin(2 * np.pi * f * 14.0 * t) * np.exp(-t * 18)
    env = np.minimum(1, t / 0.004) * (np.exp(-t * 1.1) * 0.8 + 0.2 * np.exp(-t * 0.3))
    env *= np.minimum(1, (dur - t) / 0.3)
    trem = 1 + 0.12 * np.sin(2 * np.pi * 4.6 * t)
    return (s + tine) * env * trem
def sub(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.02) * np.exp(-t * 1.6) * np.minimum(1, (dur - t) / 0.2)
def pluck(f, dur=0.8, tone=6000):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.6 * np.exp(-t * (4 + 3 * k)) for k in range(1, 5))
    return lp(s, tone) * np.minimum(1, t / 0.002)
def ping(m, dur=0.9):
    n = int(dur * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * mtof(m) * t) + 0.25 * np.sin(2 * np.pi * mtof(m) * 3 * t) * np.exp(-t * 12)) * np.exp(-t * 5) * np.minimum(1, t / 0.002)
def thud():
    n = int(0.5 * SR); t = np.arange(n) / SR
    return lp(np.sin(2 * np.pi * (45 + 45 * np.exp(-t * 22)) * t) * np.exp(-t * 8) + rng.normal(0, 1, n) * np.exp(-t * 70) * 0.12, 500)
def pop():
    n = int(0.09 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (420 + 800 * np.exp(-t * 55)) * t) * np.exp(-t * 40) * 0.6
def key_tap():
    n = int(0.035 * SR); t = np.arange(n) / SR
    return bp(rng.normal(0, 1, n), 1800, 6000) * np.exp(-t * 160) * 0.5
def coins():
    out = np.zeros(int(1.2 * SR))
    for i, m in enumerate((88, 95, 100)):
        p = pluck(mtof(m), 1.0, 11000); o = int(i * 0.07 * SR); out[o:o + len(p)] += p[: len(out) - o] * 0.5
    return out
def rev_swell(notes, dur=0.7):
    s = sum(ep(mtof(m), dur + 0.6, 0.7) for m in notes)
    s = s[: int(dur * SR)][::-1]
    t = np.arange(len(s)) / SR
    return lp(s, 3500) * (t / dur) ** 1.5

# ---------------------------------------------------------------- music
L = np.zeros((N, 2))
# Fmaj9 - Em7 - Dm9 - Cmaj7 (descending, late-night)
PROG = [(41, [57, 60, 64, 67]), (40, [55, 59, 62, 67]), (38, [57, 60, 64, 65]), (36, [55, 59, 64, 67])]
RECAP0, RECAP1 = R.G[7], R.G[9]
for b in range(int(T / BAR) + 1):
    t0 = b * BAR
    root, notes = PROG[b % 4]
    # chord: soft roll, then a gentle re-strike on beat 3 (no drums)
    for i, m in enumerate(notes):
        add(L, ep(mtof(m), BAR * 0.55, 0.7), t0 + i * 0.025, 0.07, -0.4 + 0.27 * i)
        add(L, ep(mtof(m), BAR * 0.5, 0.45), t0 + BAR / 2 + 0.75 / 2 * 0 + i * 0.02, 0.045, 0.4 - 0.27 * i)
    add(L, sub(mtof(root), BAR * 0.9), t0, 0.22)
    if RECAP0 - 0.01 <= t0 < RECAP1 + BAR:   # quiet music-box arpeggio in the recap
        arp = [notes[0] + 12, notes[2] + 12, notes[3] + 12, notes[1] + 24]
        for k in range(8):
            add(L, pluck(mtof(arp[k % 4]), 0.7, 7000), t0 + k * BAR / 8, 0.035, -0.35 + 0.7 * (k % 2))
# brief hush during the rewind and "3 days earlier"
t = np.arange(N) / SR
g = np.ones(N)
for a0, a1 in ((se(5) - 0.05, ss(6) + 0.1), (ss(23) - 0.1, ss(23) + 0.35)):
    m = (t > a0) & (t < a1); g[m] = 0.35
g = np.convolve(g, np.ones(2400) / 2400, mode="same")
L *= g[:, None]
L *= np.minimum(1, t / 0.6)[:, None]

n = int(1.6 * SR); tir = np.arange(n) / SR
ir = rng.normal(0, 1, (n, 2)) * np.exp(-tir * 3.5)[:, None]; ir[: int(0.015 * SR)] = 0; ir[0] = 1
ir = ir / np.abs(ir).sum(0).max() * 6
wet = np.stack([fftconvolve(L[:, ch], ir[:, ch])[:N] for ch in range(2)], 1)
mus = np.tanh((lp(L.T, 6000).T * 0.85 + wet * 0.25) * 1.3) / np.tanh(1.3)

# ---------------------------------------------------------------- sound design
SFX = np.zeros((N, 2))
add(SFX, ping(76, 1.6), 0.05, 0.25)                                   # night bell
add(SFX, coins(), ss(3) + 0.1, 0.45, 0.35)                            # B gets paid
add(SFX, rev_swell([57, 60, 64, 67]), ss(6) - 0.68, 0.5)              # rewind
q = "photo studio near me"; st, en = ss(6) + 0.2, se(6) + 0.1
for i in range(len(q)): add(SFX, key_tap(), st + (en - st) * i / len(q), 0.35, 0.1)
add(SFX, thud(), ss(8), 0.5)                                          # NOWHERE
add(SFX, ping(88), ss(10) + 0.05, 0.25, 0.35)                         # #1
add(SFX, pop(), se(14) - 0.15, 0.45, 0.3)                             # Book now tap
add(SFX, pop(), ss(15) + 1.0, 0.4)                                    # message sent
add(SFX, thud() * 0.6, ss(17) + 0.6, 0.45, -0.3)                      # lead lost
add(SFX, ping(84), max(ss(18) + 2.4 if ss(18) + 2.4 < se(19) else se(19) - 0.4, ss(19) + 0.6), 0.28, 0.35)  # AI reply
add(SFX, thud() * 0.5, ss(20) + 0.45, 0.4, 0.3); add(SFX, coins(), ss(20) + 0.5, 0.35, 0.3)              # BOOKED
add(SFX, rev_swell([55, 59, 62, 67], 0.5), ss(23) - 0.5, 0.4)         # 3 days earlier
for i in range(4): add(SFX, ping(81 + [0, 4, 7, 12][i]), ss(24 + i), 0.22, -0.3 + 0.2 * i)   # four services lock in
for i in range(4): add(SFX, key_tap(), ss(30) + 0.1 + i * 0.11, 0.4)                          # typing TEST

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, x.astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", SFX)
if os.environ.get("MUSIC_ONLY"): sys.exit(0)

MV = float(os.environ.get("MV", "0.13")); SV = float(os.environ.get("SV", "0.2"))
vo = os.path.join(HERE, "out", "vo.wav"); vid = os.path.join(HERE, "out", "video_noaudio.mp4")
out = os.path.join(HERE, "out", "techwebbed_two_businesses_A_vs_B.mp4"); tmp = os.path.join(HERE, "out", "mix.wav")
fc = ("[1:a]aformat=channel_layouts=stereo,highpass=f=70,equalizer=f=3000:t=q:w=1.2:g=1.5,"
      "acompressor=threshold=-20dB:ratio=2.5:attack=8:release=140[vo];[vo]asplit=2[v1][v2];"
      f"[2:a]volume={MV},equalizer=f=2500:t=q:w=1.4:g=-5,lowpass=f=9000[m];"
      f"[m][v2]sidechaincompress=threshold=0.02:ratio=9:attack=20:release=450[md];[3:a]volume={SV}[sx];"
      "[v1][md][sx]amix=inputs=3:normalize=0:duration=longest,alimiter=limit=0.95[mix]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", vo, "-i", os.path.join(HERE, "out", "music.wav"),
                "-i", os.path.join(HERE, "out", "sfx.wav"), "-filter_complex", fc, "-map", "[mix]", "-t", f"{R.TOTAL:.3f}", tmp], check=True)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
js = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
gain = -14.0 - float(js["input_i"])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out], check=True)
print("wrote", out)
