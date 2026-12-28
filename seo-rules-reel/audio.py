"""Voice clean-up + original soothing score + minimal musical accents.

Score: airy pad and soft kalimba pattern in A major (100 BPM), sub on the
downbeat, no drums. Each rule number gets one rising kalimba chord (a 5-step
pentatonic climb across the video) - the only "SFX". Voice ~18 dB on top.
"""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000; HERE = R.HERE; T = R.TOTAL + 0.2; N = int(T * SR)
BEAT = 0.6; BAR = 4 * BEAT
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
PROG = [(45, [57, 61, 64, 68]), (42, [54, 57, 61, 64]), (38, [57, 62, 66, 69]), (40, [56, 59, 64, 68])]  # Amaj7 F#m7 Dmaj7 E
PATTERN = [0, 2, 1, 3, 2, 1, 3, 2]
for b in range(int(T / BAR) + 1):
    t0 = b * BAR; root, notes = PROG[b % 4]
    add(L, pad(notes, BAR + 0.9), t0, 0.16)
    add(L, sub(mtof(root), BAR * 0.95), t0, 0.22)
    for k in range(8):
        if k in (1, 5) and t0 < R.R_START[0]: continue   # sparser under the hook
        add(L, kalimba(mtof(notes[PATTERN[k]] + 12), 1.0, 0.6), t0 + k * BEAT / 2, 0.05 if k % 2 else 0.07, -0.35 + 0.7 * (k % 2))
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
climb = [69, 71, 73, 76, 78]                                       # A B C# E F# - rises with each rule
for i, s in enumerate(R.R_START):
    for j, m in enumerate((climb[i], climb[i] + 7, climb[i] + 12)):
        add(SFX, kalimba(mtof(m), 1.6, 1.0), s + j * 0.045, 0.32, -0.2 + 0.2 * j)
add(SFX, kalimba(mtof(57), 2.2, 0.4) + kalimba(mtof(64), 2.2, 0.4), R.wt("Stop") - 0.02, 0.4)   # title lands
q = "best running shoes for flat feet"; t0 = R.R_START[0] + 0.9
for i in range(0, len(q), 2): add(SFX, key_tap(), t0 + 1.2 * i / len(q), 0.28, 0.15)
tap = R.wt("Follow") + 0.55
add(SFX, pop(), tap, 0.5, 0.2)
for j, m in enumerate((81, 85, 88)): add(SFX, kalimba(mtof(m), 1.6, 1.0), tap + 0.08 + j * 0.07, 0.25, 0.2)

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, x.astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", SFX)
if os.environ.get("MUSIC_ONLY"): sys.exit(0)

MV = float(os.environ.get("MV", "0.13")); SV = float(os.environ.get("SV", "0.22"))
vid = os.path.join(HERE, "out", "video_noaudio.mp4"); vo = os.path.join(HERE, "out", "vo.wav")
out = os.path.join(HERE, "out", "techwebbed_5_seo_rules.mp4"); tmp = os.path.join(HERE, "out", "mix.wav")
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
