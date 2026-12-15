"""완성 영상을 YouTube(쇼츠)에 올린다. 무료 YouTube Data API v3 (업로드 1번 = 할당량 약 1,600 / 하루 10,000).

비밀(GitHub Secrets): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN (dragmonbur2 채널로 허락받은 열쇠).
셋 중 하나라도 없으면 아무것도 하지 않는다.
주의: 구글 심사 전에는 API로 올린 영상이 '비공개'로 고정된다 → 유튜브 스튜디오에서 공개로 바꾸거나 심사 신청.
"""
import json, os, urllib.error, urllib.parse, urllib.request


class YTError(RuntimeError):
    pass


def _open(req, data=None, timeout=60, step=''):
    """urlopen 과 같지만, 실패하면 구글이 보낸 이유(본문)까지 오류에 담는다."""
    try:
        return urllib.request.urlopen(req, data, timeout=timeout)
    except urllib.error.HTTPError as e:
        try: body = e.read().decode('utf-8', 'replace')
        except Exception: body = ''
        why = body
        try:
            j = json.loads(body)
            if isinstance(j.get('error'), dict):
                er = j['error']; why = er.get('message', '') + ' ' + ','.join(x.get('reason', '') for x in er.get('errors', []))
            else:
                why = f"{j.get('error', '')} {j.get('error_description', '')}"
        except Exception: pass
        raise YTError(f'{step} HTTP {e.code}: {why.strip()[:300]}') from None


TOK_FILE = 'yt_token.enc'   # 텔레그램 /유튜브열쇠 로 새로 받은 열쇠 (공개 저장소라 암호화, meta.py 와 같은 방식). 있으면 Secrets 보다 먼저 씀
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl'
REDIRECT = 'http://localhost'


def _saved_refresh():
    if not os.path.exists(TOK_FILE): return ''
    try:
        import meta
        return json.loads(meta._crypt(open(TOK_FILE, 'rb').read(), True)).get('refresh', '')
    except Exception as e:
        print('yt token file unreadable', repr(e)[:200]); return ''


def _refresh():
    return _saved_refresh() or os.environ.get('YT_REFRESH_TOKEN', '').strip()


def enabled():
    return all(os.environ.get(k, '').strip() for k in ('YT_CLIENT_ID', 'YT_CLIENT_SECRET')) and bool(_refresh())


def auth_url():
    """채널 계정(dragmonbur2)으로 열 허락 링크. 허락하면 localhost 오류 페이지로 가는데, 그 주소를 봇에게 보내면 된다."""
    q = {'client_id': os.environ['YT_CLIENT_ID'].strip(), 'redirect_uri': REDIRECT, 'response_type': 'code',
         'scope': SCOPES, 'access_type': 'offline', 'prompt': 'consent'}
    return 'https://accounts.google.com/o/oauth2/v2/auth?' + urllib.parse.urlencode(q)


def finish_auth(pasted):
    """붙여 준 주소(…?code=…)에서 코드를 꺼내 새 열쇠로 바꾸고 암호화해 저장한다. 받은 권한 목록을 돌려준다."""
    import re
    m = re.search(r'[?&]code=([^&\s#]+)', pasted)
    code = urllib.parse.unquote(m.group(1)) if m else ''
    if not code: raise YTError('주소에 code= 가 없어요')
    data = urllib.parse.urlencode({'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
                                   'code': code, 'redirect_uri': REDIRECT, 'grant_type': 'authorization_code'}).encode()
    with _open('https://oauth2.googleapis.com/token', data, 60, '열쇠 받기') as r:
        t = json.load(r)
    if not t.get('refresh_token'): raise YTError('새 열쇠(refresh_token)가 안 왔어요. 링크를 다시 받아 처음부터 해 주세요.')
    import meta
    if not meta._key(): raise YTError('암호화 키가 없어 저장 못 함')
    open(TOK_FILE, 'wb').write(meta._crypt(json.dumps({'refresh': t['refresh_token']}).encode(), False))
    return t.get('scope', '')


def _token():
    data = urllib.parse.urlencode({'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
                                   'refresh_token': _refresh(), 'grant_type': 'refresh_token'}).encode()
    with _open('https://oauth2.googleapis.com/token', data, 60, '열쇠(토큰)') as r:
        return json.load(r)['access_token']


