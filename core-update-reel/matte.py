"""Cut the presenter out of the source video (Robust Video Matting, ONNX, CPU)."""
import os, subprocess, sys, numpy as np, onnxruntime as ort
from scipy.ndimage import grey_dilation, gaussian_filter
HERE = os.path.dirname(os.path.abspath(__file__)); W, H = 1080, 1920
src = os.path.join(HERE, "out", "src.mp4")
so = ort.SessionOptions(); so.intra_op_num_threads = 4
s = ort.InferenceSession(os.path.join(HERE, "models", "rvm.onnx"), so)
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc_a = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                          "-c:v", "ffv1", os.path.join(HERE, "out", "alpha.mkv")], stdin=subprocess.PIPE)
enc_o = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                          "-c:v", "ffv1", os.path.join(HERE, "out", "outline.mkv")], stdin=subprocess.PIPE)
enc_f = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                          "-c:v", "libx264", "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv444p", os.path.join(HERE, "out", "fgr.mp4")], stdin=subprocess.PIPE)
rec = [np.zeros([1, 1, 1, 1], np.float32)] * 4; ds = np.array([0.25], np.float32); n = 0
while True:
    b = dec.stdout.read(W * H * 3)
    if len(b) < W * H * 3: break
    x = np.frombuffer(b, np.uint8).reshape(H, W, 3).transpose(2, 0, 1)[None].astype(np.float32) / 255
    fgr, pha, *rec = s.run(None, {"src": x, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ds})
    a8 = (np.clip(pha[0, 0], 0, 1) * 255).astype(np.uint8)
    enc_a.stdin.write(a8.tobytes())
    small = a8[::2, ::2]; o = grey_dilation(small, size=(9, 9)); o = gaussian_filter(o.astype(np.float32), 0.8)
    o = np.repeat(np.repeat(o, 2, 0), 2, 1)
    enc_o.stdin.write(np.clip(o, 0, 255).astype(np.uint8).tobytes())
    enc_f.stdin.write((np.clip(fgr[0].transpose(1, 2, 0), 0, 1) * 255).astype(np.uint8).tobytes())
    n += 1
    if n % 100 == 0: print(n, flush=True)
for e in (enc_a, enc_o, enc_f): e.stdin.close(); e.wait()
print("frames", n)
