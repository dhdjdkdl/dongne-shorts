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

def tts(text, out, key, voice, model=None, style=None):
    """음성 1개 생성. 성공 True / 목소리·요청 문제 False / 하루 한도 소진 QuotaDay."""
    model = model or CFG['tts_models'][0]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    sc = {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
    if CFG.get('language_code'): sc["languageCode"] = CFG['language_code']
    body = {"contents": [{"parts": [{"text": f"{style or CFG['tts_style']}\n\n{text}"}]}],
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

def tts_any(text, out, key, voice, style=None):
    """목소리를 최대한 지킨다: 같은 목소리로 모든 모델을 먼저 시도하고, 그래도 안 되면 예비 목소리로.
    (Koda 같은 목소리는 일부 모델에만 있음. 하루 한도가 끝난 모델은 건너뜀)"""
    voices = [voice] + ([CFG['fallback_voice']] if CFG.get('fallback_voice') and CFG['fallback_voice'] != voice else [])
    spent = set()
    for v in voices:
        for model in CFG['tts_models']:
            if model in spent: continue
            try:
                if tts(text, out, key, v, model, style):
                    log(f'TTS 성공: {model} / {v}')
                    open(out + '.voice', 'w').write(f'{model} {v}')
                    return True
            except QuotaDay:
                log(f'{model} 오늘 무료 한도 소진 → 다음 모델'); spent.add(model)
    return False


def strip_blips(path, thr=400, gap=0.05, maxlen=0.45, clip=28000):
    """TTS 끝(과 시작)에 붙는 짧은 잡음 덩어리를 잘라낸다.
    조용한 구간(gap초 이상) 뒤에 maxlen초보다 짧고, 소리가 꽉 찬(clip 이상, 말소리엔 없는 크기) 덩어리만 잡음으로 보고 제거."""
    import array
    with wave.open(path) as w:
        rate = w.getframerate(); a = array.array('h', w.readframes(w.getnframes()))
    n = len(a); g = int(rate * gap); m = int(rate * maxlen)
    def loud(i): return abs(a[i]) > thr
    end = n
    for _ in range(3):  # 끝쪽 잡음 덩어리 최대 3개까지
        j = end - 1
        while j > 0 and not loud(j): j -= 1
        k = j; quiet = 0
        while k > 0 and end - k < m:
            quiet = quiet + 1 if not loud(k) else 0
            if quiet >= g: break
            k -= 1
        if quiet >= g and end - k < m and max(abs(x) for x in a[k:end]) >= clip: end = k + g // 2
        else: break
    start = 0
    for _ in range(2):  # 앞쪽도 같은 방식
        j = start
        while j < end - 1 and not loud(j): j += 1
        k = j; quiet = 0
        while k < end - 1 and k - start < m:
            quiet = quiet + 1 if not loud(k) else 0
            if quiet >= g: break
            k += 1
        if quiet >= g and k - start < m and max(abs(x) for x in a[start:k]) >= clip: start = k - g // 2
        else: break
    if start or end < n:
        out = a[start:end]
        f = int(rate * 0.015)  # 끝을 살짝 페이드아웃해서 뚝 끊기는 소리 방지
        for i in range(min(f, len(out))): out[len(out) - 1 - i] = int(out[len(out) - 1 - i] * i / f)
        write_wav(path, out.tobytes(), rate)
    return start / rate, (n - end) / rate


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
    ctx = {'title': job['title'], 'channel': CFG['channel'],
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
    line_sig = sig + '-v2'  # 분할 방식이 바뀌면 숫자를 올림 (음성은 다시 안 만듦)
    cached = os.path.exists(sig_file) and open(sig_file).read() == line_sig and all(os.path.exists(c) for c in clips)
    if mode == 'batch' and not cached:
        full = os.path.join(work, 'full_raw.wav')
        full_sig = os.path.join(work, 'full_sig.txt')
        if not (os.path.exists(full) and os.path.exists(full_sig) and open(full_sig).read() == sig):
            key = api_key()
            style = CFG['tts_style'] + ' ' + CFG.get('batch_pause_hint', '')
            if not tts_any('\n\n'.join(texts), full, key, voice, style): sys.exit('TTS 실패 (모든 모델 한도 소진 또는 오류)')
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
    if job.get('caption'):
        open(out.replace('.mp4', '_caption.txt'), 'w', encoding='utf-8').write(job['caption'])
    try:   # 릴스 커버 이미지 (봇이 영상과 함께 보냄)
        import cover; cover.make_cover(job, out.replace('.mp4', '_cover.png'), CFG['channel'])
    except Exception as e:
        log('커버 만들기 실패:', e)
    log('완료:', out)
    print(json.dumps({'ok': True, 'file': out, 'seconds': round(total, 1)}, ensure_ascii=False))

if __name__ == '__main__':
    main()
