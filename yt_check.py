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
