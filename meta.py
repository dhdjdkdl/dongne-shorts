"""완성 영상을 인스타그램 릴스와 스레드(Threads)에 올린다. 무료 공식 API (Instagram API with Instagram Login, Threads API).

비밀(GitHub Secrets): IG_TOKEN (동네경제학 인스타 장기 토큰), THREADS_TOKEN (같은 계정의 스레드 장기 토큰).
있는 것만 올린다. 개인 계정·페이스북은 쓰지 않는다.

- 두 곳 모두 영상을 '공개 주소'로만 받아 가서, 이 저장소의 릴리스(media)에 잠깐 올려 두고 주소를 넘긴 뒤 지운다.
- 토큰은 60일짜리라 7일마다 자동으로 새로 받는다. 새 토큰은 공개 저장소라서 암호화해 meta_tokens.enc 에 둔다
  (열쇠 = TELEGRAM_BOT_TOKEN 비밀값). 파일이 없거나 못 열면 Secrets 의 처음 토큰을 쓴다.
"""
import json, os, subprocess, time, urllib.parse, urllib.request, urllib.error

IG = 'https://graph.instagram.com'
FB = 'https://graph.facebook.com/v23.0'
IG_USER_ID = os.environ.get('IG_USER_ID', '').strip() or '17841432963235875'   # town.econ (공개 id)
TH = 'https://graph.threads.net/v1.0'
REPO = os.environ.get('GITHUB_REPOSITORY', 'dhdjdkdl/dongne-shorts')
TOK_FILE = 'meta_tokens.enc'
REFRESH_EVERY = 7 * 86400

_tokens = None


# ---------- 토큰 ----------
def _key():
    k = os.environ.get('META_KEY', '').strip() or os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
    return (k + ':dongne-meta') if k else ''


def _crypt(data, decrypt):
    args = ['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '200000', '-salt', '-pass', 'env:_MK'] + (['-d'] if decrypt else [])
    p = subprocess.run(args, input=data, capture_output=True, env={**os.environ, '_MK': _key()})
    if p.returncode: raise RuntimeError(p.stderr.decode()[:200])
    return p.stdout


def tokens():
    global _tokens
    if _tokens is not None: return _tokens
    t = {'ig': os.environ.get('IG_TOKEN', '').strip(), 'th': os.environ.get('THREADS_TOKEN', '').strip(), 'at': 0}
    if os.path.exists(TOK_FILE) and _key():
        try:
            saved = json.loads(_crypt(open(TOK_FILE, 'rb').read(), True))
            for k in ('ig', 'th'):   # Secrets 에 새 토큰을 넣었으면(seed 가 바뀌면) 그걸 쓴다
                if t[k] and saved.get(k + '_seed') == t[k][-12:] and saved.get(k): t[k] = saved[k]
            t['at'] = saved.get('at', 0)
        except Exception as e:
            print('meta token file unreadable', repr(e)[:200])
    _tokens = t
    return t


def _save_tokens(t):
    if not _key(): return
    seeds = {k + '_seed': os.environ.get(n, '').strip()[-12:] for k, n in (('ig', 'IG_TOKEN'), ('th', 'THREADS_TOKEN'))}
    open(TOK_FILE, 'wb').write(_crypt(json.dumps({**t, **seeds}).encode(), False))


def refresh_tokens(say=print):
    """7일마다 토큰 수명을 60일로 되돌린다. 실패하면 텔레그램으로 알린다."""
    t = tokens()
    if not (t['ig'] or t['th']): return
    if not t.get('at'):   # 처음엔 막 받은 토큰이라 바로 연장하지 않음 (24시간 지나야 연장 가능)
        t['at'] = time.time(); _save_tokens(t); return
    if time.time() - t['at'] < REFRESH_EVERY: return
    ok = True
    for k, url, gt in (('ig', IG, 'ig_refresh_token'), ('th', 'https://graph.threads.net', 'th_refresh_token')):
        if not t[k]: continue
        if k == 'ig' and not t[k].startswith('IG'): continue   # 비즈니스 시스템 사용자 토큰은 만료되지 않음
        try:
            r = _get(f'{url}/refresh_access_token', grant_type=gt, access_token=t[k])
            t[k] = r['access_token']
        except Exception as e:
            ok = False
            say(f'⚠️ {"인스타" if k == "ig" else "스레드"} 토큰 연장 실패: {repr(e)[:200]}\n토큰이 만료되면 Claude에게 새 토큰을 받아 달라고 해 주세요.')
    if ok:
        t['at'] = time.time()
    _save_tokens(t)


def ig_enabled(): return bool(tokens()['ig'])
def th_enabled(): return bool(tokens()['th'])


# ---------- HTTP ----------
def _call(req, timeout=120):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'HTTP {e.code}: {e.read().decode(errors="replace")[:300]}') from None


