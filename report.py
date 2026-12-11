"""주간 조회수 보고서: 유튜브·인스타·스레드에서 영상별 조회수를 모아 어떤 주제가 잘 됐는지 정리한다. 추가 비용 없음.

- 유튜브: 업로드할 때 쓰는 열쇠(YT_*)로 videos.list 통계를 읽는다. 열쇠 권한이 업로드뿐이라 거절되면
  YT_API_KEY(무료 API 키, 있으면)로, 그것도 없으면 채널 공개 RSS(최근 15편 조회수)로 읽는다.
- 인스타·스레드: 자동 업로드에 쓰는 토큰으로 게시물 목록을 읽고 캡션 첫 줄로 대본 번호를 찾는다
  (손으로 올린 예전 게시물도 잡힘). 조회수(insights) 권한이 없으면 좋아요·댓글만.
- 결과: stats/latest.json(영상별 누적), stats/history/<날짜>.json(주간 기록), stats/report.md(Claude가 다음 주제 고를 때 읽음).
  공개 저장소라 누구나 볼 수 있지만, 조회수·좋아요는 원래 공개된 숫자라 문제없다.
- 워크플로 report.yml 이 매일 한 번 돌며 월요일 09시(한국) 뒤 첫 실행 때 결과 창으로 보낸다 (봇 실행과 따로 돌아 봇을 방해하지 않음).
  텔레그램 /보고서 로 바로 받을 수도 있다 (봇이 깨어 있을 때). stats/request.txt 를 push 해도 바로 보낸다.
손으로 시험: python report.py  (비밀값 있는 환경에서; 텔레그램 없이 보고서 글만 출력)
"""
import glob, json, os, re, time, urllib.parse, urllib.request, urllib.error
import xml.etree.ElementTree as ET

CHANNEL_ID = 'UCL3-04kSRwII3CkzLQyHA5w'   # 동네경제학 유튜브 채널 (공개 id)
STATS = 'stats'
KST = 9 * 3600
GENERIC = {'#동네경제학', '#운영관리', '#생활경제', '#경제학', '#경제상식', '#쇼츠', '#Shorts'}
KINDS = ('#운영관리', '#경제학', '#생활경제')
PLAT = (('yt', '유튜브'), ('ig', '인스타'), ('th', '스레드'))


def _get(url, headers=None, timeout=60):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'HTTP {e.code}: {e.read().decode(errors="replace")[:200]}') from None


def _json(url, **q):
    return json.loads(_get(url + ('?' + urllib.parse.urlencode(q) if q else '')))


def norm(s):
    return re.sub(r'[^0-9A-Za-z가-힣]', '', s or '')


# ---------------------------------------------------------------- 대본
def load_jobs():
    jobs = {}
    for f in glob.glob('jobs/*.json'):
        try: j = json.load(open(f, encoding='utf-8-sig'))
        except Exception: continue
        cap = j.get('caption', '')
        lines = [l.strip() for l in cap.splitlines() if l.strip() and not l.strip().startswith('#')]
        s = j.get('series')
        if s and lines and norm(lines[0]) == norm(f"{s['name']}의 비밀 {s['ep']}"): lines = lines[1:]   # 시리즈 첫 줄은 배지라 질문 줄로 맞춤
        words = [w for w in cap.split() if w.startswith('#')]
        tags = [w for w in words if w not in GENERIC]
        kind = f"{s['name']} 시리즈" if s else next((w.lstrip('#') for w in words if w in KINDS), '기타')
        jobs[str(j['id'])] = {'kind': kind, 'title': ' '.join(t.strip() for t in j.get('title', [])), 'key': norm(lines[0])[:14] if lines else '',
                              'series': f"{s['name']} {s['ep']}" if s else '', 'tags': tags[:4]}
    return jobs


def match(jobs, text):
    t = norm(text)
    best = None
    for jid, j in jobs.items():
        if j['key'] and len(j['key']) >= 6 and j['key'] in t[:80]:
            if not best or len(j['key']) > len(jobs[best]['key']): best = jid
    return best


