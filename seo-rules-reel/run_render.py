"""Full render driver (imports render.py as a module; workers render frames in batches)."""
import os, subprocess, sys
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R
if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(R.HERE, "out", "video_noaudio.mp4")
    n = int(R.TOTAL * R.FPS); done = 0
    with Pool(4) as pool:
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{R.W}x{R.H}", "-r", str(R.FPS), "-i", "-",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
                               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
        gen = R.frames(n)
        while done < n:
            batch = [next(gen) for _ in range(min(24, n - done))]
            for fr in pool.map(R.render_frame, batch, chunksize=6): ff.stdin.write(fr)
            done += len(batch)
            if done % 240 < 24: print(f"{done}/{n}", flush=True)
        ff.stdin.close(); ff.wait()
    print("done", out, n / R.FPS)