def _get(url, **q):
    return _call(url + '?' + urllib.parse.urlencode(q))


def _post(url, **f):
    return _call(urllib.request.Request(url, urllib.parse.urlencode(f).encode(), method='POST'))


# ---------- 영상 잠깐 공개해 두기 (GitHub 릴리스) ----------
def _gh(method, url, data=None, ctype='application/json'):
    req = urllib.request.Request(url, data, method=method, headers={
        'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github+json', 'Content-Type': ctype})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise RuntimeError(f'GitHub {e.code}: {e.read().decode(errors="replace")[:300]}') from None


def _release():
    r = _gh('GET', f'https://api.github.com/repos/{REPO}/releases/tags/media')
    if r: return r
    return _gh('POST', f'https://api.github.com/repos/{REPO}/releases', json.dumps({
        'tag_name': 'media', 'name': 'media (자동 업로드용 임시 파일)', 'prerelease': True,
        'body': '인스타·스레드가 영상을 가져가도록 잠깐 올려 두는 곳. 올리고 나면 지워져요.'}).encode())


def host(path, name):
    """파일을 릴리스에 올리고 (공개 주소, 자산 id) 를 돌려준다. 같은 이름이 있으면 지우고 다시."""
    rel = _release()
    for a in rel.get('assets', []):
        if a['name'] == name: _gh('DELETE', a['url'])
    ctype = 'video/mp4' if name.endswith('.mp4') else 'image/jpeg'
    up = rel['upload_url'].split('{')[0] + '?' + urllib.parse.urlencode({'name': name})
    a = _gh('POST', up, open(path, 'rb').read(), ctype)
    return a['browser_download_url'], a['url']


def unhost(asset_url):
    try: _gh('DELETE', asset_url)
    except Exception as e: print('asset delete failed', repr(e)[:200])


def cover_jpg(png):
    from PIL import Image
    jpg = png.replace('.png', '.jpg')
    Image.open(png).convert('RGB').save(jpg, 'JPEG', quality=90)
    return jpg


# ---------- 올리기 ----------
def _wait(url, token, field, done, bad, limit=600):
    t0 = time.time()
    while time.time() - t0 < limit:
        time.sleep(15)
        r = _get(url, fields=field + (',error_message' if 'threads' in url else ''), access_token=token)
        s = r.get(field)
        if s in done: return
        if s in bad: raise RuntimeError(f'처리 실패: {r}')
    raise RuntimeError('처리 시간 초과')


