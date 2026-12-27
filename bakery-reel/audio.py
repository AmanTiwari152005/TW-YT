"""Original soundtrack + story sound design for the Bakery Reel.

"Bakery Swing": a café-jazz piece composed for this Reel, played on physically
modelled instruments (felt piano, marimba, plucked upright bass, brushes,
finger snaps, music box), with room reverb, tape warmth and gentle wow.
The arrangement follows the story beats; then VO + music + SFX are mixed
and mastered to -14 LUFS.
"""
import json, os, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, fftconvolve

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R

SR = 48000
HERE = R.HERE
T = R.TOTAL + 0.5
N = int(T * SR)
BPM = 96; BEAT = 60 / BPM; BAR = 4 * BEAT
SWING = 0.62  # swung eighths
rng = np.random.default_rng(11)
S = R.SC_START

def mtof(m): return 440 * 2 ** ((m - 69) / 12)
def lp(x, fc, o=2): b, a = butter(o, min(fc, SR / 2 - 100) / (SR / 2)); return lfilter(b, a, x)
def hp(x, fc, o=2): b, a = butter(o, fc / (SR / 2), "high"); return lfilter(b, a, x)
def bp(x, lo, hi, o=2): b, a = butter(o, [lo / (SR / 2), hi / (SR / 2)], "band"); return lfilter(b, a, x)

def add(buf, sig, t0, g=1.0, pan=0.0):
    i = int(t0 * SR)
    if i < 0: sig = sig[-i:]; i = 0
    if i >= buf.shape[0]: return
    sig = sig[: buf.shape[0] - i]
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[i:i + len(sig), 0] += sig * g * l * 1.41; buf[i:i + len(sig), 1] += sig * g * r * 1.41

def swung(beat_pos):
    """beat position (in beats, eighths at .5) -> seconds with swing."""
    whole = np.floor(beat_pos); frac = beat_pos - whole
    f = np.where(frac < 0.5, frac / 0.5 * SWING, SWING + (frac - 0.5) / 0.5 * (1 - SWING))
    return float((whole + f) * BEAT)

# ---------------------------------------------------------------- instruments
def felt_piano(f, dur=2.2, vel=0.8):
    n = int(dur * SR); t = np.arange(n) / SR; s = np.zeros(n)
    B = 0.00018
    for k in range(1, 9):
        fk = f * k * np.sqrt(1 + B * k * k)
        dec = 0.9 / (1 + 0.35 * k) * (1 + 220 / f)
        s += np.sin(2 * np.pi * fk * t + rng.uniform(0, 6)) * (vel ** (k * 0.6)) / k ** 1.1 * np.exp(-t / dec)
    hammer = lp(rng.normal(0, 1, n), 1200) * np.exp(-t * 90) * 0.15
    s = lp(s + hammer, 2600 + 1800 * vel)  # felt = soft highs
    return s * np.minimum(1, t / 0.004)

def marimba(f, dur=1.2, vel=0.9):
    n = int(dur * SR); t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * t) * np.exp(-t * 3.2)
         + 0.35 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 12)
         + 0.12 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 30))
    mallet = bp(rng.normal(0, 1, n), 800, 3000) * np.exp(-t * 300) * 0.25
    return (s + mallet) * vel * np.minimum(1, t / 0.002)

def upright_bass(f, dur=0.7, vel=0.9):
    """Karplus-Strong pluck, dark and woody."""
    n = int(dur * SR); p = int(SR / f)
    buf = lp(rng.normal(0, 1, p), 900); out = np.zeros(n)
    for i in range(n):
        out[i] = buf[i % p]
        buf[i % p] = 0.5 * (buf[i % p] + buf[(i + 1) % p]) * 0.996
    t = np.arange(n) / SR
    thump = np.sin(2 * np.pi * f * t) * np.exp(-t * 6) * 0.6
    return lp(out * 0.8 + thump, 1100) * vel * np.minimum(1, (dur - t) / 0.03)

def music_box(f, dur=1.6, vel=0.7):
    n = int(dur * SR); t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * t) * np.exp(-t * 2.2) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7)
         + 0.15 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 14))
    return s * vel * np.minimum(1, t / 0.001)

def brush_sweep(dur):
    n = int(dur * SR); t = np.arange(n) / SR
    env = np.sin(np.pi * t / dur) ** 1.5
    return bp(rng.normal(0, 1, n), 2500, 9000) * env * 0.18

