"""한 번만: 인스타·스레드에 올라간 예전 글 전부에 고르기 댓글 (2026-12-15 사용자 "기존 영상에 다 달아줘").
이미 우리 고르기 댓글이 있는 글은 건너뜀. 봇 state 는 안 건드림 (봇은 나중에 같은 댓글을 찾아 기록만 함)."""
import json, glob, time, meta, report, youtube
rj = report.load_jobs()
picks = {}
for f in glob.glob('jobs/*.json'):
    try:
        j = json.load(open(f, encoding='utf-8')); t = youtube.pick_text(j)
        if t: picks[str(j['id'])] = t
    except Exception: pass
for k, on, lister, poster in (('ig', meta.ig_enabled(), meta.ig_media_map, meta.ig_comment), ('th', meta.th_enabled(), meta.th_post_map, meta.th_comment)):
    if not on: print(k, 'off'); continue
    m = lister(lambda cap: report.match(rj, cap))
    print(k, 'posts matched:', sorted(m))
    done, skip, fail = [], [], []
    for jid in sorted(m):
        if jid not in picks: continue
        try:
            if meta.has_pick_comment(k, m[jid]): skip.append(jid); continue
            poster(m[jid], picks[jid]); done.append(jid); time.sleep(4)
        except Exception as e:
            fail.append(jid); print(k, jid, 'FAIL', str(e)[:200])
    print(k, 'done:', done, 'already:', skip, 'fail:', fail)
