"""음성 파일 앞부분을 받아쓰기해서, TTS가 영어 지시문을 읽었는지 사람이 안 들어도 확인한다.
사용: python tools/asr_probe.py a.wav b.wav ..."""
import sys, wave
import numpy as np

def load(p):
    with wave.open(p) as w:
        r = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    n = int(len(a) * 16000 / r)
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)

from faster_whisper import WhisperModel
m = WhisperModel('small', device='cpu', compute_type='int8')
for p in sys.argv[1:]:
    segs, info = m.transcribe(load(p), language=None, vad_filter=False)
    print(f'===== {p}  (감지 언어 {info.language} {info.language_probability:.2f}, 길이 {info.duration:.1f}s)', flush=True)
    for s in segs:
        print(f'  {s.start:6.1f}-{s.end:6.1f} {s.text}', flush=True)
