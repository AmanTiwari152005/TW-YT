"""Local word-level transcript (NVIDIA Parakeet via sherpa-onnx) -> timeline.json"""
import json, os, wave, numpy as np, sherpa_onnx
HERE = os.path.dirname(os.path.abspath(__file__)); M = os.path.join(HERE, "models", "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8")
rec = sherpa_onnx.OfflineRecognizer.from_transducer(encoder=f"{M}/encoder.int8.onnx", decoder=f"{M}/decoder.int8.onnx",
        joiner=f"{M}/joiner.int8.onnx", tokens=f"{M}/tokens.txt", model_type="nemo_transducer", num_threads=4)
w = wave.open(os.path.join(HERE, "out", "vo16.wav")); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
s = rec.create_stream(); s.accept_waveform(16000, x); rec.decode_stream(s); r = s.result
print(r.text)
words, cur = [], None
for tok, ts in zip(r.tokens, r.timestamps):
    if tok.startswith(" ") or tok.startswith("▁") or cur is None:
        if cur: words.append(cur)
        cur = {"w": tok.strip().lstrip("▁"), "s": float(ts)}
    else: cur["w"] += tok
if cur: words.append(cur)
for i, wd in enumerate(words): wd["e"] = words[i + 1]["s"] if i + 1 < len(words) else wd["s"] + 0.4
json.dump({"text": r.text, "words": words}, open(os.path.join(HERE, "out", "asr.json"), "w"), indent=1)
print(" | ".join(f'{w["w"]}@{w["s"]:.2f}' for w in words))
