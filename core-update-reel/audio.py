"""Voice clean-up + original soothing score + minimal musical accents.

Score: calm "news desk" bed - felt electric piano chords in D (84 BPM), soft
sub, a light marimba pulse, no drums. Accents: one soft stamp thud on
COMPLETED, a rising marimba dyad per step, key taps on the search box, and a
pop + chime on Follow. Voice ~18 dB on top.
"""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000; HERE = R.HERE; T = R.TOTAL + 0.2; N = int(T * SR)
BEAT = 60 / 84; BAR = 4 * BEAT
rng = np.random.default_rng(11)

def mtof(m): return 440 * 2 ** ((m - 69) / 12)
def lp(x, fc, o=2): b, a = butter(o, min(fc, SR / 2 - 100) / (SR / 2)); return lfilter(b, a, x)
def hp(x, fc, o=2): b, a = butter(o, fc / (SR / 2), "high"); return lfilter(b, a, x)
def add(buf, sig, t0, g=1.0, pan=0.0):
    i = int(t0 * SR)
    if i < 0: sig = sig[-i:]; i = 0
    if i >= len(buf): return
    sig = sig[: len(buf) - i]; l, r = np.cos((pan + 1) * np.pi / 4) * 1.41, np.sin((pan + 1) * np.pi / 4) * 1.41
    buf[i:i + len(sig), 0] += sig * g * l; buf[i:i + len(sig), 1] += sig * g * r

def kalimba(f, dur=1.4, bright=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 3.2) + 0.35 * bright * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 14)
    s += 0.12 * np.sin(2 * np.pi * f * 2.01 * t) * np.exp(-t * 6)
    return s * np.minimum(1, t / 0.002)
def ep(f, dur=2.6):
    n = int(dur * SR); t = np.arange(n) / SR
    mod = np.sin(2 * np.pi * f * t) * 1.6 * np.exp(-t * 2.5)
    s = np.sin(2 * np.pi * f * t + mod) * np.exp(-t * 1.1) + 0.2 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 3)
    return lp(s * np.minimum(1, t / 0.004), 3200)
def marimba(f, dur=0.9):
    n = int(dur * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) * np.exp(-t * 5) + 0.25 * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t * 22)
    return s * np.minimum(1, t / 0.002)
def thud():
    n = int(0.35 * SR); t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (70 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 14)
    paper = lp(rng.normal(0, 1, n), 2500) * np.exp(-t * 60) * 0.35
    return body + paper
def pad(notes, dur):
    n = int(dur * SR); t = np.arange(n) / SR; s = np.zeros(n)
    for m in notes:
        for det in (-0.12, 0.12):
            f = mtof(m) + det; s += np.sin(2 * np.pi * f * t + 0.6 * np.sin(2 * np.pi * f * 2 * t)) * 0.5
    s = lp(s / len(notes), 1800)
    return s * np.minimum(1, t / 0.8) * np.minimum(1, (dur - t) / 0.8)
def sub(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * f * t) * np.minimum(1, t / 0.03) * np.exp(-t * 1.4)
def air(dur):
    n = int(dur * SR); t = np.arange(n) / SR
    return hp(lp(rng.normal(0, 1, n), 9000), 4000) * 0.04 * (0.6 + 0.4 * np.sin(2 * np.pi * 0.12 * t))
def pop():
    n = int(0.09 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (420 + 800 * np.exp(-t * 55)) * t) * np.exp(-t * 40) * 0.6
def key_tap():
    n = int(0.035 * SR); t = np.arange(n) / SR
    b, a = butter(2, [1800 / (SR / 2), 6000 / (SR / 2)], "band"); return lfilter(b, a, rng.normal(0, 1, n)) * np.exp(-t * 160) * 0.5

