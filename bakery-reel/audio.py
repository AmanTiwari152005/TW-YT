"""Music bed + soft SFX for the Bakery Reel, then mix with VO and master to -14 LUFS."""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000
HERE = R.HERE
T = R.TOTAL + 0.3
N = int(T * SR)
BPM = 100; BEAT = 60 / BPM
rng = np.random.default_rng(5)

def note(m): return 440 * 2 ** ((m - 69) / 12)
def env(n, a=0.005, d=0.4):
    t = np.arange(n) / SR; return np.minimum(1, t / a) * np.exp(-t / d)
def add(buf, sig, t0, g=1.0):
    i = int(t0 * SR)
    if i >= len(buf): return
    sig = sig[: len(buf) - i]; buf[i:i + len(sig)] += sig * g
def lp(x, fc, o=2):
    b, a = butter(o, fc / (SR / 2)); return lfilter(b, a, x)
def hp(x, fc, o=2):
    b, a = butter(o, fc / (SR / 2), "high"); return lfilter(b, a, x)

def pluck(f, dur=0.9, bright=1.0):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t) * (bright ** (k - 1)) / k ** 1.3 for k in range(1, 6))
    return s * env(n, 0.003, dur / 3.2)

def piano(f, dur=1.6):
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * k * t * (1 + 0.0004 * k)) * 0.6 ** (k - 1) for k in range(1, 7))
    return s * env(n, 0.004, dur / 2.6)

def pad(fs, dur):
    n = int(dur * SR); t = np.arange(n) / SR; s = np.zeros(n)
    for f in fs:
        for dt in (-0.12, 0.12):
            s += np.sin(2 * np.pi * (f + dt) * t + rng.uniform(0, 6))
    a = np.minimum(1, t / 0.6) * np.minimum(1, (dur - t) / 0.6)
    return lp(s * a, 1800) / len(fs)

def kick():
    n = int(0.35 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (48 + 90 * np.exp(-t * 28)) * t) * np.exp(-t * 9)

def snap():
    n = int(0.18 * SR); x = rng.normal(0, 1, n) * np.exp(-np.arange(n) / SR * 30)
    return hp(lp(x, 6000), 1200) * 0.6

def shaker():
    n = int(0.08 * SR); x = rng.normal(0, 1, n) * np.exp(-np.arange(n) / SR * 60)
    return hp(x, 6000) * 0.35

def bass(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR
    return lp(np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t), 400) * env(n, 0.01, dur * 0.7)

# F - C - Dm - Bb  (warm, hopeful)
CH = [(53, [65, 69, 72]), (48, [64, 67, 72]), (50, [65, 69, 74]), (46, [65, 70, 74])]
S = R.SC_START

def section_level(t):
    """0 = sparse, 1 = light groove, 2 = full, 3 = night (soft)."""
    if t < S[3]: return 0
    if t < S[5]: return 1
    if t < S[8]: return 2
    if t < S[9]: return 3
    if t < S[11]: return 2
    return 1

mus = np.zeros(N)
bar = 4 * BEAT; nb = int(T / bar) + 1
for b in range(nb):
    t0 = b * bar; root, chord = CH[b % 4]
    lvl = section_level(t0)
    add(mus, pad([note(m) for m in chord], bar + 0.4), t0, 0.16 if lvl != 3 else 0.2)
    for k in range(8):  # eighth-note arpeggio
        tk = t0 + k * BEAT / 2
        m = chord[[0, 1, 2, 1, 0, 2, 1, 2][k]] + (12 if lvl >= 2 and k % 4 == 3 else 0)
        g = 0.10 if lvl == 0 else 0.14
        if lvl == 3 and k % 2: continue
        add(mus, pluck(note(m + 12), 0.7, 0.7 if lvl else 0.5), tk, g)
    if lvl >= 1 and lvl != 3:
        add(mus, bass(note(root - 12), bar * 0.95), t0, 0.32)
        for k in range(4):
            tk = t0 + k * BEAT
            if lvl == 2 or k in (0, 2): add(mus, kick(), tk, 0.55)
            if k in (1, 3): add(mus, snap(), tk, 0.35 if lvl == 2 else 0.2)
        if lvl == 2:
            for k in range(8): add(mus, shaker(), t0 + k * BEAT / 2 + 0.01, 0.4 if k % 2 else 0.25)
    if lvl == 3:
        add(mus, piano(note(chord[0] + 12), 2.4), t0, 0.16)

