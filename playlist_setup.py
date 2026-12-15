"""한 번 정리: 이미 유튜브에 올라간 영상들을 재생목록에 넣는다 (번호·편 순서). 결과만 출력. 여러 번 돌려도 안전.
playlist_setup.yml 이 이 파일을 고쳐 올리면 실행. 앞으로 올라가는 영상은 봇(bot.py yt_playlist)이 자동으로 넣는다.
(2026-12-15: 만든 직후 조회가 안 돼 같은 이름이 여럿 생겼던 일 → 같은 이름은 영상 많은 하나만 남기고 지움. 너무 빨리 만들면 429 → 천천히)"""
import glob, json, time, youtube
st = json.load(open('state.json', encoding='utf-8'))['jobs']
plan = {}
for jid, v in sorted(st.items()):
    f = glob.glob(f'jobs/{jid}_*.json')
    if not (v.get('youtube') and f): continue
    p = youtube.playlist_of(json.load(open(f[0], encoding='utf-8')), jid)
    if p: plan.setdefault(p[0], (p[1], []))[1].append((p[2], v['youtube'], jid))
tok = ''; mine = []
while True:
    r = youtube._api('GET', 'playlists?part=snippet,contentDetails&mine=true&maxResults=50' + (f'&pageToken={tok}' if tok else ''))
    mine += r.get('items', []); tok = r.get('nextPageToken')
    if not tok: break
for t in plan:
    same = sorted([it for it in mine if it['snippet']['title'] == t], key=lambda it: -it['contentDetails']['itemCount'])
    for it in same[1:]:
        youtube._api('DELETE', f"playlists?id={it['id']}", step='중복 목록 지우기'); print('dup deleted', t)
    if same: youtube._PL_NEW[t] = same[0]['id']
for t, (desc, items) in plan.items():
    if t in youtube._PL_NEW: continue
    for i in range(4):
        try:
            r = youtube._api('POST', 'playlists?part=snippet,status', {'snippet': {'title': t, 'description': desc, 'defaultLanguage': 'ko'},
                                                                       'status': {'privacyStatus': 'public'}}, '재생목록 만들기')
            youtube._PL_NEW[t] = r['id']; print('NEW', t); break
        except Exception as e:
            print('create retry', t, e); time.sleep(30 * (i + 1))
    time.sleep(10)
time.sleep(10)
for t, (desc, items) in plan.items():
    pid = youtube._PL_NEW.get(t)
    if not pid: print('SKIP', t); continue
    have = youtube._items(pid); order = [vid for k, vid, jid in sorted(items)]
    for k, vid, jid in sorted(items):
        if vid in have: continue
        pos = sum(1 for v in have if v in order and order.index(v) < order.index(vid))
        body = {'snippet': {'playlistId': pid, 'position': pos, 'resourceId': {'kind': 'youtube#video', 'videoId': vid}}}
        for i in range(5):
            try:
                youtube._api('POST', 'playlistItems?part=snippet', body, '넣기'); have.insert(pos, vid); print(' ', t, jid, 'OK'); break
            except Exception as e:
                if i == 4: print(' ', t, jid, 'FAIL', e)
                else: time.sleep(10 * (i + 1))
        time.sleep(2)
time.sleep(5)
for t in plan:
    pid = youtube._PL_NEW.get(t)
    if pid: print('FINAL', t, pid, youtube._items(pid))
