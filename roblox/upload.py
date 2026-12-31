"""roblox/ 영상 한 편을 mister.airplane 인스타에 릴스로 한 번 올린다 (비밀 KKUK_IG_TOKEN). 같은 영상은 두 번 올리지 않는다."""
import json, os, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import meta

HERE = Path(__file__).resolve().parent
video, caption = HERE / sys.argv[1], HERE / sys.argv[2]
log = HERE / 'posted.json'
posted = json.loads(log.read_text()) if log.exists() else {}
if video.name in posted:
    sys.exit(f'이미 올림: {posted[video.name]}')
tok = os.environ.get('KKUK_IG_TOKEN', '').strip() or sys.exit('KKUK_IG_TOKEN 없음')
url, asset = meta.host(str(video), f'roblox_{int(time.time())}.mp4')
try:
    if tok.startswith('IG'):
        base, uid = meta.IG, meta._get(f'{meta.IG}/me', fields='user_id', access_token=tok)['user_id']
    else:
        base, uid = meta.FB, '17841464632073897'   # mister.airplane (공개 id)
    c = meta._post(f'{base}/{uid}/media', media_type='REELS', video_url=url,
                   caption=caption.read_text(encoding='utf-8').strip(), share_to_feed='true', access_token=tok)['id']
    meta._wait(f'{base}/{c}', tok, 'status_code', ('FINISHED',), ('ERROR', 'EXPIRED'))
    mid = meta._post(f'{base}/{uid}/media_publish', creation_id=c, access_token=tok)['id']
    posted[video.name] = mid
    log.write_text(json.dumps(posted))
    link = meta._get(f'{base}/{mid}', fields='permalink', access_token=tok)['permalink']
    posted[video.name] = link
    log.write_text(json.dumps(posted))
    print('LINK', link)
finally:
    meta.unhost(asset)
