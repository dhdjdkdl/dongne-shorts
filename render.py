"""동네경제학 쇼츠 렌더러.

사용법:
    python render.py jobs/06_카페컵.json            # Gemini TTS로 음성 생성 후 영상 만들기
    python render.py jobs/06_카페컵.json --dummy    # 음성 없이(무음) 화면만 확인

job JSON이 하는 일: 문장마다 음성 1개 → 그 길이만큼 장면 1개 → 이어 붙여 mp4.
음성은 영상당 TTS 1번(batch)으로 만들어 work/<id>/line_XX.wav 로 잘라 캐시하므로, 자막이나 장면만 고쳐서 다시 돌리면 TTS를 다시 부르지 않는다.
"""
import socket as _socket
_orig_gai = _socket.getaddrinfo
def _gai4(host, port, family=0, *a, **k):  # GitHub 서버에서 IPv6가 막혀 있어서 IPv4만 쓴다
    return _orig_gai(host, port, _socket.AF_INET, *a, **k)
_socket.getaddrinfo = _gai4
import base64, hashlib, json, os, re, subprocess, sys, time, urllib.request, urllib.error, wave, shutil
from scenes import render_scene

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
FFMPEG = CFG.get("ffmpeg", "ffmpeg")

def fs(p): return p.replace('\\', '/')

def log(*a): print('[dongne]', *a, flush=True)

def api_key():
    for name in CFG['api_key_env_names']:
        if os.environ.get(name): return os.environ[name]
    for p in CFG['env_files']:
        p = p if os.path.isabs(p) else os.path.join(HERE, p)
        if os.path.exists(p):
            for line in open(p, encoding='utf-8'):
                m = re.match(r'\s*([A-Z_]+)\s*=\s*"?([^"\n]+)"?', line)
                if m and m.group(1) in CFG['api_key_env_names']: return m.group(2).strip()
    sys.exit('Gemini API 키를 찾지 못했어요. config.json의 env_files 경로나 환경변수를 확인하세요.')

def write_wav(path, pcm, rate=24000):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)

def wav_len(path):
    with wave.open(path) as w: return w.getnframes() / w.getframerate()

class QuotaDay(Exception): pass

def tts(text, out, key, voice, model=None, style=None, form='notes'):
    """음성 1개 생성. 성공 True / 목소리·요청 문제 False / 하루 한도 소진 QuotaDay.
    form='notes': 지시문과 읽을 글을 머리말로 나눔, form='classic': 06~40 때 쓰던 '지시문 + 빈 줄 + 글' 그대로, form='plain': 글만."""
    model = model or CFG['tts_models'][0]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    sc = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
    if CFG.get('language_code'): sc["languageCode"] = CFG['language_code']
    if form == 'classic':
        prompt = f"{style or CFG['tts_style']}\n\n{text}"
    elif form == 'plain':  # 지시문 없이 읽을 글만 (읽어 버릴 영어가 아예 없음. 2026-12-19 42번 Koda는 notes/classic 모두 지시문을 읽음)
        prompt = text
    else:  # 2026-12-19: 41번이 지시문 "Read the following Korean…"까지 읽어서 머리말로 나눔
        prompt = (f"### DIRECTOR'S NOTES (instructions only, never read aloud)\n{style or CFG['tts_style']}\n\n"
                  f"#### TRANSCRIPT (read aloud only the text below)\n{text}")
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": sc}}
    for attempt in range(4):
        req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
        try:
            data = json.load(urllib.request.urlopen(req, timeout=300))
            b64 = data['candidates'][0]['content']['parts'][0]['inlineData']['data']
            write_wav(out, base64.b64decode(b64)); return True
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors='ignore')
            if e.code == 429 and ('per day' in msg.lower() or 'PerDay' in msg):
                raise QuotaDay(model)
            if e.code == 429 or e.code >= 500:
                wait = 30 * (attempt + 1); log(f'TTS {model} {e.code}, {wait}초 후 재시도'); time.sleep(wait); continue
            log(f'TTS 오류 {e.code} ({model}/{voice}): {msg[:200]}'); return False
        except Exception as e:
            log('TTS 연결 오류:', e); time.sleep(10)
    return False

VOICE_CHECK = {}   # 이번 렌더에서 받아쓰기 점검을 했는지 (ran: True/False)

