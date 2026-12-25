"""영상 음성을 받아써서 대본에 없는 말이 붙었는지 확인한다.
(2026-12-25: 52번 맥모닝 음성 앞 8초에 엉뚱한 말이 붙었는데 글자/초 점검은 통과해서 그대로 올라감)

render.py 가 TTS 음성마다 extra_speech() 를 부른다.
직접 실행: python tools/voice_check.py [음성.wav=번호 ...]  (없으면 work/ 의 저장된 음성 전부)
"""
import difflib, glob, json, os, re, subprocess, sys, wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT = 10        # 대본보다 이 글자 수 이상 더 말한 구간이 있으면 문제
ANCHOR = 3        # 이 글자 수 이상 이어서 같으면 '대본과 맞는 곳'
_model = None


def _transcribe(path):
    global _model
    try:
        import faster_whisper
    except ImportError:   # 예전 설정으로 시작한 실행에는 아직 안 깔려 있을 수 있음
        if not os.environ.get('GITHUB_ACTIONS'): raise
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'faster-whisper'], check=True, stdout=sys.stderr, timeout=600)
    import numpy as np
    from faster_whisper import WhisperModel
    with wave.open(path) as w:
        r = w.getframerate(); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    a = np.interp(np.linspace(0, len(a) - 1, int(len(a) * 16000 / r)), np.arange(len(a)), a).astype(np.float32)
    if _model is None: _model = WhisperModel('small', device='cpu', compute_type='int8')
    segs, _ = _model.transcribe(a, language='ko', vad_filter=False, condition_on_previous_text=False)
    return ' '.join(s.text for s in segs)


def _norm(t):
    return re.sub(r'[^가-힣0-9A-Za-z]', '', t)


def worst_extra(script, heard):
    """(가장 많이 덧붙은 글자 수, 그 구간에서 들린 말). 맞는 곳 사이마다 '들린 길이 - 대본 길이'를 잰다."""
    a, b = _norm(script), _norm(heard)
    blocks = [m for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if m.size >= ANCHOR]
    worst, text = 0, ''; i = j = 0
    for m in blocks + [difflib.Match(len(a), len(b), 0)]:
        extra = (m.b - j) - (m.a - i)
        if extra > worst: worst, text = extra, b[j:m.b]
        i, j = m.a + m.size, m.b + m.size
    return worst, text


def extra_speech(path, script):
    """(문제 설명 또는 None, 점검을 했는지). 받아쓰기 도구가 없거나 실패하면 (None, False)."""
    try:
        heard = _transcribe(path)
    except Exception as e:
        print('받아쓰기 점검을 못 했어요:', repr(e)[:200], file=sys.stderr)
        return None, False
    n, text = worst_extra(script, heard)
    return (f'대본에 없는 말 {n}자: "{text[:40]}"' if n >= LIMIT else None), True


if __name__ == '__main__':
    items = [x.split('=') for x in sys.argv[1:]] or [(p, p.split(os.sep)[-2]) for p in sorted(glob.glob(os.path.join(ROOT, 'work', '*', 'full_raw.wav')))]
    for path, jid in items:
        found = glob.glob(os.path.join(ROOT, 'jobs', jid + '_*.json'))
        if not found: print(f'{jid} 대본 없음 [{path}]'); continue
        job = json.load(open(found[0], encoding='utf-8'))
        script = ' '.join(s['say'] for s in job['segments'])
        heard = _transcribe(path)
        n, text = worst_extra(script, heard)
        print(f'{jid} {"NG" if n >= LIMIT else "ok"} extra={n} 길이차={len(_norm(heard)) - len(_norm(script))} {text[:60]!r} [{path}]', flush=True)