# hook: music low, swell into scene 3
tt = np.arange(N) / SR
mus *= np.where(tt < S[3], 0.55, 1.0)
fade = np.clip((T - 0.3 - tt) / 2.0, 0, 1); mus *= fade

# soft SFX
sfx = np.zeros(N)
def pop(f=900):
    n = int(0.09 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (f + 700 * np.exp(-t * 60)) * t) * np.exp(-t * 45) * 0.5
def knock():
    n = int(0.12 * SR); t = np.arange(n) / SR
    return lp(np.sin(2 * np.pi * 140 * t) * np.exp(-t * 40) + rng.normal(0, 1, n) * np.exp(-t * 80) * 0.3, 1500)
def chime():
    out = np.zeros(int(1.2 * SR))
    for i, m in enumerate((84, 88, 91)):
        p = piano(note(m), 1.0); out[int(i * 0.07 * SR):int(i * 0.07 * SR) + len(p)] += p * 0.3
    return out
def bubble():
    n = int(0.12 * SR); t = np.arange(n) / SR
    return np.sin(2 * np.pi * (600 + 900 * t / 0.12) * t) * np.exp(-t * 30) * 0.35

add(sfx, pop(700), S[2] + 0.35, 0.5)                       # red mark
add(sfx, chime(), S[4] + 1.6, 0.6)                          # door opens
add(sfx, pop(1000), S[6] + 0.3, 0.5)                        # signpost
for j in range(4): add(sfx, pop(1100 + j * 80), S[7] + 0.9 + j * 0.45, 0.35)  # invitations land
for k in range(3): add(sfx, knock(), S[8] + 0.7 + k * 0.33, 0.7)
for k in range(2): add(sfx, knock(), S[8] + 1.5 + k * 0.33, 0.6)
add(sfx, bubble(), S[8] + 2.4, 0.6); add(sfx, bubble(), S[8] + 3.6, 0.6); add(sfx, bubble(), S[8] + 4.8, 0.5)
for i in range(4):
    ws = [w for w in R.WORDS if w["chunk"] == 13]
    k = [1, 3, 5, 9][i]; add(sfx, pop(900 + i * 120), ws[min(k, len(ws) - 1)]["s"] - 0.05, 0.4)
add(sfx, chime(), S[11] + 0.2, 0.8)

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, np.stack([x, x], 1).astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", sfx * 0.6)

vo = os.path.join(HERE, "out", "vo.wav")
vid = os.path.join(HERE, "out", "video_noaudio.mp4")
out = os.path.join(HERE, "out", "techwebbed_bakery_no_door.mp4")
vo_off = R.TL.get("vo_offset", 0.0)
fc = (f"[1:a]adelay={int(vo_off*1000)}|{int(vo_off*1000)},aformat=channel_layouts=stereo,highpass=f=80,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=150,volume=1.0[vo];"
      "[vo]asplit=2[vo1][vo2];"
      "[2:a]volume=0.55[m];[m][vo2]sidechaincompress=threshold=0.03:ratio=8:attack=30:release=350:makeup=1[md];"
      "[3:a]volume=0.5[sx];"
      "[vo1][md][sx]amix=inputs=3:normalize=0:duration=longest,alimiter=limit=0.95[mix]")
tmp = os.path.join(HERE, "out", "mix.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", vo, "-i", os.path.join(HERE, "out", "music.wav"), "-i", os.path.join(HERE, "out", "sfx.wav"),
                "-filter_complex", fc, "-map", "[mix]", "-t", f"{R.TOTAL:.3f}", tmp], check=True)
# two-pass loudnorm
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
js = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:measured_LRA={js['input_lra']}:"
      f"measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true,alimiter=limit=0.89")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", tmp, "-af", ln, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out], check=True)
print("wrote", out)