def ig_post(video_url, caption, cover_url=None):
    tok = tokens()['ig']
    if tok.startswith('IG'):   # 인스타 로그인 토큰
        host_ = IG
        me = _get(f'{IG}/me', fields='user_id,username', access_token=tok); uid = me['user_id']
    else:                      # 비즈니스(통합 로그인) 시스템 사용자 토큰
        host_ = FB; uid = IG_USER_ID; me = {'username': 'town.econ'}
    IGH = host_
    f = dict(media_type='REELS', video_url=video_url, caption=ig_caption(caption)[:2200], share_to_feed='true', access_token=tok)
    if cover_url: f['cover_url'] = cover_url
    c = _post(f'{IGH}/{uid}/media', **f)['id']
    _wait(f'{IGH}/{c}', tok, 'status_code', ('FINISHED',), ('ERROR', 'EXPIRED'))
    mid = _post(f'{IGH}/{uid}/media_publish', creation_id=c, access_token=tok)['id']
    global last_ig_id; last_ig_id = mid
    try: return _get(f'{IGH}/{mid}', fields='permalink', access_token=tok)['permalink']
    except Exception: return f'https://www.instagram.com/{me.get("username", "")}/'


last_ig_id = None
last_th_id = None


def th_comment(post_id, text):
    """스레드 글에 내 계정 답글(댓글)을 단다. 권한: threads_manage_replies. 고정은 API 에 없음."""
    tok = tokens()['th']
    c = _post(f'{TH}/me/threads', media_type='TEXT', text=text[:500], reply_to_id=post_id, access_token=tok)['id']
    time.sleep(3)
    return _post(f'{TH}/me/threads_publish', creation_id=c, access_token=tok)['id']


def th_post_map(match):
    """올라간 스레드 글 → {대본 번호: 글 id}. 같은 편이 둘이면 최신 것."""
    tok = tokens()['th']
    out, url, q, pages = {}, f'{TH}/me/threads', dict(fields='id,text', limit=50, access_token=tok), 0
    while url and pages < 6:
        r = _get(url, **q) if q else _call(urllib.request.Request(url))
        q = None; pages += 1
        for m in r.get('data', []):
            jid = match(m.get('text', ''))
            if jid and jid not in out: out[jid] = m['id']
        url = r.get('paging', {}).get('next')
    return out


def _ig_host():
    tok = tokens()['ig']
    if tok.startswith('IG'):
        return IG, _get(f'{IG}/me', fields='user_id', access_token=tok)['user_id'], tok
    return FB, IG_USER_ID, tok


def ig_comment(media_id, text):
    """릴스에 계정 댓글을 단다. 권한: instagram_manage_comments (통합 로그인) / instagram_business_manage_comments (인스타 로그인).
    댓글 '고정'은 API 에 없어서 인스타 앱에서 손으로."""
    host_, _, tok = _ig_host()
    return _post(f'{host_}/{media_id}/comments', message=text, access_token=tok)['id']


def ig_media_map(match):
    """올라간 릴스 → {대본 번호: media id}. match(캡션) 가 번호를 돌려준다. 같은 편이 둘이면 최신 것."""
    host_, uid, tok = _ig_host()
    out, url, q, pages = {}, f'{host_}/{uid}/media', dict(fields='id,caption', limit=50, access_token=tok), 0
    while url and pages < 6:
        r = _get(url, **q) if q else _call(urllib.request.Request(url))
        q = None; pages += 1
        for m in r.get('data', []):
            jid = match(m.get('caption', ''))
            if jid and jid not in out: out[jid] = m['id']
        url = r.get('paging', {}).get('next')
    return out


PICK_MARK = '댓글로 A 또는 B'


def has_pick_comment(k, pid):
    """그 글에 이미 우리 고르기 댓글이 있으면 그 댓글 id, 없으면 ''. (같은 댓글 두 번 달기 방지)"""
    if k == 'ig':
        host_, _, tok = _ig_host()
        url, q = f'{host_}/{pid}/comments', dict(fields='id,text', limit=50, access_token=tok)
    else:
        tok = tokens()['th']
        url, q = f'{TH}/{pid}/replies', dict(fields='id,text', limit=50, access_token=tok)
    for m in _get(url, **q).get('data', []):
        if PICK_MARK in (m.get('text') or ''): return m['id']
    return ''