# ---------------------------------------------------------------- score
L = np.zeros((N, 2))
PROG = [(38, [62, 66, 69, 73]), (35, [59, 62, 66, 69]), (43, [59, 62, 67, 71]), (45, [61, 64, 69, 73])]  # Dmaj7 Bm7 Gmaj7 A6
PULSE = [0, 2, 1, 2, 3, 2, 1, 2]
for b in range(int(T / BAR) + 1):
    t0 = b * BAR; root, notes = PROG[b % 4]
    add(L, pad(notes, BAR + 0.9), t0, 0.10)
    add(L, sub(mtof(root), BAR * 0.95), t0, 0.20)
    for j, m in enumerate(notes): add(L, ep(mtof(m), BAR + 0.5), t0 + j * 0.012, 0.07, -0.3 + 0.2 * j)
    for j, m in enumerate(notes[1:3]): add(L, ep(mtof(m), BEAT * 2), t0 + 2.5 * BEAT, 0.04, 0.2)
    if t0 > 4.5:
        for k in range(8):
            add(L, marimba(mtof(notes[PULSE[k]] + 12), 0.6), t0 + k * BEAT / 2, 0.035 if k % 2 else 0.05, -0.4 + 0.8 * (k % 2))
add(L, air(T), 0, 0.5)
t = np.arange(N) / SR
L *= (np.minimum(1, t / 0.5) * np.minimum(1, (T - t) / 0.8))[:, None]
n = int(1.8 * SR); tir = np.arange(n) / SR
ir = rng.normal(0, 1, (n, 2)) * np.exp(-tir * 3.0)[:, None]; ir[: int(0.02 * SR)] = 0; ir[0] = 1
ir = ir / np.abs(ir).sum(0).max() * 6
wet = np.stack([fftconvolve(L[:, ch], ir[:, ch])[:N] for ch in range(2)], 1)
mus = np.tanh((L * 0.8 + wet * 0.3) * 1.2) / np.tanh(1.2)

# ---------------------------------------------------------------- accents (musical, few)
SFX = np.zeros((N, 2))
add(SFX, thud(), 1.55, 0.55)
add(SFX, marimba(mtof(74), 1.4) + marimba(mtof(81), 1.4) * 0.6, 1.58, 0.25, 0.1)
climb = [74, 76, 78, 81, 83]
for i, s_ in enumerate(R.S_START):
    add(SFX, marimba(mtof(climb[i]), 1.2), s_, 0.3, -0.15); add(SFX, marimba(mtof(climb[i] + 7), 1.2), s_ + 0.06, 0.22, 0.15)
q = "how to speed up my website"; t0 = R.S_START[1] + 0.5
for i in range(0, len(q), 2): add(SFX, key_tap(), t0 + 1.1 * i / len(q), 0.26, 0.15)
for m in (62, 69, 74): add(SFX, ep(mtof(m), 2.5), R.START, 0.12)
tap = R.FOLLOW + 0.6
add(SFX, pop(), tap, 0.5, 0.2)
for j, m in enumerate((86, 90, 93)): add(SFX, marimba(mtof(m), 1.2), tap + 0.08 + j * 0.07, 0.22, 0.2)

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, x.astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", SFX)
if os.environ.get("MUSIC_ONLY"): sys.exit(0)

MV = float(os.environ.get("MV", "0.13")); SV = float(os.environ.get("SV", "0.22"))
vid = os.path.join(HERE, "out", "video_noaudio.mp4"); vo = os.path.join(HERE, "out", "vo.wav")
out = os.path.join(HERE, "out", "techwebbed_december_core_update.mp4"); tmp = os.path.join(HERE, "out", "mix.wav")
VOICE = ("aformat=channel_layouts=stereo,highpass=f=85,afftdn=nf=-28:nr=10,equalizer=f=250:t=q:w=1:g=-2,"
         "equalizer=f=3200:t=q:w=1.2:g=2.5,acompressor=threshold=-22dB:ratio=3:attack=6:release=120:makeup=2")
fc = (f"[1:a]{VOICE}[vo];[vo]asplit=2[v1][v2];"
      f"[2:a]volume={MV},equalizer=f=2500:t=q:w=1.4:g=-5,lowpass=f=10000[m];"
      f"[m][v2]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=450[md];[3:a]volume={SV}[sx];"
      "[v1][md][sx]amix=inputs=3:normalize=0:duration=longest,alimiter=limit=0.95[mix]")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", vo, "-i", os.path.join(HERE, "out", "music.wav"),
                "-i", os.path.join(HERE, "out", "sfx.wav"), "-filter_complex", fc, "-map", "[mix]", "-t", f"{R.TOTAL:.3f}", tmp], check=True)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
js = json.loads(r[r.rindex("{"):r.rindex("}") + 1]); gain = -14.0 - float(js["input_i"])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.80:level=false",
                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out], check=True)
print("wrote", out)
