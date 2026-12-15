"""한 번 정리: 이미 유튜브에 올라간 영상들을 재생목록에 넣는다 (번호·편 순서). 이미 있으면 건너뜀. 결과만 출력.
playlist_setup.yml 이 이 파일을 고쳐 올리면 실행. 앞으로 올라가는 영상은 봇(bot.py yt_playlist)이 자동으로 넣는다."""
import glob, json, youtube
st = json.load(open('state.json', encoding='utf-8'))['jobs']
jobs = {}
for jid, v in sorted(st.items()):
    f = glob.glob(f'jobs/{jid}_*.json')
    if v.get('youtube') and f: jobs[jid] = (v['youtube'], json.load(open(f[0], encoding='utf-8')))
keys = {vid: p[2] for jid, (vid, j) in jobs.items() if (p := youtube.playlist_of(j, jid))}
# 순서 키 작은 것부터 넣어야 자리가 맞음
for jid, (vid, j) in sorted(jobs.items(), key=lambda kv: keys.get(kv[1][0], 0)):
    try: print(jid, vid, youtube.add_to_playlist(vid, j, jid, keys))
    except Exception as e: print(jid, vid, 'FAIL', e)
for t in sorted({youtube.playlist_of(j, jid)[0] for jid, (vid, j) in jobs.items() if youtube.playlist_of(j, jid)}):
    pid = youtube._find_playlist(t); print('PLAYLIST', t, pid, youtube._items(pid) if pid else None)