def ig_comment_permission():
    """통합 로그인(EAA) 토큰이면 댓글 권한이 있는지 본다. True/False, 알 수 없으면 None."""
    tok = tokens()['ig']
    if not tok or tok.startswith('IG'): return None
    try:
        d = _get(f'{FB}/me/permissions', access_token=tok).get('data', [])
        return any(p.get('permission') == 'instagram_manage_comments' and p.get('status') == 'granted' for p in d)
    except Exception as e:
        print('ig permission check failed', repr(e)[:200]); return None


def comment_denied(e):
    m = repr(e)
    return '(#10)' in m or '(#200)' in m or '(#3)' in m or 'permission' in m.lower()


def th_post(video_url, text):
    tok = tokens()['th']
    c = _post(f'{TH}/me/threads', media_type='VIDEO', video_url=video_url, text=text[:500], access_token=tok)['id']
    _wait(f'{TH}/{c}', tok, 'status', ('FINISHED',), ('ERROR', 'EXPIRED'))
    pid = _post(f'{TH}/me/threads_publish', creation_id=c, access_token=tok)['id']
    global last_th_id; last_th_id = pid
    try: return _get(f'{TH}/{pid}', fields='permalink', access_token=tok)['permalink']
    except Exception: return 'https://www.threads.net/'


def ig_caption(caption, limit=5):
    """인스타는 해시태그 5개까지: 본문은 그대로, 해시태그는 #동네경제학 을 맨 앞에 두고 5개만."""
    words = caption.split()
    tags = []
    for w in ['#동네경제학'] + [w for w in words if w.startswith('#')]:
        if w not in tags: tags.append(w)
    body = '\n'.join(l for l in caption.splitlines() if not l.strip().startswith('#')).rstrip()
    return (body + '\n\n' + ' '.join(tags[:limit])).strip()


def threads_text(caption):
    """스레드는 500자: 해시태그는 하나만(스레드는 글 하나에 주제 태그 1개) 남기고 본문 위주로."""
    lines = [l for l in caption.splitlines() if l.strip() and not l.strip().startswith('#')]
    return ('\n'.join(lines) + '\n\n#동네경제학').strip()[:500]


def upload_all(out, job, js, say=print):
    """완성 영상 하나를 인스타·스레드에 올린다. 이미 올린 곳은 건너뛴다. 결과 링크를 js 에 적는다."""
    todo = [k for k, on in (('instagram', ig_enabled()), ('threads', th_enabled())) if on and not js.get(k)]
    if not todo: return
    cap = job.get('caption', '')
    vurl, vasset = host(out, f'video_{int(time.time())}.mp4')
    curl = casset = None
    cov = out.replace('.mp4', '_cover.png')
    if 'instagram' in todo and os.path.exists(cov):
        try: curl, casset = host(cover_jpg(cov), vurl.rsplit('/', 1)[-1].replace('.mp4', '_cover.jpg'))
        except Exception as e: print('cover host failed', repr(e)[:200])
    try:
        for k in todo:
            try:
                link = ig_post(vurl, cap, curl) if k == 'instagram' else th_post(vurl, threads_text(cap))
                js[k] = link
                if k == 'instagram' and last_ig_id: js['ig_id'] = last_ig_id
                if k == 'threads' and last_th_id: js['th_id'] = last_th_id
                say(f'{"📸 인스타 릴스" if k == "instagram" else "🧵 스레드"}에 올렸어요: {link}')
            except Exception as e:
                print(k, 'upload failed', repr(e)[:500])
                say(f'⚠️ {"인스타" if k == "instagram" else "스레드"} 업로드 실패: {repr(e)[:250]}')
    finally:
        unhost(vasset)
        if casset: unhost(casset)


if __name__ == '__main__':   # 손으로 시험: python meta.py out/영상.mp4 jobs/대본.json
    import sys
    j = {}
    upload_all(sys.argv[1], json.load(open(sys.argv[2], encoding='utf-8')), j)
    print(j)
