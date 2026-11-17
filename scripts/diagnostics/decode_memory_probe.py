"""Memory of decode + fingerprint on 4 threads, as the scan does (RSS per 250 files). Writes nothing.

Run in the app image against a music folder mounted at /music:
    docker run --rm --entrypoint python3 -w /app -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro \
        nomarr-dev:local /s/diagnostics/decode_memory_probe.py 2000 label 0
argv: files label trim(0/1: call malloc_trim after each 50-file batch).
Before the AudioLoader packet fix (build_resources/essentia 337fa8a0) RSS climbed
305 -> 599 MB over 2000 files; after, it stays within 130-244 MB.
"""
import ctypes, glob, random, sys
from concurrent.futures import ThreadPoolExecutor
from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.audio.ml_chromaprint_comp import compute_chromaprint
libc = ctypes.CDLL("libc.so.6")
def rss_mb():
    return int(open("/proc/self/statm").read().split()[1]) * 4096 / 2**20
files = sorted(glob.glob("/music/*/*/*.m4a")); random.seed(3); random.shuffle(files)
n, label, trim = int(sys.argv[1]), sys.argv[2], sys.argv[3] == "1"
def one(f):
    try:
        a = load_audio_mono(f); compute_chromaprint(a.waveform, 16000)
    except Exception:
        pass
marks = []
with ThreadPoolExecutor(4) as pool:
    for start in range(0, n, 50):  # one scan folder's batch; trim after each
        list(pool.map(one, files[start:start + 50]))
        if trim:
            libc.malloc_trim(0)
        if (start + 50) % 250 == 0:
            marks.append(round(rss_mb()))
print(f"{label:22s} rss MB per 250 files: {marks}", flush=True)