def read_extra(path, text):
    """영상 전체 음성에 대본에 없는 말이 있으면 그 이유 문자열, 아니면 None.
    1) 글자 수에 비해 너무 길면 지시문까지 읽은 것  2) 받아써서 대본과 비교 (tools/voice_check.py, 2026-12-25 52번 사고)
    한글·숫자만 세면 정상 영상(06~40)은 쉼 포함 4.96~5.77자/초, 지시문을 읽은 41·42는 4.34~4.42자/초였다."""
    n = len(re.findall(r'[가-힣0-9]', text)); sec = wav_len(path)
    if n < 150 or sec <= 0: return None
    cps = n / sec
    if cps < CFG.get('tts_min_cps', 4.7): return f'{cps:.1f}자/초 (기준 {CFG.get("tts_min_cps", 4.7)})'
    from tools.voice_check import extra_speech
    bad, ran = extra_speech(path, text)
    VOICE_CHECK['ran'] = ran
    return bad


def tts_any(text, out, key, voice, style=None, check=False):
    """목소리를 최대한 지킨다: 같은 목소리로 모든 모델을 먼저 시도하고, 그래도 안 되면 예비 목소리로.
    (Koda 같은 목소리는 일부 모델에만 있음. 하루 한도가 끝난 모델은 건너뜀)
    check=True(영상 전체 음성): 지시문까지 읽은 것 같은 음성은 버리고 다시. 이때는 예비 목소리로 절대 바꾸지 않는다
    (2026-12-19: 42번이 Koda 점검에 걸리자 Kore로 바뀌어 목소리가 다른 영상이 올라감). 대신 같은 목소리로
    프롬프트 모양(notes/plain)을 번갈아 모델마다 4번까지 시도하고, 끝내 안 되면 실패로 돌려준다."""
    voices = [voice]
    if not check and CFG.get('fallback_voice') and CFG['fallback_voice'] != voice:
        voices.append(CFG['fallback_voice'])
    forms = ['notes', 'plain', 'plain', 'notes'] if check else ['notes']
    spent = set()
    for v in voices:
        for model in CFG['tts_models']:
            if model in spent: continue
            try:
                for form in forms:
                    if not tts(text, out, key, v, model, style, form): break   # 이 모델엔 이 목소리가 없음 등
                    bad = read_extra(out, text) if check else None
                    if not bad:
                        log(f'TTS 성공: {model} / {v} / {form}')
                        open(out + '.voice', 'w').write(f'{model} {v}')
                        return True
                    log(f'TTS 음성 점검에 걸림 ({bad}, {model}/{v}/{form}) → 다시 만듦')
            except QuotaDay:
                log(f'{model} 오늘 무료 한도 소진 → 다음 모델'); spent.add(model)
    for f in (out, out + '.voice'):   # 점검에 걸린 음성이 캐시로 남지 않게
        if os.path.exists(f): os.remove(f)
    return False


def cached_voice(path):
    """저장된 음성을 만든 목소리 이름 (기록 없으면 None)."""
    try: return open(path + '.voice').read().split()[-1]
    except Exception: return None


def _fade(out, rate, head=False, tail=True, sec=0.015):
    f = int(rate * sec); n = len(out)
    for i in range(min(f, n)):
        if tail: out[n - 1 - i] = int(out[n - 1 - i] * i / f)
        if head: out[i] = int(out[i] * i / f)


