"""Build timeline.json from the VO's pauses: each speech segment = one known phrase."""
import json, re, subprocess, sys
import numpy as np
from scipy.io import wavfile
sys.argv = sys.argv[:1]
import importlib.util
spec = importlib.util.spec_from_file_location("r", "render.py"); src = open("render.py").read()
CHUNKS = eval(src[src.index("CHUNKS = ["):src.index("]\nCHIPS")].split("=", 1)[1] + "]")
SEGS = [8, 2, 5, 5, 5, 5, 1, 1, 4, 7, 2, 9, 4, 5, 8, 7, 2, 2, 2, 2, 4, 6, 7]
OFFSET = 0.25
sr, x = wavfile.read("out/vo.wav"); x = x.astype(float)
hop = int(sr * 0.01); e = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
db = 20 * np.log10(e / e.max() + 1e-9); sp = db > -38
# segments: speech runs, merging gaps < 0.18 s
runs, i, n = [], 0, len(sp)
while i < n:
    if sp[i]:
        j = i
        while j < n and sp[j]: j += 1
        runs.append([i, j]); i = j
    else: i += 1
merged = [runs[0]]
for a, b in runs[1:]:
    if a - merged[-1][1] < 18: merged[-1][1] = b
    else: merged.append([a, b])
merged = [m for m in merged if m[1] - m[0] > 12]
print("segments", len(merged))
assert len(merged) == len(SEGS), [(m[0] / 100, m[1] / 100) for m in merged]
toks = [(ci, tk) for ci, (t, _, _) in enumerate(CHUNKS) for tk in t.split()]
assert len(toks) == sum(SEGS)
words, k = [], 0
for (a, b), cnt in zip(merged, SEGS):
    s0, s1 = a / 100, b / 100
    grp = toks[k:k + cnt]; k += cnt
    wts = [len(re.sub(r"[^A-Za-z0-9]", "", tk)) + 2.5 for _, tk in grp]
    tot = sum(wts); t = s0
    for (ci, tk), wt in zip(grp, wts):
        d = (s1 - s0) * wt / tot
        words.append({"chunk": ci, "w": tk, "s": round(t + OFFSET, 3), "e": round(t + d + OFFSET, 3)}); t += d
json.dump({"words": words, "vo_end": round(merged[-1][1] / 100 + OFFSET, 3), "vo_offset": OFFSET}, open("timeline.json", "w"), indent=1)
print("vo_end", merged[-1][1] / 100 + OFFSET)