def meta(job):
    """대본 JSON → 유튜브 제목·설명·태그."""
    title = ' '.join(t.strip() for t in job.get('title', []) if t.strip())
    s = job.get('series')
    if s: title = f"{title} | {s['name']}의 비밀 {s['ep']}"
    title = (title[:90] + ' #Shorts').strip()
    cap = job.get('caption', '')
    tags = [t.lstrip('#') for t in cap.split() if t.startswith('#')][:15]
    return title[:100], cap[:4900], tags


def upload(path, job, privacy='public'):
    """업로드하고 영상 id 를 돌려준다."""
    title, desc, tags = meta(job)
    body = {'snippet': {'title': title, 'description': desc, 'tags': tags, 'categoryId': '27', 'defaultLanguage': 'ko'},
            'status': {'privacyStatus': privacy, 'selfDeclaredMadeForKids': False}}
    tok = _token(); size = os.path.getsize(path)
    req = urllib.request.Request('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
                                 json.dumps(body).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                                          'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)})
    with _open(req, timeout=60, step='업로드 시작') as r:
        loc = r.headers['Location']
    with open(path, 'rb') as f:
        put = urllib.request.Request(loc, f.read(), method='PUT', headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'video/mp4'})
    with _open(put, timeout=600, step='영상 보내기') as r:
        return json.load(r)['id']


def set_thumbnail(vid, png):
    """커버 이미지를 썸네일로 (JPEG 로 바꿔 2MB 아래로). 채널이 전화번호 인증돼 있어야 됨."""
    import io
    from PIL import Image
    buf = io.BytesIO(); q = 90
    im = Image.open(png).convert('RGB')
    while True:
        buf.seek(0); buf.truncate(); im.save(buf, 'JPEG', quality=q)
        if buf.tell() < 1_900_000 or q <= 50: break
        q -= 10
    req = urllib.request.Request(f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}', buf.getvalue(),
                                 method='POST', headers={'Authorization': f'Bearer {_token()}', 'Content-Type': 'image/jpeg'})
    with _open(req, timeout=120, step='썸네일') as r:
        return json.load(r)


def pick_text(job):
    """대본의 "pick"(둘 중 고르기) → 댓글 글. 없으면 빈 글."""
    p = job.get('pick') or {}
    if not all(str(p.get(k, '')).strip() for k in ('q', 'a', 'b')): return ''
    return (f"{p['q'].strip()}\n\n🅰️ {p['a'].strip()}\n🅱️ {p['b'].strip()}\n\n댓글로 A 또는 B 남겨 주세요!"
            f"\n궁금한 동네 속 경제 이야기도 댓글로 적어 주시면 영상으로 풀어 드릴게요 🙌")


def comment(vid, text):
    """채널 계정으로 댓글을 단다 (commentThreads.insert, 할당량 50). 댓글 id 를 돌려준다.
    열쇠에 youtube.force-ssl 권한이 있어야 함 (업로드 전용 열쇠면 403 insufficientPermissions).
    댓글 '고정'은 API 에 없어서 유튜브 앱·스튜디오에서 손으로 해야 한다."""
    body = {'snippet': {'videoId': vid, 'topLevelComment': {'snippet': {'textOriginal': text}}}}
    req = urllib.request.Request('https://www.googleapis.com/youtube/v3/commentThreads?part=snippet', json.dumps(body).encode(),
                                 method='POST', headers={'Authorization': f'Bearer {_token()}', 'Content-Type': 'application/json; charset=UTF-8'})
    with _open(req, timeout=60, step='댓글') as r:
        return json.load(r)['id']


def scope_missing(e):
    m = str(e)
    return '댓글' in m and ('insufficient' in m.lower() or 'SCOPE' in m or 'HTTP 403' in m and 'forbidden' in m.lower())


if __name__ == '__main__':   # 손으로 시험: python youtube.py out/영상.mp4 jobs/대본.json [private]
    import sys
    job = json.load(open(sys.argv[2], encoding='utf-8'))
    print(upload(sys.argv[1], job, sys.argv[3] if len(sys.argv) > 3 else 'public'))