def brush_tap(vel=1.0):
    n = int(0.16 * SR); t = np.arange(n) / SR
    return bp(rng.normal(0, 1, n), 1800, 8000) * np.exp(-t * 28) * 0.5 * vel

def snap():
    n = int(0.09 * SR); t = np.arange(n) / SR
    body = bp(rng.normal(0, 1, n), 1600, 4200) * np.exp(-t * 70)
    click = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 200) * 0.4
    return (body + click) * 0.7

def soft_kick():
    n = int(0.3 * SR); t = np.arange(n) / SR
    return lp(np.sin(2 * np.pi * (55 + 40 * np.exp(-t * 30)) * t) * np.exp(-t * 11), 300)

# ---------------------------------------------------------------- harmony & motif (F major, I-vi-ii-V)
CHORDS = [  # (bass root, voicing)
    (41, [57, 60, 64, 69]),   # Fmaj7 : A C E A
    (38, [57, 60, 65, 69]),   # Dm7
    (43, [58, 62, 65, 69]),   # Gm7
    (36, [58, 62, 64, 67]),   # C7
]
WALK = [[41, 45, 48, 45], [38, 41, 45, 40], [43, 46, 50, 49], [36, 40, 43, 42]]
MOTIF = [  # (beat in 4-bar phrase, midi, beats)
    (0, 69, 1), (1, 72, .5), (1.5, 74, .5), (2, 72, 1.5), (3.5, 65, .5),
    (4, 77, .5), (4.5, 76, .5), (5, 74, 1), (6, 72, 1), (7, 69, 1),
    (8, 70, 1), (9, 74, .5), (9.5, 72, .5), (10, 70, 1), (11, 67, 1),
    (12, 72, 1.5), (13.5, 70, .5), (14, 69, 1), (15, 67, 1),
]
ENDING = [(12, 76, 1), (13, 74, .5), (13.5, 76, .5), (14, 77, 2)]

def section(t):
    if t < S[3]: return "hook"
    if t < S[4]: return "problem"
    if t < S[5]: return "door"
    if t < S[6]: return "empty"
    if t < S[8]: return "full"
    if t < S[9]: return "night"
    if t < S[11]: return "full"
    return "end"