# ---------------------------------------------------------------- 유튜브
def yt_stats(state):
    ids = {v['youtube']: jid for jid, v in state.get('jobs', {}).items() if v.get('youtube')}
    out, how = {}, ''
    if not ids: return out, '올린 영상 없음'
    auth = None
    try:
        import youtube
        if youtube.enabled(): auth = {'Authorization': 'Bearer ' + youtube._token()}
    except Exception as e:
        print('yt token failed', repr(e)[:200])
    key = os.environ.get('YT_API_KEY', '').strip()
    for mode in ('oauth', 'key'):
        if (mode == 'oauth' and not auth) or (mode == 'key' and not key): continue
        try:
            vids = list(ids)
            for i in range(0, len(vids), 50):
                q = {'part': 'statistics,snippet', 'id': ','.join(vids[i:i + 50])}
                if mode == 'key': q['key'] = key
                r = json.loads(_get('https://www.googleapis.com/youtube/v3/videos?' + urllib.parse.urlencode(q),
                                    auth if mode == 'oauth' else None))
                for it in r.get('items', []):
                    st = it.get('statistics', {})
                    out[ids[it['id']]] = {'views': int(st.get('viewCount', 0)), 'likes': int(st.get('likeCount', 0)),
                                          'comments': int(st.get('commentCount', 0)), 'at': it['snippet'].get('publishedAt', '')}
            return out, ''
        except Exception as e:
            print('yt videos.list', mode, 'failed', repr(e)[:200])
    # 마지막 방법: 채널 공개 RSS (최근 15편만)
    try:
        ns = {'a': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015', 'm': 'http://search.yahoo.com/mrss/'}
        root = ET.fromstring(_get(f'https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}'))
        for e in root.findall('a:entry', ns):
            vid = e.findtext('yt:videoId', '', ns)
            if vid not in ids: continue
            st = e.find('m:group/m:community/m:statistics', ns); rt = e.find('m:group/m:community/m:starRating', ns)
            out[ids[vid]] = {'views': int(st.get('views', 0)) if st is not None else 0,
                             'likes': int(rt.get('count', 0)) if rt is not None else 0, 'at': e.findtext('a:published', '', ns)}
        return out, '공개 RSS(최근 15편)'
    except Exception as e:
        print('yt rss failed', repr(e)[:200])
        return out, '읽기 실패'


# ---------------------------------------------------------------- 인스타
def ig_stats(jobs):
    import meta
    tok = meta.tokens()['ig']
    if not tok: return {}, '토큰 없음'
    if tok.startswith('IG'):
        host = meta.IG; uid = _json(f'{host}/me', fields='user_id', access_token=tok)['user_id']
    else:
        host = meta.FB; uid = meta.IG_USER_ID
    out, no_ins, url = {}, 0, f'{host}/{uid}/media'
    q = dict(fields='id,caption,timestamp,like_count,comments_count,media_product_type', limit=50, access_token=tok)
    pages = 0
    while url and pages < 6:
        r = _json(url, **q) if q else json.loads(_get(url))
        q = None; pages += 1
        for m in r.get('data', []):
            jid = match(jobs, m.get('caption', ''))
            if not jid: continue
            s = {'views': 0, 'likes': m.get('like_count', 0), 'comments': m.get('comments_count', 0), 'at': m.get('timestamp', '')}
            try:
                ins = _json(f"{host}/{m['id']}/insights", metric='views,reach,saved,shares', access_token=tok)
                for d in ins.get('data', []):
                    s[d['name']] = (d.get('values') or [{}])[0].get('value', d.get('total_value', {}).get('value', 0))
            except Exception as e:
                no_ins += 1
                if no_ins == 1: print('ig insights failed', repr(e)[:200])
            prev = out.get(jid)
            if not prev or s['views'] + s['likes'] > prev['views'] + prev['likes']: out[jid] = s   # 같은 편을 두 번 올렸으면 큰 쪽
        url = r.get('paging', {}).get('next')
    return out, ('조회수 권한 없음(좋아요·댓글만)' if no_ins and no_ins == len(out) else '')


# ---------------------------------------------------------------- 스레드
def th_stats(jobs):
    import meta
    tok = meta.tokens()['th']
    if not tok: return {}, '토큰 없음'
    out, no_ins = {}, 0
    r = _json(f'{meta.TH}/me/threads', fields='id,text,timestamp,media_type', limit=50, access_token=tok)
    for m in r.get('data', []):
        jid = match(jobs, m.get('text', ''))
        if not jid or jid in out: continue
        s = {'views': 0, 'likes': 0, 'comments': 0, 'at': m.get('timestamp', '')}
        try:
            ins = _json(f"{meta.TH}/{m['id']}/insights", metric='views,likes,replies,reposts,shares', access_token=tok)
            for d in ins.get('data', []):
                v = (d.get('values') or [{}])[0].get('value', d.get('total_value', {}).get('value', 0))
                s['comments' if d['name'] == 'replies' else d['name']] = v
        except Exception as e:
            no_ins += 1
            if no_ins == 1: print('threads insights failed', repr(e)[:200])
        out[jid] = s
    return out, ('조회수 권한 없음' if no_ins and no_ins == len(out) else '')


# ---------------------------------------------------------------- 보고서
def days_since(iso, now):
    try:
        import calendar
        t = calendar.timegm(time.strptime(iso[:19], '%Y-%m-%dT%H:%M:%S'))
        return max(1.0, (now - t) / 86400)
    except Exception:
        return None


def collect(state):
    jobs = load_jobs()
    data, notes = {}, {}
    for k, fn in (('yt', lambda: yt_stats(state)), ('ig', lambda: ig_stats(jobs)), ('th', lambda: th_stats(jobs))):
        try: data[k], notes[k] = fn()
        except Exception as e:
            print(k, 'stats failed', repr(e)[:300]); data[k], notes[k] = {}, '읽기 실패'
    return jobs, data, notes


def build(state, jobs, data, notes, prev=None, now=None):
    now = now or time.time()
    rows = {}
    for k, _ in PLAT:
        for jid, s in data[k].items():
            r = rows.setdefault(jid, {'id': jid, 'title': jobs.get(jid, {}).get('title', ''), 'series': jobs.get(jid, {}).get('series', ''),
                                      'tags': jobs.get(jid, {}).get('tags', []), 'kind': jobs.get(jid, {}).get('kind', ''), 'views': 0, 'likes': 0, 'first': None})
            r[k] = {x: s.get(x, 0) for x in ('views', 'likes', 'comments', 'saved', 'shares') if s.get(x) is not None}
            r['views'] += s.get('views', 0); r['likes'] += s.get('likes', 0)
            d = days_since(s.get('at', ''), now)
            if d and (r['first'] is None or d > r['first']): r['first'] = d
    prev_rows = (prev or {}).get('rows', {})
    for jid, r in rows.items():
        r['week'] = r['views'] - prev_rows.get(jid, {}).get('views', 0) if jid in prev_rows else None
        r['per_day'] = round(r['views'] / r['first']) if r['first'] else None
        r['days'] = round(r['first']) if r['first'] else None
        del r['first']
    snap = {'date': time.strftime('%Y-%m-%d', time.gmtime(now + KST)), 'rows': rows, 'notes': notes}

    ranked = sorted(rows.values(), key=lambda r: -r['views'])
    tot = {k: sum(r.get(k, {}).get('views', 0) for r in rows.values()) for k, _ in PLAT}
    lines = [f"📊 동네경제학 주간 조회수 보고서 ({snap['date']})", '',
             '전체 조회수: ' + ' · '.join(f"{n} {tot[k]:,}" + (f" ({notes[k]})" if notes.get(k) else '') for k, n in PLAT)]
    if prev:
        wk = sum(r['week'] or 0 for r in rows.values())
        lines.append(f"지난 보고서({prev.get('date')}) 뒤로 +{wk:,}회")
    lines += ['', '🏆 많이 본 영상 TOP 5']
    for i, r in enumerate(ranked[:5], 1):
        per = ' / '.join(f"{n[0]} {r[k]['views']:,}" if r[k].get('views') or '권한' not in (notes.get(k) or '') else f"{n[0]} ♥{r[k].get('likes', 0)}"
                         for k, n in PLAT if k in r)
        lines.append(f"{i}. {r['id']} {r['title']} — {r['views']:,}회 ({per})")
    fresh = [r for r in rows.values() if r['per_day'] is not None and r['days'] >= 3]   # 올린 지 3일 안 된 건 아직 비교 안 함
    if len(fresh) >= 4:
        fast = sorted(fresh, key=lambda r: -r['per_day'])
        lines += ['', '🚀 하루 평균 조회수가 높은 영상 (올린 지 오래된 영상과 공정하게 비교)']
        lines += [f"• {r['id']} {r['title']} — 하루 {r['per_day']:,}회 ({r['days']}일)" for r in fast[:3]]
        lines += ['', '🐢 아쉬운 영상']
        lines += [f"• {r['id']} {r['title']} — 하루 {r['per_day']:,}회 ({r['days']}일)" for r in fast[-2:]]
    if prev and any(r['week'] for r in rows.values()):
        best = max(rows.values(), key=lambda r: r['week'] or 0)
        lines += ['', f"📈 이번 주 가장 많이 늘어난 영상: {best['id']} {best['title']} (+{best['week']:,})"]
    # 종류(운영관리/경제학/생활경제/시리즈)별 평균 — 2편 이상인 것만
    by = {}
    for r in fresh:
        by.setdefault(r['kind'], []).append(r['per_day'])
    tg = sorted(((sum(v) / len(v), t, len(v)) for t, v in by.items() if len(v) >= 2), reverse=True)
    if tg:
        lines += ['', '🔎 종류별 하루 평균 조회수: ' + ', '.join(f"{t} {a:,.0f}({n}편)" for a, t, n in tg[:5])]
    if len(fresh) >= 4:
        lines += ['', '다음 주제는 위에서 잘 된 유형 쪽으로 더 고를게요.']
    if not rows:
        lines += ['', '아직 모은 숫자가 없어요.']
    text = '\n'.join(lines)

    # Claude가 다음 주제 고를 때 읽는 파일
    md = [f"# 동네경제학 조회수 요약 ({snap['date']}, 매주 자동 갱신)", '',
          '다음 주제를 고를 때 참고: 하루 평균 조회수(올린 지 오래된 영상 보정)가 높은 영상의 공통점(장소·원리·질문 방식)을 더 쓰고, 낮은 쪽은 줄인다.',
          '시리즈 순서·뻔한 주제 금지 규칙이 이보다 먼저다. 영상 수가 적을 땐 숫자 차이를 너무 믿지 않는다.', '',
          '| 번호 | 제목 | 종류 | 해시태그 | 합계 | 하루 평균 | 일수 | 유튜브 | 인스타 | 스레드 |', '|---|---|---|---|---|---|---|---|---|---|']
    for r in sorted(rows.values(), key=lambda r: -(r['per_day'] or 0)):
        md.append(f"| {r['id']} | {r['title']} | {r['kind']} | {' '.join(r['tags'][:3])} | {r['views']} | {r['per_day'] if r['per_day'] is not None else ''} | "
                  f"{r['days'] or ''} | {r.get('yt', {}).get('views', '')} | {r.get('ig', {}).get('views', '')} | {r.get('th', {}).get('views', '')} |")
    md += ['', '읽기 상태: ' + ', '.join(f"{n} {notes[k] or '정상'}" for k, n in PLAT)]
    return snap, text, '\n'.join(md) + '\n'


def last_snapshot():
    fs = sorted(glob.glob(f'{STATS}/history/*.json'))
    return json.load(open(fs[-1], encoding='utf-8')) if fs else None


def run(state):
    """모으고 저장하고 보고서 글을 돌려준다."""
    jobs, data, notes = collect(state)
    prev = last_snapshot()
    snap, text, md = build(state, jobs, data, notes, prev)
    if prev and prev.get('date') == snap['date']:   # 같은 날 다시 뽑으면 그 전 기록과 비교
        fs = sorted(glob.glob(f'{STATS}/history/*.json'))
        prev = json.load(open(fs[-2], encoding='utf-8')) if len(fs) > 1 else None
        snap, text, md = build(state, jobs, data, notes, prev)
    os.makedirs(f'{STATS}/history', exist_ok=True)
    json.dump(snap, open(f"{STATS}/history/{snap['date']}.json", 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(snap, open(f'{STATS}/latest.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(f'{STATS}/report.md', 'w', encoding='utf-8').write(md)
    return text


SENT = f'{STATS}/sent_week.txt'


def due(now=None):
    """한국 시간 월요일 09시가 지났고 이번 주 보고서를 아직 안 보냈으면 True."""
    now = now or time.time()
    k = time.gmtime(now + KST)
    monday9 = now - (k.tm_wday * 86400 + k.tm_hour * 3600 + k.tm_min * 60 + k.tm_sec) + 9 * 3600
    week = time.strftime('%G-W%V', k)
    sent = open(SENT).read().strip() if os.path.exists(SENT) else ''
    return now >= monday9 and sent != week, week


def send(text, state):
    """결과 창(state.notify, 없으면 1:1)으로 보낸다."""
    tok = os.environ['TELEGRAM_BOT_TOKEN'].strip()
    chat = state.get('notify') or state.get('owner')
    for i in range(0, len(text), 3900):
        data = urllib.parse.urlencode({'chat_id': chat, 'text': text[i:i + 3900], 'disable_web_page_preview': 'true'}).encode()
        urllib.request.urlopen(urllib.request.Request(f'https://api.telegram.org/bot{tok}/sendMessage', data), timeout=60).read()


if __name__ == '__main__':
    # report.yml 이 매일 한 번 부른다: python report.py --send  → 월요일 09시 뒤 이번 주 첫 실행 때만 보냄
    # 바로 보내기: python report.py --send --now   /  글만 보기: python report.py
    import sys
    import socket as _s
    _g = _s.getaddrinfo
    _s.getaddrinfo = lambda h, p, f=0, *a, **k: _g(h, p, _s.AF_INET, *a, **k)   # GitHub 러너 IPv6 막힘
    st = json.load(open('state.json', encoding='utf-8'))
    is_due, week = due()
    if '--send' in sys.argv and not (is_due or '--now' in sys.argv):
        print('not due', week); sys.exit(0)
    text = run(st)
    print(text)
    if '--send' in sys.argv:
        send(text, st)
        if is_due: open(SENT, 'w').write(week + '\n')