def strip_blips(path, clip=28000, maxlen=0.45, pre=0.03):
    """TTS 끝(과 시작)에 붙는 '치직' 잡음 덩어리를 잘라낸다.
    Gemini TTS는 음성 끝에 0.17초쯤 꽉 찬(클리핑, 32767 근처) 잡음을 붙인다. 말소리는 이 크기에 닿지 않는다(06~17 전부 확인).
    맨 앞 첫 샘플에도 28006짜리 '틱'이 있다.
    그래서 끝 maxlen초 안에서 처음 클리핑되는 지점 → 그 직전 올라오는 부분(pre초)까지 거슬러 가서 거기서 자른다.
    (예전 방식은 잡음 앞에 0.05초 조용한 틈이 있어야만 잘랐는데, 17번처럼 말끝 숨소리와 잡음이 붙어 있으면 못 잘랐다.)"""
    import array
    with wave.open(path) as w:
        rate = w.getframerate(); a = array.array('h', w.readframes(w.getnframes()))
    n = len(a); m = min(int(rate * maxlen), n // 2); p = int(rate * pre)
    end, start = n, 0
    hits = [i for i in range(n - m, n) if abs(a[i]) >= clip]
    if hits:
        k = hits[0]
        lo = max(0, k - p)   # 잡음이 올라오기 시작하는 곳: 직전 pre초 안에서 말끝 수준(3000)을 넘는 첫 지점
        while lo < k and abs(a[lo]) < 3000: lo += 1
        end = max(0, min(k, lo) - int(rate * 0.005))
    hits = [i for i in range(0, m) if abs(a[i]) >= clip]
    if hits:
        start = min(end, hits[-1] + int(rate * 0.005))   # 맨 앞은 보통 샘플 1개짜리 '틱'이라 바로 뒤에서 자름
    if start or end < n:
        out = a[start:end]
        _fade(out, rate, head=start > 0, tail=True)  # 뚝 끊기는 소리 방지
        write_wav(path, out.tobytes(), rate)
    return start / rate, (n - end) / rate


# ---------- 소리 점검 (2026-12-09 추가: 17번 영상 끝 '치직' 이후) ----------

def fix_clip_noise(path, clip=30000, win=0.05, need=20):
    """[자동 수정] 문장 음성 안에 남은 클리핑 잡음 덩어리(win초 안에 clip 이상 샘플이 need개 이상)를 찾아 조용히 지운다.
    말소리는 이 크기에 닿지 않으므로 걸리면 잡음이다. 지운 곳 수를 돌려준다."""
    import array
    with wave.open(path) as w:
        rate = w.getframerate(); a = array.array('h', w.readframes(w.getnframes()))
    hot = [i for i, x in enumerate(a) if abs(x) >= clip]
    if len(hot) < need: return 0
    W = int(rate * win); spans = []; j = 0
    for i in range(len(hot)):
        while hot[i] - hot[j] > W: j += 1
        if i - j + 1 >= need:
            s, e = hot[j] - int(rate * 0.03), hot[i] + int(rate * 0.03)
            if spans and s <= spans[-1][1]: spans[-1][1] = max(spans[-1][1], e)
            else: spans.append([s, e])
    f = int(rate * 0.01)
    for s, e in spans:
        s, e = max(0, s), min(len(a), e)
        for i in range(s, e):   # 지운 구간 가장자리만 살짝 페이드 (파일 끝/처음 쪽은 그냥 0)
            d = min(i - s if s > 0 else f, e - 1 - i if e < len(a) else f)
            a[i] = int(a[i] * (1 - d / f)) if d < f else 0
    if spans: write_wav(path, a.tobytes(), rate)
    return len(spans)


def mute_spans(path, spans):
    """voice.wav 에서 (시작초, 끝초) 구간들을 조용히 만든다 (가장자리 10ms 페이드)."""
    import array
    with wave.open(path) as w:
        rate = w.getframerate(); a = array.array('h', w.readframes(w.getnframes()))
    f = int(rate * 0.01)
    for t0, t1 in spans:
        s, e = max(0, int(t0 * rate)), min(len(a), int(t1 * rate))
        for i in range(s, e):
            d = min(i - s, e - 1 - i)
            a[i] = int(a[i] * (1 - d / f)) if d < f else 0
    write_wav(path, a.tobytes(), rate)


def check_video_audio(mp4, total, tail):
    """[완성 후 점검] 완성 영상의 소리를 다시 풀어서 확인. 문제 목록(빈 목록 = 통과)을 돌려준다.
    1) 마지막 말 끝에 갑자기 튀는 큰 소리(치직) 2) 끝 무음 구간에 소리 3) 아무 데나 꽉 찬 클리핑 4) 소리·영상 길이 차이
    각 문제는 (설명, 지울 구간(초) 또는 None)."""
    import array
    r = subprocess.run([FFMPEG, '-v', 'error', '-i', mp4, '-map', '0:a:0', '-ac', '1', '-ar', '24000', '-f', 's16le', '-'],
                       capture_output=True)
    a = array.array('h', r.stdout); rate = 24000; F = 240
    if not a: return [('소리 트랙이 없어요', None)]
    n = len(a) // F
    rms = [(sum(x * x for x in a[i * F:(i + 1) * F]) / F) ** 0.5 for i in range(n)]
    pk = [max(abs(x) for x in a[i * F:(i + 1) * F]) for i in range(n)]
    probs = []
    sound = [i for i in range(n) if rms[i] > 100]
    if not sound: return [('소리가 전혀 없어요', None)]
    L = sound[-1]
    for i in range(max(5, L - 30), L + 1):   # 마지막 0.3초 안에서 '갑자기 큰 소리'
        before = sum(rms[i - 5:i]) / 5
        if rms[i] >= 3000 and rms[i] > 8 * max(before, 50):
            probs.append((f'마지막 말 끝({i / 100:.2f}초)에 갑자기 튀는 큰 소리', (i / 100 - 0.01, (L + 2) / 100))); break
    q = int(min(tail - 0.3, 0.7) * 100)          # 끝 무음 구간(마지막 q×10ms)은 조용해야 함
    if q > 0 and max(pk[n - q:]) > 1500:
        probs.append((f'끝 무음 구간에 소리 (최대 {max(pk[n - q:])})', ((n - q) / 100, n / 100 + 1)))
    hot = sum(1 for p in pk if p >= 32000)        # loudnorm(TP -1.5dB) 뒤엔 정상이라면 거의 0
    if hot >= 3: probs.append((f'꽉 찬(클리핑) 소리 {hot}곳', None))
    alen = len(a) / rate
    if abs(alen - total) > 0.15: probs.append((f'소리 길이 {alen:.2f}초 ≠ 영상 {total:.2f}초', None))
    return probs


def silences(path, noise='-38dB', d=0.12):
    r = subprocess.run([FFMPEG, '-v', 'info', '-i', path, '-af', f'silencedetect=noise={noise}:d={d}', '-f', 'null', '-'],
                       capture_output=True, text=True, errors='ignore')
    st = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', r.stderr)]
    en = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', r.stderr)]
    out = []
    for a, b in zip(st, en):  # 아주 짧은 잡음(0.12초 미만)으로 끊긴 쉼은 하나로 합친다
        if out and a - out[-1][1] < 0.12: out[-1] = (out[-1][0], b)
        else: out.append((a, b))
    return out

def split_points(path, texts, A=3.0, B=2.0):
    """긴 음성 1개를 문장 수만큼 자를 지점(초) 찾기.
    쉼 후보 중에서, (1) 문장마다 말 속도가 고르게 나오고 (2) 긴 쉼을 고르는 조합을 DP로 찾는다."""
    import math
    total = wav_len(path); n = len(texts); k = n - 1
    if k == 0: return []
    sil = [(s, e) for s, e in silences(path) if s > 0.05 and e < total - 0.05]
    w = [max(1, len(re.findall(r'[가-힣0-9A-Za-z]', t))) for t in texts]
    if len(sil) < k:
        log('쉼 구간이 부족해서 글자 비율로 자름'); acc = 0; out = []
        for x in w[:-1]: acc += x; out.append(total * acc / sum(w))
        return out
    mids = [(s + e) / 2 for s, e in sil]; durs = [e - s for s, e in sil]
    r0 = sum(w) / total; M = len(sil); NEG = -1e18
    def seg(i, t0, t1):  # i번째 문장이 t0~t1 일 때 점수
        L = t1 - t0
        if L <= 0.25: return NEG
        return -A * abs(math.log((w[i] / L) / r0))
    bonus = [B * min(d, 1.0) for d in durs]
    dp = [[NEG] * M for _ in range(k)]; bk = [[-1] * M for _ in range(k)]
    for j in range(M): dp[0][j] = seg(0, 0, mids[j]) + bonus[j]
    for i in range(1, k):
        for j in range(i, M):
            best, bj = NEG, -1
            for jj in range(i - 1, j):
                if dp[i - 1][jj] <= NEG / 2: continue
                v = dp[i - 1][jj] + seg(i, mids[jj], mids[j])
                if v > best: best, bj = v, jj
            if bj >= 0: dp[i][j] = best + bonus[j]; bk[i][j] = bj
    j = max(range(M), key=lambda x: dp[k - 1][x] + seg(k, mids[x], total) if dp[k - 1][x] > NEG / 2 else NEG)
    pts = []
    for i in range(k - 1, -1, -1):
        pts.append(mids[j]); j = bk[i][j]
    return pts[::-1]


def cut(src, dst, a, b):
    with wave.open(src) as r:
        fr = r.getframerate(); r.setpos(int(a * fr)); data = r.readframes(int((b - a) * fr))
    write_wav(dst, data, fr)

def dummy_tts(text, out):
    n = len(re.findall(r'[가-힣0-9A-Za-z]', text))
    write_wav(out, b'\x00\x00' * int(24000 * max(1.0, n / 7.5)))

def trim_silence(src, dst):
    subprocess.run([FFMPEG, '-y', '-v', 'error', '-i', src, '-af',
                    'silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse',
                    '-ar', '24000', '-ac', '1', dst], check=True)

def main():
    job_path = sys.argv[1]; dummy = '--dummy' in sys.argv
    job = json.load(open(job_path, encoding='utf-8'))
    jid = str(job['id'])
    work = os.path.join(HERE, 'work', jid); os.makedirs(work, exist_ok=True)
    out_dir = os.path.join(HERE, CFG['out_dir']); os.makedirs(out_dir, exist_ok=True)
    ctx = {'title': job['title'], 'channel': CFG['channel'], 'series': job.get('series'),
           'img_dir': os.path.join(HERE, CFG['img_dir'], jid) if os.path.isdir(os.path.join(HERE, CFG['img_dir'], jid)) else os.path.join(HERE, CFG['img_dir'])}
    segs = job['segments']
    voice = job.get('voice', CFG['voice'])
    key = None

    # 1) 음성: 기본은 영상 1개당 TTS 1번(batch) → 쉼 위치로 문장별로 자름. 무료 한도(하루 10회 수준) 절약.
    texts = [s['say'] for s in segs]
    mode = 'per_line' if dummy else CFG.get('tts_mode', 'batch')
    clips = [os.path.join(work, f'line_{i:02d}.wav') for i in range(len(segs))]
    sig = hashlib.md5(json.dumps([texts, voice, CFG['tts_style']], ensure_ascii=False).encode()).hexdigest()[:12]
    sig_file = os.path.join(work, 'line_sig.txt')
    line_sig = sig + '-v3'  # 분할 방식이 바뀌면 숫자를 올림 (음성은 다시 안 만듦)
    cached = os.path.exists(sig_file) and open(sig_file).read() == line_sig and all(os.path.exists(c) for c in clips)
    if cached and mode == 'batch' and cached_voice(os.path.join(work, 'full_raw.wav')) not in (None, voice): cached = False   # 예비 목소리로 잘라 둔 것은 버림
    if mode == 'batch' and not cached:
        full = os.path.join(work, 'full_raw.wav')
        full_sig = os.path.join(work, 'full_sig.txt')
        bad_cache = os.path.exists(full) and os.path.exists(full_sig) and open(full_sig).read() == sig and read_extra(full, '\n\n'.join(texts))
        if bad_cache: log(f'저장된 목소리가 점검에 걸림 ({bad_cache}) → 새로 만듦')
        cv = os.path.exists(full) and cached_voice(full)
        if cv and cv != voice:   # 예비 목소리(Kore 등)로 만든 음성은 쓰지 않는다
            log(f'저장된 목소리가 {cv} 라서 {voice} 로 새로 만듦'); bad_cache = bad_cache or f'목소리 {cv}'
        if bad_cache or not (os.path.exists(full) and os.path.exists(full_sig) and open(full_sig).read() == sig):
            key = api_key()
            style = CFG['tts_style'] + ' ' + CFG.get('batch_pause_hint', '')
            if not tts_any('\n\n'.join(texts), full, key, voice, style, check=True): sys.exit(f'TTS 실패 ({voice} 목소리로 점검 통과 음성을 못 만듦 / 한도 소진 / 오류)')
            open(full_sig, 'w').write(sig)
        pts = split_points(full, texts); edges = [0] + pts + [wav_len(full)]
        for i in range(len(segs)):
            tmp = clips[i].replace('.wav', '_raw.wav'); cut(full, tmp, edges[i], edges[i + 1]); strip_blips(tmp); trim_silence(tmp, clips[i])
        open(sig_file, 'w').write(line_sig); log(f'음성 1회 생성 → {len(segs)}문장으로 분할')
    elif not cached:
        for i, s in enumerate(segs):
            raw = clips[i].replace('.wav', '_raw.wav')
            if dummy: dummy_tts(s['say'], raw)
            else:
                key = key or api_key()
                if not tts_any(s['say'], raw, key, voice): sys.exit(f'{i}번 문장 TTS 실패')
                time.sleep(CFG.get('tts_delay_sec', 2))
            (strip_blips(raw), trim_silence(raw, clips[i])) if not dummy else shutil.copy(raw, clips[i])
        if not dummy: open(sig_file, 'w').write(line_sig)
    if not dummy:   # [점검 1] 문장 음성에 남은 클리핑 잡음 자동 제거
        nfix = sum(fix_clip_noise(c) for c in clips)
        if nfix: log(f'소리 점검: 문장 음성 속 잡음 {nfix}곳 지움')
    lens = [wav_len(c) for c in clips]

    # 2) 오디오 이어 붙이기 (문장 사이 쉼)
    pause, lead, tail = CFG['pause_sec'], CFG['lead_sec'], CFG['tail_sec']
    voice_wav = os.path.join(work, 'voice.wav')
    with wave.open(voice_wav, 'wb') as out_w:
        out_w.setnchannels(1); out_w.setsampwidth(2); out_w.setframerate(24000)
        out_w.writeframes(b'\x00\x00' * int(24000 * lead))
        for i, c in enumerate(clips):
            with wave.open(c) as w: out_w.writeframes(w.readframes(w.getnframes()))
            out_w.writeframes(b'\x00\x00' * int(24000 * (pause if i < len(clips) - 1 else tail)))

    durs = [l + pause for l in lens]; durs[0] += lead; durs[-1] += tail - pause
    total = sum(durs)
    log(f'총 길이 {total:.1f}초' + ('  (60초 미만! 틱톡 수익 조건 미달)' if total < 60 else ''))
    name = f"{CFG['channel']}_{jid}_{job.get('slug', 'video')}.mp4"
    out = os.path.join(out_dir, name)
    aud = ['-af', 'loudnorm=I=-14:TP=-1.5:LRA=11,apad', '-ar', '44100', '-ac', '2', '-t', f'{total:.3f}',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out]

    if CFG.get('motion', True):
        # 3) 움직이는 장면: 프레임을 바로 ffmpeg로 보냄
        import motion
        t0 = time.time()
        p = subprocess.Popen([FFMPEG, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{motion.W}x{motion.H}',
                              '-r', str(motion.FPS), '-i', '-', '-i', voice_wav] + aud, stdin=subprocess.PIPE)
        try:
            for fr in motion.frames(segs, durs, ctx, log=log): p.stdin.write(fr)
        finally:
            p.stdin.close()
        if p.wait() != 0: sys.exit('ffmpeg 오류')
        log(f'렌더링 {time.time() - t0:.0f}초')
    else:
        # 3) 정지 장면 (예전 방식)
        vlist = os.path.join(work, 'video.txt'); last = None
        with open(vlist, 'w', encoding='utf-8') as f:
            for i, s in enumerate(segs):
                sc = last if s.get('scene', 'same') == 'same' else s['scene']; last = sc
                p = os.path.join(work, f'frame_{i:02d}.png')
                render_scene(sc, s['sub'], ctx).save(p)
                f.write(f"file '{fs(p)}'\nduration {durs[i]:.3f}\n")
            f.write(f"file '{fs(p)}'\n")
        subprocess.run([FFMPEG, '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', vlist, '-i', voice_wav,
                        '-vf', 'fps=30'] + aud, check=True)
    # [점검 2] 완성 영상 소리 점검 → 고칠 수 있는 건 voice.wav 에서 지우고 소리만 다시 입힘 → 다시 점검
    check = {'fixed': [], 'problems': [], 'voice': VOICE_CHECK.get('ran')}
    if not dummy:
        probs = check_video_audio(out, total, tail)
        spans = [s for _, s in probs if s]
        if spans:
            check['fixed'] = [m for m, s in probs if s]
            log('소리 점검 문제 → 자동 수정:', '; '.join(check['fixed']))
            mute_spans(voice_wav, spans)
            tmp = out.replace('.mp4', '_fix.mp4')
            subprocess.run([FFMPEG, '-y', '-v', 'error', '-i', out, '-i', voice_wav, '-map', '0:v:0', '-map', '1:a:0',
                            '-c:v', 'copy'] + aud[:aud.index('-c:v')] + ['-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', tmp], check=True)
            os.replace(tmp, out)
            probs = check_video_audio(out, total, tail)
        check['problems'] = [m for m, _ in probs]
        log('소리 점검:', '통과' if not probs else '문제 남음 → ' + '; '.join(check['problems']))
    if job.get('caption'):
        open(out.replace('.mp4', '_caption.txt'), 'w', encoding='utf-8').write(job['caption'])
    try:   # 릴스 커버 이미지 (봇이 영상과 함께 보냄)
        import cover; cover.make_cover(job, out.replace('.mp4', '_cover.png'), CFG['channel'])
    except Exception as e:
        log('커버 만들기 실패:', e)
    log('완료:', out)
    print(json.dumps({'ok': True, 'file': out, 'seconds': round(total, 1), 'check': check}, ensure_ascii=False))

if __name__ == '__main__':
    main()
