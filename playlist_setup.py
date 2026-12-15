"""한 번 정리: 이미 유튜브에 올라간 영상들을 재생목록에 넣는다 (번호·편 순서). 결과만 출력.
playlist_setup.yml 이 이 파일을 고쳐 올리면 실행. 앞으로 올라가는 영상은 봇(bot.py yt_playlist)이 자동으로 넣는다.
2차(2026-12-15): 첫 실행에서 만든 직후 조회가 안 돼 같은 이름 목록이 여럿 생김 → 우리 이름의 목록을 모두 지우고 다시 만든다."""
import glob, json, time, youtube
st = json.load(open('state.json', encoding='utf-8'))['jobs']
jobs = {}
for jid, v in sorted(st.items()):
    f = glob.glob(f'jobs/{jid}_*.json')
    if v.get('youtube') and f: jobs[jid] = (v['youtube'], json.load(open(f[0], encoding='utf-8')))
plan = {}
for jid, (vid, j) in jobs.items():
    p = youtube.playlist_of(j, jid)
    if p: plan.setdefault(p[0], (p[1], []))[1].append((p[2], vid, jid))
# 같은 이름 목록 모두 지우기 (이번에 만든 것들)
tok = ''; mine = []
while True:
    r = youtube._api('GET', 'playlists?part=snippet,contentDetails&mine=true&maxResults=50' + (f'&pageToken={tok}' if tok else ''))
    mine += r.get('items', []); tok = r.get('nextPageToken')
    if not tok: break
for it in mine:
    t = it['snippet']['title']
    print('HAVE', t, it['id'], it['contentDetails']['itemCount'], it['snippet']['publishedAt'])
    if t in plan and it['snippet']['publishedAt'] >= '2026-12-15':
        youtube._api('DELETE', f"playlists?id={it['id']}", step='목록 지우기'); print('  deleted')
time.sleep(5)
for t, (desc, items) in plan.items():
    youtube._PL_NEW.pop(t, None)
    r = youtube._api('POST', 'playlists?part=snippet,status', {'snippet': {'title': t, 'description': desc, 'defaultLanguage': 'ko'},
                                                               'status': {'privacyStatus': 'public'}}, '재생목록 만들기')
    youtube._PL_NEW[t] = r['id']; print('NEW', t, r['id'])
time.sleep(10)
for t, (desc, items) in plan.items():
    pid = youtube._PL_NEW[t]
    for n, (k, vid, jid) in enumerate(sorted(items)):
        body = {'snippet': {'playlistId': pid, 'position': n, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}
        for i in range(5):
            try: youtube._api('POST', 'playlistItems?part=snippet', body, '넣기'); print(' ', t, jid, 'OK'); break
            except Exception as e:
                if i == 4: print(' ', t, jid, 'FAIL', e)
                else: time.sleep(5 * (i + 1))
time.sleep(5)
for t in plan:
    print('FINAL', t, youtube._PL_NEW[t], youtube._items(youtube._PL_NEW[t]))
