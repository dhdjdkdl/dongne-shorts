"""대본 점검 (2026-12-21 사용자: "주제랑 대본이 좋은지 판단하는 프로세스가 있으면 좋겠다").

두 단계로 본다.
  1) 형식 점검 — 규칙으로 바로 판단할 수 있는 것 (길이, 자막 글자 수, 캡션 형식, 끝 문장, 브랜드명, pick/quiz, 맞춤 장면 수…)
  2) 내용 점검표 — 대본을 쓰지 않은 별도 심사 에이전트(config.json review_model, tools/review_prompt.md)가 채운 JSON "review" (주제가 뻔하지 않은지, 반전·숫자 계산,
     사실 출처, 첫 문장 등). 이 스크립트는 점검표가 빠짐없이 채워졌는지, 통과 기준을 넘는지 확인한다.
     실제 수치·연도·연구를 쓰면 JSON "sources" 에 출처 주소가 있어야 한다.

사용:  python tools/check_script.py jobs/49_*.json            (여러 개 가능)
       python tools/check_script.py --all                   (jobs/ 전부, 요약만)
끝 코드: 하나라도 ❌ 가 있으면 1. ⚠️ 는 경고(통과는 됨).
GitHub Actions(.github/workflows/check.yml)가 jobs/*.json push 때 자동으로 돌리고, ❌ 면 텔레그램 1:1로 알린다.
추가 비용 없음 (파이썬 표준 라이브러리만).
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXED = '일상 속 경제와 운영관리, 동네경제학에서 풀어드려요.'
ENDING = '동네에 숨은 경제, 계속 풀어 드릴게요'
STRICT_FROM = 49            # 점검표(review)·출처(sources)·캡션 끝 질문은 이 번호부터 필수 (43~48은 캡션 질문만 손으로 추가)
CAPTION_Q_FROM = 43
BRANDS = ['맥도날드', '버거킹', '롯데리아', '맘스터치', '스타벅스', '이디야', '메가커피', '빽다방', '투썸', '코스트코', '이마트',
          '홈플러스', '롯데마트', '트레이더스', '다이소', 'GS25', 'CU', '세븐일레븐', '이마트24', '배민', '배달의민족', '쿠팡',
          '요기요', '파리바게뜨', '뚜레쥬르', '교촌', 'BBQ', 'BHC', '토요타', '유니클로', '카카오', '네이버', '올리브영']

# 내용 점검표 — 주제 5개 + 대본 5개. must = 꼭 통과, 나머지는 점수.
TOPIC = {
    '안뻔함': ('친구에게 제목만 물으면 바로 맞히지 못한다 (friend_guess 와 real_answer 가 다르다)', True),
    '반전': ('겉보기 이유와 진짜 원리가 다르다 / 손해처럼 보이는 게 계산된 선택이다', True),
    '안겹침': ('jobs/ 의 기존 대본·지운 대본과 장소·원리가 겹치지 않는다', True),
    '동네가게': ('누구나 가 본 동네 가게·음식 장면에서 출발한다 (조회수 상위 공통점)', False),
    '숫자계산': ('원 단위 숫자로 손해/이익을 계산해 보여 줄 수 있다 (조회수 상위 공통점)', False),
}
SCRIPT = {
    '첫문장': ('첫 문장이 상황 설명이 아니라 새 관점(발견)이다', True),
    '핵심문장': ('끝에 기억할 핵심 문장 하나가 있고 모든 근거가 그 문장으로 이어진다', True),
    '사실출처': ('실제 수치·연도·제도·연구는 출처를 확인해 sources 에 적었고, 가상 수치는 화면에 "예시"', True),
    '단정금지': ('효과를 단정하지 않고 조건을 붙였다 ("~할 수 있어요", "다만 ~")', True),
    '숫자장면': ('맞춤 장면(draw)에서 숫자가 원인 → 결과로 바뀌는 모습이 보인다', False),
}
MIN_SCORE = 8   # 10개 중


def lines_of(s):
    return [l for l in str(s).split('\n')]


def num(jid):
    try: return int(re.match(r'\d+', str(jid)).group())
    except Exception: return 0


def bigrams(s):
    s = re.sub(r'[^가-힣A-Za-z0-9]', '', s)
    return {s[i:i + 2] for i in range(len(s) - 1)}


def other_titles(path):
    out = []
    for f in glob.glob(os.path.join(HERE, 'jobs', '*.json')):
        if os.path.abspath(f) == os.path.abspath(path): continue
        try:
            j = json.load(open(f, encoding='utf-8'))
            out.append((j.get('id', os.path.basename(f)[:2]), ' '.join(j.get('title', []))))
        except Exception: pass
    return out


def all_text(job):
    """화면·말에 나오는 글 전부 (브랜드·숫자 검사용)."""
    t = [' '.join(job.get('title', [])), job.get('caption', '')]
    for s in job.get('segments', []):
        t += [s.get('say', ''), s.get('sub', '')]
        sc = s.get('scene')
        if isinstance(sc, dict): t.append(json.dumps(sc, ensure_ascii=False))
    return '\n'.join(t)


def check(path):
    err, warn = [], []
    try:
        job = json.load(open(path, encoding='utf-8'))
    except Exception as e:
        return [f'JSON 을 읽지 못함: {e}'], [], None
    jid = job.get('id', '')
    n = num(jid)
    strict = n >= STRICT_FROM and n != 60
    for k in ('id', 'slug', 'title', 'caption', 'segments'):
        if not job.get(k): err.append(f'필드 없음: {k}')
    if err: return err, warn, job
    segs = job['segments']

    # ---- 형식
    if len(job['title']) != 2: warn.append(f'title 은 두 줄 질문 (지금 {len(job["title"])}줄)')
    if not str(job['title'][-1]).rstrip().endswith('?'): warn.append('title 끝이 질문(?)이 아님')
    if job.get('series') and any('비밀' in t for t in job['title']): err.append('시리즈 title 에 회차("비밀 N")를 넣지 않는다 (배지가 붙음)')
    if not 12 <= len(segs) <= 14:
        (err if not 11 <= len(segs) <= 15 else warn).append(f'문장 수 {len(segs)}개 (기준 12~14개 = 40~50초)')
    draws = 0
    for i, s in enumerate(segs, 1):
        if not s.get('say'): err.append(f'{i}번 문장 say 없음')
        sub = lines_of(s.get('sub', ''))
        if len(sub) > 2: err.append(f'{i}번 자막 {len(sub)}줄 (최대 2줄)')
        for l in sub:
            if len(l) > 22: err.append(f'{i}번 자막 한 줄 {len(l)}자 (최대 20자): {l}')
            elif len(l) > 20: warn.append(f'{i}번 자막 한 줄 {len(l)}자 (기준 20자): {l}')
        sc = s.get('scene')
        if i == 1 and sc == 'same': err.append('첫 장면이 "same"')
        if isinstance(sc, dict) and sc.get('type') == 'draw':
            draws += 1
            for e in sc.get('elements', []):
                y = e.get('y')
                if e.get('t') in ('label', 'text') and isinstance(y, (int, float)) and 1000 <= y <= 1220:
                    warn.append(f'{i}번 draw 글자가 자막 자리(y 1000~1220)에 있음: {e.get("text", "")[:20]}')
    if draws == 0: err.append('맞춤 장면(draw) 없음 (영상마다 1~3개)')
    elif draws > 3: warn.append(f'맞춤 장면 {draws}개 (권장 1~3개)')
    if ENDING not in segs[-1].get('say', ''): err.append(f'마지막 문장이 "{ENDING}." 이 아님')
    first = segs[0].get('say', '')
    if re.match(r'\s*(요즘|오늘은|여러분|안녕)', first): warn.append(f'첫 문장이 상황 설명/인사로 시작: {first[:30]}')

    # ---- 캡션
    cap = job['caption']
    cl = [l.strip() for l in cap.splitlines() if l.strip()]
    tags = [w for w in cap.split() if w.startswith('#')]
    if FIXED not in cap: err.append(f'캡션에 고정 문구 없음: {FIXED}')
    if not tags or tags[0] != '#동네경제학': err.append('캡션 해시태그 맨 앞이 #동네경제학 이 아님')
    if len(tags) > 5: err.append(f'해시태그 {len(tags)}개 (인스타 5개 제한)')
    s = job.get('series')
    if s and (not cl or cl[0] != f"{s['name']}의 비밀 {s['ep']}"): err.append(f"시리즈 캡션 첫 줄은 \"{s['name']}의 비밀 {s['ep']}\"")
    # 캡션 끝 질문 (2026-12-21 사용자): 고정 문구 다음 줄에 구체적인 질문 한 줄, 그 뒤 해시태그
    body = [l for l in cl if not l.startswith('#')]
    if n >= CAPTION_Q_FROM and n != 60:
        if not (len(body) >= 2 and body[-2] == FIXED and body[-1].endswith('?')):
            err.append('캡션 끝 질문 없음: 고정 문구 다음 줄에 댓글을 부르는 구체적인 질문 한 줄(?로 끝) → 그다음 해시태그')
        elif len(body[-1]) > 45: warn.append(f'캡션 끝 질문이 김 ({len(body[-1])}자, 45자 안쪽 권장)')

    # ---- pick / quiz
    p = job.get('pick')
    if not (isinstance(p, dict) and p.get('q') and p.get('a') and p.get('b')): err.append('pick {q,a,b} 없음')
    elif re.search(r'본 적|해 봤|있나요', p['q']): err.append('pick 은 "내가 사장이라면?" 형식 (경험 묻기 금지)')
    q = job.get('quiz')
    if not (isinstance(q, dict) and q.get('q') and isinstance(q.get('options'), list)): err.append('quiz {q,options,answer} 없음')
    elif not (2 <= len(q['options']) <= 4 and isinstance(q.get('answer'), int) and 1 <= q['answer'] <= len(q['options'])):
        err.append('quiz options 2~4개, answer 는 1부터 센 정답 번호')

    # ---- 브랜드명 (시리즈가 아니면 금지, 시리즈면 그 기업만)
    text = all_text(job)
    for b in BRANDS:
        if b in text and not (s and b == s['name']):
            if re.search(r'(?<![A-Za-z가-힣])' + re.escape(b) + r'(?![A-Za-z])', text):
                (err if not s else warn).append(f'브랜드명 "{b}" (시리즈 기업 외 브랜드명은 쓰지 않음)')

    # ---- 숫자·출처
    money = re.search(r'\d[\d,]*\s*(원|만 원|천 원)|[일이삼사오육칠팔구십백천만]+\s*원', text)
    if money and '예시' not in text and not job.get('sources'):
        warn.append('원 단위 숫자가 있는데 "예시" 표시도 sources 도 없음 (가상 수치면 화면에 "예시")')
    facty = re.search(r'(19|20)\d\d\s*(년|회계연도)|\d+(\.\d+)?\s*%|억 달러|조 원|연구|조사|통계', text)
    src = job.get('sources')
    if strict:
        if facty and not src: err.append(f'실제 수치·연도·연구("{facty.group()}")가 있는데 sources 없음 → [{{"claim":"…","url":"https://…"}}]')
        if src:
            if not isinstance(src, list) or not all(isinstance(x, dict) and str(x.get('url', '')).startswith('http') for x in src):
                err.append('sources 는 [{"claim": "무슨 사실", "url": "https://…"}] 목록')

    # ---- 겹침 (제목 글자 겹침이 크면 경고)
    me = bigrams(' '.join(job['title']))
    for oid, ot in other_titles(path):
        o = bigrams(ot)
        if me and o and len(me & o) / len(me | o) >= 0.45:
            warn.append(f'{oid}번 "{ot}" 와 제목이 비슷함')

    # ---- 내용 점검표
    score = None
    if strict:
        r = job.get('review')
        n_err0 = len(err)
        if not isinstance(r, dict):
            err.append('점검표 "review" 없음 (JOB_FORMAT.md "대본 점검")')
        else:
            if not r.get('by'):
                err.append('review.by 없음 — 점검표는 대본을 쓰지 않은 별도 심사 에이전트가 채운다 (tools/review_prompt.md)')
            if not r.get('friend_guess') or not r.get('real_answer'):
                err.append('review.friend_guess(친구가 제목만 듣고 할 대답)·real_answer(영상의 진짜 답) 필요')
            else:
                a, b = bigrams(r['friend_guess']), bigrams(r['real_answer'])
                if a and b and len(a & b) / len(a | b) >= 0.5:
                    err.append('friend_guess 와 real_answer 가 거의 같음 → 뻔한 주제 (주제 바꾸기)')
            score, missing = 0, []
            for group, items in (('topic', TOPIC), ('script', SCRIPT)):
                g = r.get(group) or {}
                for k, (desc, must) in items.items():
                    v = g.get(k)
                    ok = v.get('ok') if isinstance(v, dict) else v
                    why = v.get('why', '') if isinstance(v, dict) else ''
                    if ok is None: missing.append(f'{group}.{k}'); continue
                    if ok is True: score += 1
                    elif must: err.append(f'점검표 {k} 불통과 — {desc}' + (f' ({why})' if why else ''))
                    if isinstance(v, dict) and ok is True and not why: warn.append(f'점검표 {k}: 근거(why) 한 줄 없음')
            if missing: err.append('점검표 빈 칸: ' + ', '.join(missing))
            elif score < MIN_SCORE: err.append(f'점검표 {score}/10 (통과 {MIN_SCORE} 이상)')
            # 고쳐 쓰기 2번 뒤(3번째 심사)에도 미달이면 막지 않고 경고로만 (사용자에게 "심사 미달" 보고)
            if r.get('round', 1) >= 3:
                late = [e for e in err[n_err0:] if e.startswith('점검표 ') and '빈 칸' not in e]
                for e in late: err.remove(e); warn.append('심사 미달로 올림: ' + e)
    return err, warn, score


def main(argv):
    paths = argv
    if not paths or paths == ['--all']:
        paths = sorted(glob.glob(os.path.join(HERE, 'jobs', '*.json')))
    bad = 0
    report = []
    for p in paths:
        if not p.endswith('.json'): continue
        err, warn, score = check(p)
        name = os.path.basename(p)
        head = ('❌ ' if err else '✅ ') + name + (f' (점검표 {score}/10)' if isinstance(score, int) else '')
        report.append(head)
        report += [f'  ❌ {e}' for e in err] + [f'  ⚠️ {w}' for w in warn]
        bad += bool(err)
    print('\n'.join(report))
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8').write('```\n' + '\n'.join(report) + '\n```\n')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
