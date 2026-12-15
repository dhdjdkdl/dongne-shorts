"""유튜브 열쇠 점검: 토큰 받기 → 내 채널 조회 → 업로드 시작 요청(실제 영상은 안 보냄). 결과만 출력."""
import json, os, urllib.request, youtube
print('secrets set:', {k: bool(os.environ.get(k, '').strip()) for k in ('YT_CLIENT_ID', 'YT_CLIENT_SECRET', 'YT_REFRESH_TOKEN')})
try:
    tok = youtube._token(); print('token OK')
except Exception as e:
    print('TOKEN FAIL:', e); raise SystemExit(0)
try:
    with youtube._open(urllib.request.Request('https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true',
                       headers={'Authorization': f'Bearer {tok}'}), step='채널 조회') as r:
        print('channel:', [i['snippet']['title'] for i in json.load(r).get('items', [])])
except Exception as e:
    print('CHANNEL FAIL:', e)
job = json.load(open([f for f in sorted(os.listdir('jobs')) if f.startswith('27_') and f.endswith('.json')] and 'jobs/' + [f for f in sorted(os.listdir('jobs')) if f.startswith('27_') and f.endswith('.json')][0], encoding='utf-8'))
title, desc, tags = youtube.meta(job)
body = {'snippet': {'title': title, 'description': desc, 'tags': tags, 'categoryId': '27', 'defaultLanguage': 'ko'},
        'status': {'privacyStatus': 'private', 'selfDeclaredMadeForKids': False}}
try:
    req = urllib.request.Request('https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status',
                                 json.dumps(body).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json; charset=UTF-8',
                                          'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': '1000000'})
    with youtube._open(req, step='업로드 시작') as r:
        print('upload start OK (session made, nothing sent)')
except Exception as e:
    print('UPLOAD START FAIL:', e)

# ---- 댓글 권한 점검 (2026-12-15): 실제 댓글은 달지 않음
try:
    with urllib.request.urlopen('https://oauth2.googleapis.com/tokeninfo?access_token=' + tok) as r:
        print('YT scopes:', json.load(r).get('scope'))
except Exception as e:
    print('YT tokeninfo fail:', e)
try:
    import meta
    t = meta.tokens()
    print('IG token kind:', 'IG' if t['ig'].startswith('IG') else ('EAA' if t['ig'] else 'none'))
    if t['ig'] and not t['ig'].startswith('IG'):
        d = meta._get(f'{meta.FB}/me/permissions', access_token=t['ig']).get('data', [])
        print('IG perms:', [p['permission'] for p in d if p.get('status') == 'granted'])
    elif t['ig']:
        print('IG me:', meta._get(f'{meta.IG}/me', fields='user_id,username', access_token=t['ig']).get('username'))
except Exception as e:
    print('IG check fail:', e)
try:
    tt = meta.tokens()['th']
    last = meta._get(f'{meta.TH}/me/threads', fields='id', limit=1, access_token=tt)['data'][0]['id']
    c = meta._post(f'{meta.TH}/me/threads', media_type='TEXT', text='권한 점검(게시 안 함)', reply_to_id=last, access_token=tt)
    print('TH reply container OK (not published)')
except Exception as e:
    print('TH reply fail:', str(e)[:300])