L = np.zeros((N, 2))
nbars = int(T / BAR) + 1
for b in range(nbars):
    t0 = b * BAR; sec = section(t0 + 0.1)
    root, voicing = CHORDS[b % 4]; walk = WALK[b % 4]
    phrase_bar = b % 4
    # --- melody
    for (bt, m, d) in (MOTIF if sec != "end" else MOTIF[:12] + ENDING):
        if int(bt // 4) != phrase_bar: continue
        tt = t0 + swung(bt % 4)
        if sec == "hook":
            add(L, felt_piano(mtof(m), 2.0, 0.55), tt, 0.20, -0.1)
        elif sec in ("problem", "empty"):
            if sec == "empty" and bt % 2: continue
            add(L, felt_piano(mtof(m), 1.8, 0.6), tt, 0.18, -0.1)
        elif sec == "night":
            add(L, music_box(mtof(m + 12), 1.6, 0.6), tt, 0.16, 0.2)
        else:
            add(L, marimba(mtof(m), 1.1, 0.9), tt, 0.22, 0.15)
            if sec in ("full", "end"): add(L, felt_piano(mtof(m - 12), 1.4, 0.5), tt, 0.07, -0.2)
    # --- comping chords (piano, swung "Charleston" rhythm)
    if sec not in ("hook", "night"):
        for bt in ((0, 1.5) if sec != "empty" else (0,)):
            tt = t0 + swung(bt)
            for k, m in enumerate(voicing):
                add(L, felt_piano(mtof(m - 12 + 12 * (sec == "empty")), 1.6, 0.45), tt + k * 0.008, 0.06, -0.35)
    elif sec == "hook":
        for k, m in enumerate(voicing): add(L, felt_piano(mtof(m - 12), 2.4, 0.4), t0 + k * 0.012, 0.05, -0.3)
    else:  # night pad: soft held piano
        for k, m in enumerate(voicing[:3]): add(L, felt_piano(mtof(m - 12), 2.6, 0.35), t0 + k * 0.03, 0.05, -0.2)
    # --- bass
    if sec in ("problem", "door", "full", "end"):
        for k in range(4): add(L, upright_bass(mtof(walk[k]), 0.62, 0.9), t0 + k * BEAT, 0.42)
    elif sec in ("empty", "night"):
        add(L, upright_bass(mtof(root), 1.9, 0.8), t0, 0.40)
    # --- rhythm section
    if sec in ("problem", "door"):
        for k in (1, 3): add(L, snap(), t0 + k * BEAT, 0.22, 0.4)
    if sec in ("door", "full", "end"):
        for k in range(4):
            add(L, brush_sweep(BEAT * 0.95), t0 + k * BEAT, 0.5, -0.3)
            add(L, brush_tap(1.0 if k % 2 else 0.6), t0 + k * BEAT + (BEAT * SWING if k % 2 else 0), 0.25, 0.3)
    if sec in ("full", "end"):
        for k in (0, 2): add(L, soft_kick(), t0 + k * BEAT, 0.30)
        for k in (1, 3): add(L, snap(), t0 + k * BEAT, 0.20, 0.45)

# "Still empty." -> the band drops out for a beat right on the word
we = [w for w in R.WORDS if w["chunk"] == 8]
if we:
    a, b = int((we[-1]["s"] - 0.05) * SR), int((we[-1]["s"] + BEAT * 1.2) * SR)
    L[a:b] *= np.linspace(0.25, 1, b - a)[:, None]
# four reveals: rising music-box notes
ws = [w for w in R.WORDS if w["chunk"] == 13]
for i, k in enumerate([1, 3, 5, 9]):
    add(L, music_box(mtof([72, 76, 79, 84][i]), 1.4, 0.8), ws[min(k, len(ws) - 1)]["s"] - 0.03, 0.18, [-0.4, -0.1, 0.1, 0.4][i])
# final chord ring
add(L, felt_piano(mtof(53), 4, 0.6), S[11] + 0.15, 0.25)
for k, m in enumerate([57, 60, 64, 69, 72]): add(L, felt_piano(mtof(m), 4, 0.6), S[11] + 0.15 + k * 0.03, 0.12)

# ---------------------------------------------------------------- character: room, tape, wow
def room_ir(sec=1.4):
    n = int(sec * SR); t = np.arange(n) / SR
    ir = rng.normal(0, 1, (n, 2)) * np.exp(-t * 4.2)[:, None]
    ir[:, 0] = lp(ir[:, 0], 5000); ir[:, 1] = lp(ir[:, 1], 4600)
    ir[:int(0.012 * SR)] = 0; ir[0] = 1.0
    return ir / np.abs(ir).sum(0).max() * 6
ir = room_ir()
wet = np.stack([fftconvolve(L[:, c], ir[:, c])[:N] for c in range(2)], 1)
mus = L * 0.8 + wet * 0.35
t = np.arange(N) / SR
wow = t + 0.0009 * np.sin(2 * np.pi * 0.55 * t) + 0.00025 * np.sin(2 * np.pi * 6.3 * t)
mus = np.stack([np.interp(wow, t, mus[:, c]) for c in range(2)], 1)
mus = np.tanh(mus * 1.6) / np.tanh(1.6)
mus = np.stack([lp(hp(mus[:, c], 45), 12000) for c in range(2)], 1)
mus += rng.normal(0, 1, (N, 2)) * 0.0012  # faint tape hiss
mus *= np.where(t < S[3], 0.6, 1.0)[:, None]
mus *= np.clip((T - 0.3 - t) / 2.2, 0, 1)[:, None]

# ---------------------------------------------------------------- story sound design
SFX = np.zeros((N, 2))
def shop_bell():
    out = np.zeros(int(1.6 * SR))
    for strike in range(3):
        o = int(strike * 0.11 * SR)
        for fb in (2650, 3720, 5130):
            f = fb * rng.uniform(0.98, 1.02); n = len(out) - o; tt = np.arange(n) / SR
            out[o:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * rng.uniform(3, 6)) * (0.5 if strike else 0.8) / 3
    return out
def wood_knock():
    n = int(0.18 * SR); tt = np.arange(n) / SR
    s = (np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 38) + 0.5 * np.sin(2 * np.pi * 455 * tt) * np.exp(-tt * 60)
         + bp(rng.normal(0, 1, n), 300, 2500) * np.exp(-tt * 120) * 0.5)
    return s
