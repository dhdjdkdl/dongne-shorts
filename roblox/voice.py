"""소개 릴스 영어 음성 (Gemini TTS 무료 한도, 호출 1번). 받아쓰기로 문장 시각도 저장한다."""
import json, os, subprocess, sys
import numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import render
from faster_whisper import WhisperModel

HERE = Path(__file__).resolve().parent
LINES = (HERE / os.environ.get('LINES', 'voice_lines.txt')).read_text(encoding='utf-8').strip().splitlines()
STYLE = ('Read the following script like an excited, funny gaming YouTuber: very energetic and fast, '
         'with a dramatic deadpan drop on the sad lines. Leave a short pause between paragraphs.')
key = os.environ['GEMINI_API_KEY'].strip()
out = HERE / (os.environ.get('OUT', 'voice') + '.wav')
render.CFG['language_code'] = 'en-US'
for model in render.CFG['tts_models']:
    if render.tts('\n\n'.join(LINES), str(out), key, os.environ.get('VOICE', 'Puck'), model, STYLE):
        print('model', model); break
else:
    sys.exit('TTS 실패')
pcm = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', str(out), '-f', 'f32le', '-ac', '1', '-ar', '16000', '-'],
                     capture_output=True, check=True).stdout
segs, _ = WhisperModel('small.en', compute_type='int8').transcribe(np.frombuffer(pcm, np.float32), word_timestamps=True)
words = [(round(w.start, 2), round(w.end, 2), w.word.strip()) for s in segs for w in s.words]
(HERE / (os.environ.get('OUT', 'voice') + '_words.json')).write_text(json.dumps(words))
print(' '.join(w[2] for w in words))
