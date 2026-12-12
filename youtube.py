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


def enabled():
    return all(os.environ.get(k, '').strip() for k in ('YT_CLIENT_ID', 'YT_CLIENT_SECRET', 'YT_REFRESH_TOKEN'))


def _token():
    data = urllib.parse.urlencode({'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
                                   'refresh_token': os.environ['YT_REFRESH_TOKEN'].strip(), 'grant_type': 'refresh_token'}).encode()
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


if __name__ == '__main__':   # 손으로 시험: python youtube.py out/영상.mp4 jobs/대본.json [private]
    import sys
    job = json.load(open(sys.argv[2], encoding='utf-8'))
    print(upload(sys.argv[1], job, sys.argv[3] if len(sys.argv) > 3 else 'public'))