# ---------------------------------------------------------------- 재생목록 (2026-12-15)
# playlists.list 1, playlistItems.list 1, playlists.insert 50, playlistItems.insert 50 (할당량 하루 10,000). force-ssl 권한 필요.
PL_FILE = 'playlists.json'


def _pl_conf():
    try: return json.load(open(PL_FILE, encoding='utf-8'))
    except Exception: return {}


def playlist_of(job, jid=''):
    """대본 → (재생목록 이름, 설명, 순서 키). 맞는 목록이 없으면 None."""
    c = _pl_conf(); s = job.get('series')
    if s:
        n = s['name']; ga = '이' if n and 0xAC00 <= ord(n[-1]) <= 0xD7A3 and (ord(n[-1]) - 0xAC00) % 28 else '가'
        return (f"{n}의 비밀", c.get('series_desc', '').replace('{name}', n).replace('{ga}', ga), int(s.get('ep', 0)))
    t = (job.get('playlist') or c.get('by_job', {}).get(jid, '')).strip()
    if not t: return None
    return (t, c.get('topics', {}).get(t, ''), int(jid) if jid.isdigit() else 999)


def _api(method, path, body=None, step='재생목록'):
    req = urllib.request.Request('https://www.googleapis.com/youtube/v3/' + path, json.dumps(body).encode() if body is not None else None,
                                 method=method, headers={'Authorization': f'Bearer {_token()}', 'Content-Type': 'application/json; charset=UTF-8'})
    with _open(req, timeout=60, step=step) as r:
        b = r.read()
        return json.loads(b) if b.strip() else {}


def _find_playlist(title):
    tok = ''
    while True:
        r = _api('GET', 'playlists?part=snippet&mine=true&maxResults=50' + (f'&pageToken={tok}' if tok else ''), step='재생목록 찾기')
        for it in r.get('items', []):
            if it['snippet']['title'] == title: return it['id']
        tok = r.get('nextPageToken')
        if not tok: return None


_PL_NEW = {}   # 이번 실행에서 만든 목록 (만든 직후엔 목록 조회에 바로 안 잡혀 중복 생성·404 가 남)


def ensure_playlist(title, desc=''):
    """이름이 같은 재생목록 id. 없으면 공개로 새로 만든다."""
    if title in _PL_NEW: return _PL_NEW[title], False
    pid = _find_playlist(title)
    if pid: return pid, False
    r = _api('POST', 'playlists?part=snippet,status', {'snippet': {'title': title, 'description': desc, 'defaultLanguage': 'ko'},
                                                        'status': {'privacyStatus': 'public'}}, '재생목록 만들기')
    _PL_NEW[title] = r['id']
    return r['id'], True


def _items(pid):
    out, tok = [], ''
    while True:
        try:
            r = _api('GET', f'playlistItems?part=snippet&playlistId={pid}&maxResults=50' + (f'&pageToken={tok}' if tok else ''), step='재생목록 영상')
        except YTError as e:
            if 'playlistNotFound' in str(e) and pid in _PL_NEW.values(): return out   # 방금 만든 빈 목록
            raise
        out += [it['snippet']['resourceId']['videoId'] for it in r.get('items', [])]
        tok = r.get('nextPageToken')
        if not tok: return out


def add_to_playlist(vid, job, jid='', keys=None):
    """영상을 맞는 재생목록에 넣는다 (이미 있으면 그대로). keys = {영상id: 순서 키} 로 주면 순서 맞는 자리에 끼운다.
    돌려주는 값: (목록 이름, 새로 넣었나) 또는 None(맞는 목록 없음)."""
    p = playlist_of(job, jid)
    if not p: return None
    title, desc, key = p
    pid, _ = ensure_playlist(title, desc)
    have = _items(pid)
    if vid in have: return title, False
    keys = keys or {}
    pos = sum(1 for v in have if keys.get(v, -1) < key)   # 모르는 영상은 앞쪽으로 침
    body = {'snippet': {'playlistId': pid, 'position': pos, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}
    import time
    for i in range(4):   # 방금 만든 목록은 몇 초 뒤에야 넣기가 됨
        try:
            _api('POST', 'playlistItems?part=snippet', body, '재생목록에 넣기'); break
        except YTError as e:
            if 'playlistNotFound' not in str(e) or i == 3: raise
            time.sleep(5 * (i + 1))
    return title, True