def scribble(dur):
    n = int(dur * SR); tt = np.arange(n) / SR
    am = 0.55 + 0.45 * np.sin(2 * np.pi * 7 * tt + 2 * np.sin(2 * np.pi * 1.3 * tt))
    return bp(rng.normal(0, 1, n), 1500, 6000) * am * np.minimum(1, tt / 0.05) * np.minimum(1, (dur - tt) / 0.08) * 0.25
def paper_flick():
    n = int(0.12 * SR); tt = np.arange(n) / SR
    return bp(rng.normal(0, 1, n), 2000, 7000) * np.exp(-tt * 45) * 0.5
def bubble():
    n = int(0.11 * SR); tt = np.arange(n) / SR
    return np.sin(2 * np.pi * (520 + 1100 * tt / 0.11) * tt) * np.exp(-tt * 32) * 0.4

add(SFX, scribble(0.75), S[2] + 0.35, 0.6, 0.2)            # red crayon circle
add(SFX, scribble(1.1), S[4] + 0.2, 0.5, 0.2)              # door being drawn
add(SFX, shop_bell(), S[4] + 1.6, 0.55, 0.25)              # door opens
add(SFX, wood_knock() * 0.6, S[6] + 0.35, 0.6, -0.4)       # signpost thunks into the ground
for j in range(4): add(SFX, paper_flick(), S[7] + 0.9 + j * 0.45, 0.5, [-0.6, -0.3, 0.3, 0.6][j])
for k in range(3): add(SFX, wood_knock(), S[8] + 0.6 + k * 0.3, 0.8, 0.3)
for k in range(2): add(SFX, wood_knock(), S[8] + 1.5 + k * 0.3, 0.7, 0.3)
add(SFX, bubble(), S[8] + 2.45, 0.6); add(SFX, bubble(), S[8] + 3.2, 0.6); add(SFX, bubble(), S[8] + 4.35, 0.5)
for i, k in enumerate([1, 3, 5, 9]): add(SFX, scribble(0.5), ws[min(k, len(ws) - 1)]["s"] - 0.1, 0.35, [-0.4, 0.4, -0.4, 0.4][i])
add(SFX, shop_bell(), S[11] + 0.1, 0.45, 0.0)

def wr(name, x):
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.8
    wavfile.write(os.path.join(HERE, "out", name), SR, x.astype(np.float32))
wr("music.wav", mus); wr("sfx.wav", SFX * 0.6)

if os.environ.get("MUSIC_ONLY"): sys.exit(0)
# ---------------------------------------------------------------- mix + master
vo = os.path.join(HERE, "out", "vo.wav")
vid = os.path.join(HERE, "out", "video_noaudio.mp4")
out = os.path.join(HERE, "out", "techwebbed_bakery_no_door.mp4")
off = int(R.TL.get("vo_offset", 0.0) * 1000)
fc = (f"[1:a]adelay={off}|{off},aformat=channel_layouts=stereo,highpass=f=70,"
      "equalizer=f=3000:t=q:w=1.2:g=1.5,acompressor=threshold=-20dB:ratio=2.5:attack=10:release=150[vo];"
      "[vo]asplit=2[vo1][vo2];"
      "[2:a]volume=0.62[m];[m][vo2]sidechaincompress=threshold=0.035:ratio=6:attack=40:release=380[md];"
      "[3:a]volume=0.55[sx];"
      "[vo1][md][sx]amix=inputs=3:normalize=0:duration=longest,alimiter=limit=0.95[mix]")
tmp = os.path.join(HERE, "out", "mix.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", vo, "-i", os.path.join(HERE, "out", "music.wav"), "-i", os.path.join(HERE, "out", "sfx.wav"),
                "-filter_complex", fc, "-map", "[mix]", "-t", f"{R.TOTAL:.3f}", tmp], check=True)
r = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
js = json.loads(r[r.rindex("{"):r.rindex("}") + 1])
ln = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={js['input_i']}:measured_TP={js['input_tp']}:measured_LRA={js['input_lra']}:"
      f"measured_thresh={js['input_thresh']}:offset={js['target_offset']}:linear=true,alimiter=limit=0.84")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-i", tmp, "-af", ln, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out], check=True)
print("wrote", out)
