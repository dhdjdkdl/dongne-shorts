"""동네경제학 텔레그램 봇 (GitHub Actions에서 10분마다 + 대본이 올라올 때마다 실행).

하는 일:
  1) 텔레그램 새 메시지 처리: 사진 저장, 명령어(/상태 /다시 /사진초기화 /도움말)
  2) 새 대본(jobs/*.json)이 올라오면 바로 알리면서 ChatGPT 사진 프롬프트를 보냄
     ("7번 할래" / /시작 07 은 프롬프트 다시 받기)
  3) 사진이 다 모인 대본을 렌더링해 두고(업로드 대기열), 매일 한국시간 12:00·21:00에 한 편씩
     결과 창으로 영상·캡션·커버를 보내면서 유튜브·인스타·스레드에 올림 (2026-12-13 사용자 결정)
상태는 state.json 에 저장되고, 워크플로가 저장소에 커밋한다.
창 두 개: 1:1 대화 = 사진 프롬프트·사진 받기·명령어·주제 예고, 결과 창(주인이 만든 채널/그룹에 봇을 넣으면 state.notify) = 완성 영상·캡션·커버·실패·업로드 알림.

비밀 설정(GitHub Secrets): TELEGRAM_BOT_TOKEN, GEMINI_API_KEY
처음 /start 를 보낸 사람이 주인이 되고, 그 뒤로는 주인 메시지만 받는다.
"""
import socket as _socket
_orig_gai = _socket.getaddrinfo
def _gai4(host, port, family=0, *a, **k):  # GitHub 서버에서 IPv6가 막혀 있어서 IPv4만 쓴다
    return _orig_gai(host, port, _socket.AF_INET, *a, **k)
_socket.getaddrinfo = _gai4
import calendar, glob, json, os, re, shutil, subprocess, sys, time, urllib.parse, urllib.request, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
TOKEN = os.environ['TELEGRAM_BOT_TOKEN'].strip()
API = f'https://api.telegram.org/bot{TOKEN}'
STATE_PATH = 'state.json'
TIME_BUDGET = 340 * 60  # 한 번 실행에 쓰는 최대 시간(초) — 워크플로 제한 350분 안
LISTEN = 320 * 60       # 깨어 있는 최대 시간. 다 쓰면 스스로 다음 실행을 불러 이어서 깨어 있음
IDLE_KEEP = 3 * 3600    # 할 일이 없어도 마지막 메시지 뒤 3시간은 깨어 있음 (/다시 등 바로 응답)
# GitHub 예약 실행(cron)은 몇 시간씩 밀리기 때문에, 할 일이 있는 동안은 봇이 계속 깨어서
# 텔레그램을 실시간으로 듣는다. 사진이 오면 바로 받고, 다 모이면 바로 렌더링한다.
START = time.time()

HELP = ('📌 사용법\n'
        '1) Claude가 대본을 올리면 사진 프롬프트를 바로 보내드려요. 다시 받으려면 "7번 할래" 또는 /시작 07\n'
        '2) ChatGPT로 뽑은 사진을 여기로 보내주세요. 설명에 번호(예: 07)를 적으면 확실해요.\n'
        '   번호가 없으면 사진을 기다리는 가장 오래된 대본에 들어가요. 순서대로 1번, 2번 사진이 돼요.\n'
        '3) 사진이 다 모이면 영상을 만들어 두고, 매일 낮 12:00·저녁 7:30에 한 편씩 순서대로 올려요.\n\n'
        '명령어\n'
        '/상태 - 대본별 진행 상황\n'
        '/시작 07 - 07번 사진 프롬프트 다시 받기\n'
        '/다시 07 - 07번 다시 만들기 (목소리는 재사용)\n'
        '/사진초기화 07 - 07번 사진 지우고 다시 받기\n'
        '/보고서 - 조회수 보고서 바로 받기 (매주 월요일 아침엔 저절로 와요)\n'
        '/퀴즈 - 유튜브 커뮤니티 퀴즈 글 하나 바로 받기 (매주 월요일 9시엔 저절로 와요)\n'
        '/유튜브열쇠 - 유튜브 업로드·댓글 열쇠 다시 받기\n'
        '/도움말 - 이 안내')


# ---------------------------------------------------------------- 텔레그램
def tg(method, http_timeout=60, **params):
    data = urllib.parse.urlencode({k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}).encode()
    with urllib.request.urlopen(urllib.request.Request(f'{API}/{method}', data), timeout=http_timeout) as r:
        res = json.load(r)
    if not res.get('ok'): raise RuntimeError(res)
    return res['result']


def tg_file(method, field, path, http_timeout=300, **params):
    boundary = uuid.uuid4().hex; body = b''
    for k, v in params.items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    name = os.path.basename(path).encode('utf-8').decode('latin-1', 'ignore') or 'file'
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
             f'Content-Type: application/octet-stream\r\n\r\n').encode('latin-1', 'ignore')
    body += open(path, 'rb').read() + f'\r\n--{boundary}--\r\n'.encode()
    req = urllib.request.Request(f'{API}/{method}', body, {'Content-Type': f'multipart/form-data; boundary={boundary}'})
    with urllib.request.urlopen(req, timeout=http_timeout) as r:
        return json.load(r)


def out_chat(state):
    """결과 창(완성 영상·업로드 알림). 따로 연결한 채널/그룹이 없으면 1:1 대화로."""
    return state.get('notify') or state.get('owner')


def post(state, text):
    """결과 창으로 보내기."""
    say(state, text, chat=out_chat(state))


def say(state, text, chat=None):
    chat = chat or state.get('owner')
    if chat:
        chunks, cur = [], ''
        for para in text.split('\n\n'):   # 긴 글은 문단 사이에서 나눠 보낸다 (프롬프트가 중간에 잘리지 않게)
            while len(para) > 3900:
                if cur: chunks.append(cur); cur = ''
                chunks.append(para[:3900]); para = para[3900:]
            if cur and len(cur) + 2 + len(para) > 3900:
                chunks.append(cur); cur = para
            else:
                cur = cur + '\n\n' + para if cur else para
        if cur: chunks.append(cur)
        for c in chunks:
            tg('sendMessage', chat_id=chat, text=c)


def download(file_id, dest):
    info = tg('getFile', file_id=file_id)
    url = f'https://api.telegram.org/file/bot{TOKEN}/{info["file_path"]}'
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, 'wb') as f:
        shutil.copyfileobj(r, f)


# ---------------------------------------------------------------- 대본
def load_jobs():
    jobs = {}
    for jf in sorted(glob.glob('jobs/*.json')):
        try:
            j = json.load(open(jf, encoding='utf-8-sig'))
        except Exception as e:
            jobs[os.path.basename(jf)] = {'error': str(e), 'file': jf}; continue
        jid = str(j['id'])
        need = []
        for s in j['segments']:
            sc = s.get('scene')
            if isinstance(sc, dict) and sc.get('img') and sc['img'] not in need: need.append(sc['img'])
            if isinstance(sc, dict) and sc.get('type') == 'draw':
                for e in sc.get('elements', []):
                    if e.get('t') == 'img' and e.get('src') and e['src'] not in need: need.append(e['src'])
        jobs[jid] = {'file': jf, 'title': ' '.join(j.get('title', [])), 'need': need, 'caption': j.get('caption', ''),
                     'slug': j.get('slug', 'video')}
    return jobs


def have(jid, need):
    return [n for n in need if os.path.exists(os.path.join('images', jid, n))]


def label(jid, info):
    return f"{jid} {info.get('title', '')}".strip()


# ---------------------------------------------------------------- 메시지 처리
_SEEN_ME = []


def handle_updates(state, jobs, poll=0):
    ups = tg('getUpdates', http_timeout=poll + 20, offset=state.get('offset', 0), timeout=poll,
             allowed_updates=['message', 'channel_post', 'my_chat_member'])
    if not _SEEN_ME:
        _SEEN_ME.append(1)
        me = tg('getMe'); wh = tg('getWebhookInfo')
        print(f"bot=@{me.get('username')} updates={len(ups)} webhook={'yes' if wh.get('url') else 'no'} pending={wh.get('pending_update_count')}")
    for u in ups:
        state['offset'] = u['update_id'] + 1
        state['last_msg'] = time.time()
        try:   # 한 메시지 처리에서 오류가 나도 같이 온 나머지 메시지(예: 앨범의 다음 사진)는 계속 처리
            handle_one(state, jobs, u)
        except Exception as e:
            print('update error', u.get('update_id'), repr(e)[:300])
            m = u.get('message') or {}
            if m.get('photo') or m.get('document'):
                try: say(state, '⚠️ 사진 한 장을 받다가 오류가 났어요. 그 사진만 다시 보내주세요. (/상태 로 몇 장 받았는지 볼 수 있어요)')
                except Exception: pass


def is_image(m):
    if m.get('photo'): return True
    d = m.get('document') or {}
    return d.get('mime_type', '').startswith('image/') or \
        os.path.splitext(d.get('file_name', ''))[1].lower() in ('.png', '.jpg', '.jpeg', '.webp')


def handle_one(state, jobs, u):
    if u.get('my_chat_member') or u.get('channel_post'):
        on_other_chat(state, u); return
    m = u.get('message') or {}
    chat = m.get('chat', {}).get('id'); text = (m.get('text') or m.get('caption') or '').strip()
    if not state.get('owner'):
        if text.startswith('/start'):
            state['owner'] = chat
            say(state, '안녕하세요! 동네경제학 제작봇이에요. 이제 이 대화로만 움직여요.\n\n' + HELP)
        return
    if chat != state['owner']:
        if m.get('chat', {}).get('type') in ('group', 'supergroup'): on_other_chat(state, u)
        return
    if is_image(m):
        on_photo(state, jobs, m, text)
    elif m.get('document'):
        say(state, '파일을 받았는데 사진(png·jpg)이 아니라서 못 썼어요. 사진으로 다시 보내주세요.')
    elif text.startswith('/'):
        on_command(state, jobs, text)
    elif 'localhost' in text and 'code=' in text:
        yt_auth_finish(state, text)
    elif text and on_proposal_answer(state, text):
        pass
    elif text and '빼' in text:
        on_skip(state, text)
    elif text and on_title_pick(state, text):
        pass
    elif text:
        jid = num_job(jobs, text)
        if jid: start_job(state, jobs, jid)
        else: say(state, '번호를 알려주세요. 예: "7번 할래" 또는 /시작 07\n(/상태 로 저장된 대본을 볼 수 있어요)')


def on_other_chat(state, u):
    """주인이 만든 채널/그룹에 봇을 넣으면 그곳을 결과 창(완성 영상·업로드 알림)으로 쓴다.
    주인이 그 채널/그룹의 관리자인지 텔레그램에 물어보고 맞을 때만 연결한다 (남이 봇을 넣어도 무시)."""
    if not state.get('owner'): return
    cm = u.get('my_chat_member') or {}
    m = u.get('channel_post') or u.get('message') or {}
    chat = (cm.get('chat') or m.get('chat') or {}).get('id')
    if not chat or chat == state['owner']: return
    if cm and cm.get('new_chat_member', {}).get('status') in ('left', 'kicked'):
        if state.get('notify') == chat:
            state.pop('notify', None)
            say(state, '결과 창에서 봇이 빠져서, 완성 영상·업로드 알림을 다시 이 대화로 보낼게요.')
        return
    if state.get('notify') == chat: return
    try:
        if tg('getChatMember', chat_id=chat, user_id=state['owner']).get('status') not in ('creator', 'administrator'): return
        state['notify'] = chat
        say(state, '✅ 결과 창이 연결됐어요! 여기에는 이제 완성 영상·캡션·커버와 유튜브·인스타·스레드 업로드 알림이 올라와요.\n'
                   '사진 프롬프트·사진 받기·주제 예고는 지금처럼 봇과의 1:1 대화에서 해요.', chat=chat)
        say(state, '✅ 결과 창을 연결했어요. 이제 이 대화에는 사진 프롬프트와 사진 받기, 주제 예고만 와요.\n'
                   '완성 영상과 업로드 알림은 새로 만든 결과 창으로 가요.')
    except Exception as e:
        print('notify chat setup failed', repr(e)[:300])


def on_skip(state, text):
    """주제 예고(notice)에 "28 빼줘" / "빼줘" 라고 답하면 기록만 해 둔다. 새벽 대본 작업(Claude)이 state.json 의 skip_requests 를 읽고 다른 주제로 바꾼다."""
    nums = [n.zfill(2) for n in re.findall(r'\d+', text)]
    state.setdefault('skip_requests', []).append({'at': time.time(), 'nums': nums or ['all'], 'text': text[:200]})
    which = ', '.join(nums) + '번은' if nums else '예고한 두 편 모두'
    say(state, f'알겠어요. {which} 새벽에 다른 주제로 바꿔서 쓸게요.')


TITLE_PICK = re.compile(r'(\d{1,2})\s*번?\s*([a-cA-C])(?![a-zA-Z])')
TITLE_ONLY = re.compile(r'^\s*[a-cA-C](\s*[,/ ]\s*[a-cA-C])*\s*$')


def on_title_pick(state, text):
    """주제 예고의 제목 후보(A/B/C)에 "43b 44a" / "b, a"(예고 순서대로) 라고 답하면 기록만 해 둔다.
    새벽 대본 작업(Claude)이 state.json 의 title_picks 를 읽고 그 제목으로 쓴다. 예고 뒤 6시간 안에만."""
    if time.time() - state.get('notice_at', 0) > 6 * 3600: return False
    picks = [(n.zfill(2), c.upper()) for n, c in TITLE_PICK.findall(text)]
    if not picks and TITLE_ONLY.match(text): picks = [(f'#{i + 1}', c.upper()) for i, c in enumerate(re.findall(r'[a-cA-C]', text))]
    if not picks: return False
    state.setdefault('title_picks', []).append({'at': time.time(), 'picks': picks, 'text': text[:200]})
    which = ', '.join((f'{n}번 {c}' if not n.startswith('#') else f'{n[1:]}번째 편 {c}') for n, c in picks)
    say(state, f'알겠어요. {which} 제목으로 새벽에 쓸게요.')
    return True


PROPOSAL = 'jobs/proposal.txt'
YES = re.compile(r'좋아|좋네|좋습|ㅇㅇ|ㅇㅋ|오케이|\bok|동의|ㄱㄱ|고고|예스|\byes|아니|싫어|ㄴㄴ|안\s*해|하지\s*마|\bno\b|^\s*(네|응|그래|ㅇ)\s*[.!~]*\s*$', re.I)


def proposal(state):
    """Claude(매주 월요일 제안 작업)가 jobs/proposal.txt 를 올리면 1:1 대화로 보내고 답을 기다린다."""
    if not os.path.exists(PROPOSAL) or not state.get('owner'): return
    txt = open(PROPOSAL, encoding='utf-8').read().strip()
    os.remove(PROPOSAL)
    if txt:
        say(state, txt)
        state['proposal'] = {'at': time.time(), 'sent': time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 9 * 3600))}


def on_proposal_answer(state, text):
    """제안에 대한 답("좋아" / "1,3 좋아" / "2번 빼고 좋아" / "아니")을 그대로 기록한다.
    해석과 반영은 밤 11:59 주제 예고 작업(Claude)이 한다. 제안 뒤 3일 안, 아직 답이 없을 때만."""
    p = state.get('proposal') or {}
    if not p or p.get('answer') or time.time() - p.get('at', 0) > 3 * 86400: return False
    if not YES.search(text): return False
    p['answer'] = {'at': time.time(), 'text': text[:300]}
    state['proposal'] = p
    no = re.search(r'아니|싫어|ㄴㄴ|안\s*해|하지\s*마|\bno\b', text, re.I) and not re.search(r'\d', text)
    say(state, '알겠어요. 제안은 반영하지 않고 지금 계획대로 갈게요.' if no else
               '알겠어요! 오늘 밤 11:59 주제 예고 때 반영해서 보여 드릴게요. (바꾸고 싶으면 다시 말해 주세요)')
    return True


def num_job(jobs, text):
    m = re.search(r'\d+', text or '')
    if m:
        jid = m.group(0).zfill(2)
        if jid in jobs and 'need' in jobs[jid]: return jid
    return None


def prompt_text(jid, compact=False):
    """jobs/<번호>_프롬프트.txt 글. compact 면 ✅ 확인·↻ 틀리면 줄을 빼서 짧게."""
    pf = sorted(glob.glob(f'jobs/{jid}_프롬프트*.txt') + glob.glob(f'jobs/{jid}_prompt*.txt'))
    if not pf: return ''
    t = open(pf[0], encoding='utf-8').read().strip()
    if compact: t = '\n'.join(l for l in t.splitlines() if not l.startswith(('✅', '↻')))
    return t


def start_job(state, jobs, jid, new=False, quiet=False):
    """대본 하나 시작. 안내 + 프롬프트를 메시지 하나로 보낸다. quiet 면 보내지 않고 (번호, 사진 수)를 돌려줌(announce 가 묶어 보냄)."""
    info = jobs[jid]; js = state['jobs'].setdefault(jid, {})
    if js.get('status') in ('ready', 'done'):
        say(state, f'{label(jid, info)}: 이미 {"완성됐어요" if js["status"] == "done" else "만드는 중이에요"}. 다시 만들려면 /다시 {jid}'); return None
    if len(have(jid, info['need'])) == len(info['need']):
        js['status'] = 'ready'; say(state, f'{"🆕" if new else "▶️"} {label(jid, info)}: 사진이 필요 없어서 바로 만들게요.'); return None
    js['status'] = 'waiting'; js['since'] = time.time()
    k = len(info['need']) - len(have(jid, info['need']))
    if quiet: return (jid, k)
    send_prompts(state, jobs, [(jid, k)], new)
    return None


def send_prompts(state, jobs, items, new=True):
    """사진 프롬프트를 한 메시지로: 통째로 복사해서 ChatGPT에 한 번에 붙여 넣을 수 있게.
    텔레그램 한도(4096자)를 넘으면 ✅·↻ 줄을 빼고, 그래도 넘으면 대본별로 나눠 보낸다."""
    def build(group, compact):
        total = sum(k for _, k in group)
        if len(group) == 1:
            jid, k = group[0]
            head = f'🆕 {label(jid, jobs[jid])} 대본이 올라왔어요!' if new else f'▶️ {label(jid, jobs[jid])}'
            order = f'사진 {k}장'; gpt_order = '1번부터'
        else:
            head = f'🆕 대본 {len(group)}편이 올라왔어요! ({", ".join(j for j, _ in group)})'
            order = ' → '.join(f'{j}번 {k}장' for j, k in group)
            gpt_order = ' → '.join(f'[{j}]의 1~{k}번' for j, k in group)
        body = '\n\n'.join(prompt_text(j, compact) for j, _ in group)
        return (f'{head}\n아래 글을 통째로 복사해서 ChatGPT에 한 번에 붙여 넣으세요.\n\n'
                f'[ChatGPT에게] 아래 사진 {total}장을 {gpt_order} 순서로, 한 장씩 따로 만들어 줘. 여러 장을 한 이미지에 합치지 말 것.\n\n'
                f'{body}\n\n'
                f'📮 다 뽑으면 이 봇에게 {order} 순서로 보내 주세요.'
                + ('\n(✅ 확인·↻ 틀리면 줄은 /시작 <번호> 로 다시 받을 수 있어요)' if compact else ''))
    for compact in (False, True):
        msg = build(items, compact)
        if len(msg) <= 3900:
            say(state, msg); return
    if len(items) > 1:
        for it in items: send_prompts(state, jobs, [it], new)
    else:
        say(state, build(items, True))   # 한 편도 너무 길면 say 가 문단 사이에서 나눠 보냄


def target_job(state, jobs, text):
    m = re.search(r'\d+', text or '')
    if m:
        jid = m.group(0).zfill(2)
        if jid in jobs: return jid
    for jid, info in jobs.items():
        if 'need' in info and state['jobs'].get(jid, {}).get('status') == 'waiting' and len(have(jid, info['need'])) < len(info['need']):
            return jid
    return None


def on_photo(state, jobs, m, text):
    # 앨범(여러 장 한 번에)으로 보내면 설명은 첫 장에만 붙는다 → 같은 앨범의 나머지 사진도 그 번호로
    gid = m.get('media_group_id'); groups = state.setdefault('media_groups', {})
    inherited = bool(gid and not re.search(r'\d', text or '') and gid in groups)
    if inherited: text = groups[gid]['jid']
    jid = target_job(state, jobs, text)
    if inherited and jid in jobs and 'need' in jobs[jid] and len(have(jid, jobs[jid]['need'])) >= len(jobs[jid]['need']):
        jid = target_job(state, jobs, '') or jid   # 두 편 사진을 한 앨범으로 보내면, 앞 편이 다 차면 다음 기다리는 편으로
    if gid and jid:
        groups[gid] = {'jid': jid, 'at': time.time()}
        for k in [k for k, v in groups.items() if time.time() - v.get('at', 0) > 86400]: groups.pop(k)
    if jid and state['jobs'].get(jid, {}).get('status') in (None, 'saved'):
        state['jobs'].setdefault(jid, {})['status'] = 'waiting'
    if not jid:
        say(state, '시작한 대본이 없어요. 먼저 "7번 할래"처럼 보내거나, 사진 설명에 번호(예: 07)를 적어주세요.'); return
    info = jobs[jid]; got = have(jid, info['need'])
    missing = [n for n in info['need'] if n not in got]
    if not missing:
        say(state, f'{label(jid, info)}: 사진이 이미 다 있어요. 바꾸려면 /사진초기화 {jid} 후 다시 보내주세요.'); return
    fid = m['photo'][-1]['file_id'] if m.get('photo') else m['document']['file_id']
    dest = os.path.join('images', jid, missing[0])
    for i in range(3):   # 텔레그램 일시 오류(502 등)로 사진이 사라지지 않게 세 번까지 다시 받기
        try:
            download(fid, dest); break
        except Exception as e:
            print('download retry', i, repr(e)[:200])
            if os.path.exists(dest): os.remove(dest)
            if i == 2: raise
            time.sleep(3 * (i + 1))
    n = len(got) + 1
    if n < len(info['need']):
        say(state, f'{label(jid, info)}: 사진 {n}/{len(info["need"])}장 받았어요. {len(info["need"]) - n}장 더 보내주세요.')
    else:
        state['jobs'].setdefault(jid, {})['status'] = 'ready'
        note = fix_order(jid, info)
        say(state, f'{label(jid, info)}: 사진 {n}장 다 받았어요! 지금 만들기 시작해요. (5~10분)' + (f'\n{note}' if note else ''))


# ---------------------------------------------------------------- 사진 순서 자동 맞추기 (Gemini 무료 키, 사진 읽기만)
VISION_MODELS = ['gemini-flash-latest', 'gemini-flash-lite-latest']


def prompt_sections(jid):
    """jobs/<번호>_프롬프트.txt 의 '──── N번 (설명) ────' 구역을 순서대로 [설명+프롬프트 글] 로."""
    pf = sorted(glob.glob(f'jobs/{jid}_프롬프트*.txt') + glob.glob(f'jobs/{jid}_prompt*.txt'))
    if not pf: return []
    parts = re.split(r'^─+\s*\d+번\s*', open(pf[0], encoding='utf-8').read(), flags=re.M)[1:]
    out = []
    for p in parts:
        p = re.sub(r'─+', '', p)
        p = '\n'.join(l for l in p.splitlines() if not l.startswith(('✅', '↻'))).strip()
        out.append(p[:1500])
    return out


def _small_jpeg(path):
    import base64, io
    from PIL import Image
    im = Image.open(path).convert('RGB'); im.thumbnail((640, 640))
    b = io.BytesIO(); im.save(b, 'JPEG', quality=80)
    return base64.b64encode(b.getvalue()).decode()


def _vision_models(key):
    try:
        with urllib.request.urlopen(f'https://generativelanguage.googleapis.com/v1beta/models?key={key}&pageSize=200', timeout=30) as r:
            names = [m['name'].split('/')[-1] for m in json.load(r).get('models', [])
                     if 'generateContent' in m.get('supportedGenerationMethods', [])]
        extra = [n for n in names if 'flash' in n and not re.search(r'tts|image|audio|live|embed|thinking', n)]
    except Exception as e:
        print('model list failed', repr(e)[:200]); extra = []
    return VISION_MODELS + [n for n in sorted(extra, reverse=True) if n not in VISION_MODELS][:4]


def ask_order(key, imgs, descs):
    """사진 k장과 설명 k개를 보여 주고, 사진마다 맞는 설명 번호를 받는다. 확실한 순열일 때만 돌려줌."""
    k = len(imgs)
    parts = [{'text': f'아래는 사진 프롬프트 {k}개예요.\n\n' +
              '\n\n'.join(f'[설명 {i + 1}]\n{d}' for i, d in enumerate(descs)) +
              f'\n\n이어서 사진 {k}장이 순서대로 나와요. 사진마다 가장 잘 맞는 설명 번호를 골라 주세요. '
              f'모든 사진은 서로 다른 설명에 하나씩 맞아요. 잘 모르겠으면 confident 를 false 로.'}]
    for i, path in enumerate(imgs):
        parts += [{'text': f'[사진 {i + 1}]'}, {'inlineData': {'mimeType': 'image/jpeg', 'data': _small_jpeg(path)}}]
    body = {'contents': [{'parts': parts}],
            'generationConfig': {'temperature': 0, 'responseMimeType': 'application/json',
                                 'responseSchema': {'type': 'OBJECT', 'properties': {
                                     'match': {'type': 'ARRAY', 'items': {'type': 'INTEGER'}},
                                     'confident': {'type': 'BOOLEAN'}}, 'required': ['match', 'confident']}}}
    for model in _vision_models(key):
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}'
        try:
            req = urllib.request.Request(url, json.dumps(body).encode(), {'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.load(r)
            ans = json.loads(data['candidates'][0]['content']['parts'][0]['text'])
            match = [int(x) - 1 for x in ans.get('match', [])]
            print('photo order', model, ans)
            if ans.get('confident') and sorted(match) == list(range(k)): return match
            return None
        except Exception as e:
            print('vision failed', model, repr(e)[:200])
    return None


def fix_order(jid, info):
    """사진이 다 모이면 프롬프트 설명과 맞춰 보고, 순서가 바뀌었으면 파일 자리를 바꾼다. 실패하면 보낸 순서 그대로."""
    try:
        key = (os.environ.get('GEMINI_API_KEY') or '').strip(); need = info['need']
        descs = prompt_sections(jid)
        if not key or len(need) < 2 or len(descs) != len(need): return ''
        paths = [os.path.join('images', jid, n) for n in need]
        match = ask_order(key, paths, descs)
        if not match or match == list(range(len(need))): return ''
        tmp = [p + '.swap' for p in paths]
        for p, t in zip(paths, tmp): os.rename(p, t)
        for i, t in enumerate(tmp): os.rename(t, paths[match[i]])   # 받은 i번째 사진 → 맞는 설명 자리
        got = ', '.join(f'{i + 1}번째로 보낸 사진 → {m + 1}번 자리' for i, m in enumerate(match) if i != m)
        return f'🔀 사진 순서가 바뀐 것 같아서 바로잡았어요 ({got}). 틀렸으면 /사진초기화 {jid} 후 다시 보내주세요.'
    except Exception as e:
        print('fix_order failed', repr(e)[:300]); return ''


def on_command(state, jobs, text):
    cmd = text.split()[0].split('@')[0]; arg = text[len(cmd):].strip()
    if cmd in ('/도움말', '/help', '/start'):
        say(state, HELP)
    elif cmd in ('/상태', '/status', '/목록', '/list'):
        lines = []
        names = {'saved': '저장됨 (시작 전)', 'waiting': '사진 기다리는 중', 'ready': '만들 차례', 'held': '사진 저장됨 (영상 보류)', 'done': '완성', 'failed': '실패'}
        for jid, info in jobs.items():
            if 'need' not in info: lines.append(f'⚠️ {jid}: 대본 오류'); continue
            st = state['jobs'].get(jid, {}).get('status', 'new')
            extra = f' (사진 {len(have(jid, info["need"]))}/{len(info["need"])})' if st == 'waiting' else ''
            lines.append(f'• {label(jid, info)}: {names.get(st, "새 대본")}{extra}')
        q = state.get('publish_queue', [])
        if q: lines.append(f'\n⏰ 업로드 대기 (매일 {SLOTS_TEXT} 한 편씩)\n' + '\n'.join(f'• {label(j, jobs[j])}: {when_text(state, j)}' for j in q if j in jobs))
        say(state, '\n'.join(lines) or '아직 대본이 없어요.')
    elif cmd in ('/시작', '/start_job', '/go'):
        jid = num_job(jobs, arg)
        if not jid: say(state, '예: /시작 07'); return
        start_job(state, jobs, jid)
    elif cmd in ('/다시', '/redo'):
        jid = (re.search(r'\d+', arg) or [None])[0]
        jid = jid.zfill(2) if jid else None
        if not jid or jid not in jobs: say(state, '예: /다시 07'); return
        state['jobs'].setdefault(jid, {})['status'] = 'ready' if len(have(jid, jobs[jid]['need'])) == len(jobs[jid]['need']) else 'waiting'
        say(state, f'{label(jid, jobs[jid])}: 다시 만들게요.')
    elif cmd in ('/유튜브열쇠', '/ytkey'):
        import youtube
        if not (os.environ.get('YT_CLIENT_ID') and os.environ.get('YT_CLIENT_SECRET')):
            say(state, '유튜브 YT_CLIENT_ID/YT_CLIENT_SECRET 비밀이 없어요.'); return
        say(state, '🔑 유튜브 열쇠 다시 받기 (업로드 + 댓글 권한)\n'
                   '1) 아래 링크를 열고 동네경제학 채널 계정(dragmonbur2)으로 로그인\n'
                   '2) "확인되지 않은 앱" 화면이 나오면 고급 → 이동, 권한 모두 허용\n'
                   '3) 마지막에 "사이트에 연결할 수 없음" 화면이 나오면 정상이에요. 그 화면의 주소창 주소(http://localhost/?code=… 로 시작)를 통째로 복사해서 이 대화에 보내 주세요. (10분 안에)\n\n'
                   + youtube.auth_url())
    elif cmd in ('/보고서', '/report', '/조회수'):
        say(state, '조회수를 모으는 중이에요. 결과 창으로 보내드릴게요. (1분쯤)')
        weekly_report(state)
    elif cmd in ('/퀴즈', '/quiz'):
        if not send_quiz(state, jobs): say(state, '보낼 퀴즈가 없어요. 유튜브에 올라간 영상 퀴즈를 다 썼어요.')
    elif cmd in ('/사진초기화', '/resetphotos'):
        jid = (re.search(r'\d+', arg) or [None])[0]
        jid = jid.zfill(2) if jid else None
        if not jid or jid not in jobs: say(state, '예: /사진초기화 07'); return
        shutil.rmtree(os.path.join('images', jid), ignore_errors=True)
        state['jobs'].setdefault(jid, {})['status'] = 'waiting'
        say(state, f'{label(jid, jobs[jid])}: 사진을 지웠어요. 1번부터 다시 보내주세요.')
    else:
        say(state, '모르는 명령어예요. /도움말 을 보내보세요.')


# ---------------------------------------------------------------- 새 대본 알림 + 렌더링
def announce(state, jobs):
    fresh = []
    for jid, info in jobs.items():
        if 'need' not in info:
            if not state['jobs'].get(jid, {}).get('warned'):
                state['jobs'].setdefault(jid, {})['warned'] = True
                say(state, f'⚠️ 대본 파일을 읽지 못했어요: {jid}\n{info["error"]}')
            continue
        js = state['jobs'].setdefault(jid, {})
        if js.get('announced') and js.get('status') != 'saved': continue   # saved = 예전 '저장만' 방식에서 남은 대본
        js['announced'] = True
        it = start_job(state, jobs, jid, new=True, quiet=True)
        if it: fresh.append(it)
    if fresh: send_prompts(state, jobs, fresh, new=True)   # 같이 올라온 대본들은 프롬프트를 한 메시지로


HOLD_FILE = os.path.join('jobs', 'voice_hold.txt')


def voice_hold():
    """목소리·영상을 잠시 안 만드는 번호들 (jobs/voice_hold.txt, 한 줄에 하나). 사진은 그대로 받아 저장해 둔다."""
    if not os.path.exists(HOLD_FILE): return set()
    return {l.strip().zfill(2) for l in open(HOLD_FILE, encoding='utf-8') if l.strip().isdigit()}


def apply_hold(state, jobs):
    """보류 번호는 사진이 다 모이면 'held' 로 두고, 목록에서 빠지면 다시 만들 차례로."""
    hold = voice_hold()
    for jid, info in jobs.items():
        js = state['jobs'].get(jid, {})
        if jid in hold and 'need' in info and js.get('status') in ('ready', 'failed') and len(have(jid, info['need'])) == len(info['need']):
            js['status'] = 'held'
            say(state, f'📦 {label(jid, info)}: 사진만 저장해 뒀어요. 목소리와 영상은 나중에 만들게요.')
            say_waiting(state, jobs)
        elif jid not in hold and js.get('status') == 'held':
            js['status'] = 'ready'


def render_ready(state, jobs):
    apply_hold(state, jobs)
    for jid, info in jobs.items():
        js = state['jobs'].get(jid, {})
        if js.get('status') != 'ready': continue
        if time.time() - START > TIME_BUDGET - 8 * 60:
            say(state, f'{label(jid, info)}: 이번 차례 시간이 부족해서 다음 실행 때 만들게요.'); break
        p = subprocess.run([sys.executable, 'render.py', info['file']] + (['--dummy'] if os.environ.get('DONGNE_DUMMY') else []), capture_output=True, text=True)
        out = os.path.join('out', f"동네경제학_{jid}_{info['slug']}.mp4")
        if p.returncode == 0 and os.path.exists(out):
            js['status'] = 'done'; js['done_at'] = time.strftime('%Y-%m-%d %H:%M')
            js['check'] = check_note(p.stdout)
            state['jobs'][jid] = js
            if published(js):   # /다시 로 다시 만든 영상(이미 올린 것)은 기다리지 않고 바로 보여 줌
                send_result(state, jid, info, out, js, '✅ 다시 만들었어요')
            else:
                q = state.setdefault('publish_queue', [])
                if jid not in q: q.append(jid)
                say(state, f'🎬 {label(jid, info)} 영상 완성! {when_text(state, jid)} 올라가요.\n{js["check"]}')
            say_waiting(state, jobs)
        else:
            js['status'] = 'failed'
            tail = (p.stdout + '\n' + p.stderr).strip()[-1500:]
            post(state, f'❌ {label(jid, info)} 만들기 실패. 이 메시지를 Claude에게 보여주세요.\n\n{tail}')
            print(tail)
        state['jobs'][jid] = js


def say_waiting(state, jobs):
    """영상 하나를 다 만든 뒤 1:1 대화에 지금 사진을 기다리는 영상 번호를 알려 준다 (2026-12-11 사용자 요청)."""
    try:
        w = [f'• {label(jid, info)} (사진 {len(have(jid, info["need"]))}/{len(info["need"])})'
             for jid, info in sorted(jobs.items(), key=lambda x: (len(x[0]), x[0]))
             if 'need' in info and state['jobs'].get(jid, {}).get('status') == 'waiting']
        say(state, '📋 지금 사진을 기다리는 영상\n' + '\n'.join(w) if w else '📋 지금 사진을 기다리는 영상은 없어요.')
    except Exception as e:
        print('say_waiting failed', repr(e)[:300])


def check_note(stdout):
    """render.py 마지막 줄 JSON의 소리 점검 결과를 한 줄로."""
    try:
        c = json.loads(stdout.strip().splitlines()[-1]).get('check') or {}
    except Exception:
        return '🔎 소리 점검 결과를 못 읽었어요'
    if c.get('problems'):
        return '⚠️ 소리 점검: ' + '; '.join(c['problems']) + ' — 끝부분 한 번 들어보고 이상하면 Claude에게 알려주세요'
    if c.get('fixed'):
        return '🔎 소리 점검: 잡음을 찾아 자동으로 지웠어요 (' + '; '.join(c['fixed']) + ')'
    if c.get('voice') is True: return '🔎 소리 점검 통과 (끝 잡음 없음, 대본에 없는 말 없음)'
    if c.get('voice') is False: return '⚠️ 끝 잡음은 없지만 받아쓰기 점검은 못 했어요. 앞부분을 들어 봐 주세요'
    return '🔎 소리 점검 통과 (끝 잡음 없음)'


def yt_thumb(state, jid, info, out, vid):
    """커버를 유튜브 썸네일로. 실패해도 업로드는 그대로 (채널 전화 인증 전이면 실패함)."""
    cov = out.replace('.mp4', '_cover.png')
    if not os.path.exists(cov): return
    try:
        import youtube; youtube.set_thumbnail(vid, cov)
    except Exception as e:
        print('thumbnail failed', jid, repr(e)[:400])
        if not state.get('thumb_warned'):
            state['thumb_warned'] = True
            post(state, '⚠️ 유튜브 썸네일 넣기 실패: 채널 전화번호 인증(youtube.com/verify)이 필요할 수 있어요. 인증 뒤엔 자동으로 들어가요.')


def yt_upload(state, jid, info, out, js):
    """YouTube 쇼츠로도 올린다 (비밀 YT_* 가 있을 때만). 실패해도 영상 작업은 그대로."""
    try:
        import youtube
        if not youtube.enabled() or js.get('youtube'): return
        vid = youtube.upload(out, json.load(open(info['file'], encoding='utf-8')))
        js['youtube'] = vid
        yt_thumb(state, jid, info, out, vid)
        post(state, f'▶️ {label(jid, info)} 유튜브에 올렸어요: https://youtube.com/shorts/{vid}')
        yt_comment(state, jid, info, js)
        yt_playlist(state, jid, info, js)
    except Exception as e:
        print('youtube upload failed', repr(e)[:500])
        if 'uploadLimitExceeded' in str(e): state['yt_pause_until'] = time.time() + 3 * 3600
        post(state, f'⚠️ {label(jid, info)} 유튜브 업로드 실패: {str(e)[:300]}' + yt_hint(e))
        yt_retry_later(jid)


def yt_auth_finish(state, text):
    """/유튜브열쇠 링크로 허락한 뒤 붙여 준 localhost 주소 → 새 열쇠 저장 (yt_token.enc)."""
    try:
        import youtube
        scope = youtube.finish_auth(text)
        state.pop('yt_scope_warned', None)
        ok = 'force-ssl' in scope
        say(state, '✅ 유튜브 새 열쇠를 저장했어요. ' + (f'댓글 권한도 들어왔어요. 다음 올리는 시각({SLOTS_TEXT})부터 고르기 댓글을 달아요.'
                                                 if ok else f'그런데 댓글 권한이 빠졌어요 (받은 권한: {scope}). /유튜브열쇠 로 다시 해 주세요.'))
        persist(state)
    except Exception as e:
        say(state, f'⚠️ 열쇠 받기 실패: {str(e)[:300]}\n/유튜브열쇠 로 링크를 다시 받아 처음부터 해 주세요.')


def yt_comment(state, jid, info, js, quiet=False):
    """대본의 "pick"(둘 중 고르기 질문)을 채널 계정 댓글로 단다. 실패해도 업로드는 그대로, 다음 올리는 시각에 다시.
    고정(pin)은 유튜브 API 에 없어서 사용자가 앱·스튜디오에서 손으로 한다. 성공하면 True, 멈춰야 하면 False."""
    vid = js.get('youtube')
    if not vid or js.get('yt_comment'): return True
    try:
        import youtube
        text = youtube.pick_text(json.load(open(info['file'], encoding='utf-8')))
        if not text: return True
        js['yt_comment'] = youtube.comment(vid, text)
        if not quiet: post(state, f'💬 {label(jid, info)} 고르기 댓글 달았어요. 고정은 손으로: 유튜브 앱에서 영상 열기 → 댓글 ⋮ → 고정\nhttps://youtube.com/shorts/{vid}')
        return True
    except Exception as e:
        print('youtube comment failed', jid, repr(e)[:400])
        if youtube.scope_missing(e):
            if not state.get('yt_scope_warned'):
                state['yt_scope_warned'] = True
                post(state, '⚠️ 유튜브 고르기 댓글을 못 달았어요: 지금 열쇠는 업로드 전용이라 댓글 권한이 없어요. '
                            '봇에게 /유튜브열쇠 를 보내 새 열쇠를 받아 주세요. 그러면 밀린 댓글도 자동으로 달아요.')
            return False
        return 'quota' not in str(e).lower()


# 인스타·스레드 고르기 댓글 (2026-12-15 사용자: 유튜브와 같은 댓글을 인스타·스레드에도). 고정은 API 에 없어 앱에서 손으로.
SNS = {'ig': {'name': '인스타', 'posted': 'instagram', 'perm': 'instagram_manage_comments', 'pin': '인스타 앱에서 댓글 길게 누르기(또는 밀기) → 📌'},
       'th': {'name': '스레드', 'posted': 'threads', 'perm': 'threads_manage_replies', 'pin': '스레드 앱에서 답글 ⋯ → 고정'}}


def sns_comment(state, k, jid, info, js, pid=None, quiet=False):
    """k = 'ig' | 'th'. 성공 True, 멈춰야 하면(권한 없음) False."""
    pid = pid or js.get(k + '_id')
    if not pid or js.get(k + '_comment'): return True
    try:
        import youtube, meta
        text = youtube.pick_text(json.load(open(info['file'], encoding='utf-8')))
        if not text: return True
        try: old = meta.has_pick_comment(k, pid)
        except Exception as e: print(k, 'comment list failed', repr(e)[:200]); old = ''
        if old:   # 이미 달려 있음 (손으로·한꺼번에 단 것) → 기록만
            js[k + '_comment'] = old; js.setdefault(k + '_id', pid); return True
        js[k + '_comment'] = (meta.ig_comment if k == 'ig' else meta.th_comment)(pid, text); js.setdefault(k + '_id', pid)
        if not quiet: post(state, f'💬 {label(jid, info)} {SNS[k]["name"]} 고르기 댓글 달았어요. 고정은 손으로: {SNS[k]["pin"]}')
        state.pop(k + '_comment_warned', None)
        return True
    except Exception as e:
        print(k, 'comment failed', jid, repr(e)[:400])
        import meta
        if meta.comment_denied(e):
            sns_perm_warn(state, k); return False
        return True


def sns_perm_warn(state, k):
    if state.get(k + '_comment_warned'): return
    state[k + '_comment_warned'] = True
    post(state, f'⚠️ {SNS[k]["name"]} 고르기 댓글을 못 달아요: 토큰에 댓글 권한({SNS[k]["perm"]})이 없어요. '
                f'Meta 앱에 권한을 넣고 토큰을 새로 받아야 해요. Claude에게 "{SNS[k]["name"]} 댓글 권한"이라고 말해 주세요.')


def sns_comment_catchup(state, jobs, limit=3):
    """인스타·스레드에 올라갔는데 고르기 댓글이 없는 글(손으로 올린 예전 것 포함)에 댓글. 곳마다 한 번에 몇 편만."""
    import meta, youtube, report
    rj = None
    for k, on in (('ig', meta.ig_enabled()), ('th', meta.th_enabled())):
        if not on: continue
        want = {}
        for jid, info in jobs.items():
            if state['jobs'].get(jid, {}).get(k + '_comment') or 'file' not in info: continue
            try:
                if youtube.pick_text(json.load(open(info['file'], encoding='utf-8'))): want[jid] = info
            except Exception: pass
        if not want: continue
        if k == 'ig' and meta.ig_comment_permission() is False:
            sns_perm_warn(state, k); continue
        try:
            rj = rj or report.load_jobs()
            m = (meta.ig_media_map if k == 'ig' else meta.th_post_map)(lambda cap: report.match(rj, cap))
        except Exception as e:
            print(k, 'post list failed', repr(e)[:300]); continue
        n, done = 0, []
        for jid in sorted(want):
            if jid not in m: continue
            if n >= limit: break
            n += 1
            js = state['jobs'].setdefault(jid, {})
            if not sns_comment(state, k, jid, want[jid], js, m[jid], quiet=True): break
            if js.get(k + '_comment'): done.append(jid)
        if done: post(state, f'💬 {SNS[k]["name"]} 예전 글 고르기 댓글: {", ".join(done)}번 달았어요. 고정은 손으로: {SNS[k]["pin"]}')


def yt_comment_catchup(state, jobs, limit=3):
    """올라갔는데 고르기 댓글이 아직 없는 영상(권한 없던 때·처리 중이라 실패 등)에 댓글을 단다. 한 번에 몇 편만."""
    import youtube
    if not youtube.enabled(): return
    n, done = 0, []
    for jid, js in sorted(state.get('jobs', {}).items()):
        info = jobs.get(jid)
        if n >= limit or not info or not js.get('youtube') or js.get('yt_comment'): continue
        try:
            if not youtube.pick_text(json.load(open(info['file'], encoding='utf-8'))): continue
        except Exception:
            continue
        n += 1
        if not yt_comment(state, jid, info, js, quiet=True): break
        if js.get('yt_comment'): state.pop('yt_scope_warned', None); done.append(jid)
    if done: post(state, f'💬 유튜브 예전 영상 고르기 댓글: {", ".join(done)}번 달았어요. 고정은 손으로: 유튜브 앱에서 댓글 ⋮ → 고정')


def yt_playlist(state, jid, info, js, quiet=False):
    """올라간 영상을 맞는 재생목록에 넣는다 (시리즈 → '<기업>의 비밀', 일반 → playlist 값 / playlists.json). 실패해도 그대로."""
    vid = js.get('youtube')
    if not vid or js.get('yt_playlist'): return True
    try:
        import youtube
        job = json.load(open(info['file'], encoding='utf-8'))
        keys = {}
        for j2, v2 in state.get('jobs', {}).items():
            f2 = glob.glob(f'jobs/{j2}_*.json')
            if v2.get('youtube') and f2:
                try:
                    p2 = youtube.playlist_of(json.load(open(f2[0], encoding='utf-8')), j2)
                    if p2: keys[v2['youtube']] = p2[2]
                except Exception: pass
        r = youtube.add_to_playlist(vid, job, jid, keys)
        js['yt_playlist'] = r[0] if r else '-'
        if r and r[1] and not quiet: post(state, f'📂 {label(jid, info)} 재생목록 "{r[0]}"에 넣었어요.')
        return True
    except Exception as e:
        print('youtube playlist failed', jid, repr(e)[:400])
        return False


def yt_playlist_catchup(state, jobs, limit=30):
    """유튜브에 올라갔는데 아직 재생목록에 안 넣은 영상들을 번호 순서대로 넣는다."""
    import youtube
    if not youtube.enabled(): return
    done = {}
    for jid, js in sorted(state.get('jobs', {}).items()):
        info = jobs.get(jid)
        if len(done) >= limit or not info or 'file' not in info or not js.get('youtube') or js.get('yt_playlist'): continue
        if not yt_playlist(state, jid, info, js, quiet=True): break
        if js.get('yt_playlist') not in (None, '-'): done.setdefault(js['yt_playlist'], []).append(jid)
    if done: post(state, '📂 유튜브 재생목록 정리: ' + ' / '.join(f'{k} ({", ".join(v)})' for k, v in done.items()))


def yt_hint(e):
    m = str(e)
    if 'uploadLimitExceeded' in m:
        return '\n→ 유튜브 채널의 하루 업로드 개수 한도에 걸렸어요 (API 할당량과 별개, 보통 24시간 안에 풀림). 몇 시간 뒤 자동으로 다시 올려요.'
    if '열쇠' in m and ('invalid_grant' in m or '401' in m or '400' in m):
        return '\n→ 유튜브 열쇠(YT_REFRESH_TOKEN)가 끊겼어요. 새로 받아야 해요 (비밀번호 변경·권한 취소 때 생김).'
    return ''


def yt_retry_later(jid):
    """실패한 영상 번호를 jobs/youtube_request.txt 에 넣어 다음 실행 때 다시 올리게 한다."""
    have = [l.strip() for l in open(YT_REQ, encoding='utf-8')] if os.path.exists(YT_REQ) else []
    if jid not in have:
        open(YT_REQ, 'a', encoding='utf-8').write(jid + '\n')


YT_REQ = 'jobs/youtube_request.txt'
YT_PER_DAY = 2   # 밀린 영상은 하루(한국 날짜) 2편까지만 — 유튜브 채널 자체의 하루 업로드 개수 한도(uploadLimitExceeded, 2026-12-11 약 10편 뒤 걸림) 때문에 새 영상 2편 + 밀린 영상 2편


def yt_backlog(state, jobs, limit=99):
    """jobs/youtube_request.txt 에 적힌 번호(한 줄에 하나)의 완성 영상을 유튜브에 올린다.
    영상 파일이 없으면 저장된 목소리로 다시 렌더링한다. 올린 번호는 파일에서 지우고, 다 올리면 파일도 지운다.
    할당량이 다 차면 멈추고 남은 건 다음 실행 때."""
    if not os.path.exists(YT_REQ) or not state.get('owner'): return
    import youtube
    if not youtube.enabled() or time.time() < state.get('yt_pause_until', 0): return
    want = [l.strip() for l in open(YT_REQ, encoding='utf-8') if l.strip() and not l.startswith('#')]
    left = list(want); sent = 0
    today = time.strftime('%Y-%m-%d', time.gmtime(time.time() + 9 * 3600))
    day = state.setdefault('yt_backlog_day', {})
    if day.get('date') != today: day.clear(); day.update({'date': today, 'n': 0})
    for jid in want:
        js = state['jobs'].get(jid, {}); info = jobs.get(jid)
        if js.get('youtube') or not info or 'slug' not in info or js.get('status') != 'done':
            left.remove(jid); continue
        if sent >= limit or day['n'] >= YT_PER_DAY or time.time() - START > TIME_BUDGET - 20 * 60: break
        out = os.path.join('out', f"동네경제학_{jid}_{info['slug']}.mp4")
        if not os.path.exists(out):
            p = subprocess.run([sys.executable, 'render.py', info['file']], capture_output=True, text=True)
            if p.returncode != 0 or not os.path.exists(out):
                print('backlog render failed', jid, (p.stdout + p.stderr)[-800:]); left.remove(jid); continue
        try:
            vid = youtube.upload(out, json.load(open(info['file'], encoding='utf-8')))
        except Exception as e:
            print('backlog upload failed', jid, repr(e)[:400])
            if 'uploadLimitExceeded' in str(e):   # 채널 하루 업로드 한도 → 3시간 쉬었다가 다시
                state['yt_pause_until'] = time.time() + 3 * 3600
                if state.get('yt_limit_warned') != today:
                    state['yt_limit_warned'] = today
                    post(state, '⏸ 유튜브 채널 하루 업로드 한도에 걸려서 밀린 영상은 잠깐 쉬어요. 3시간마다 다시 시도해요.')
                break
            if '열쇠' in str(e):   # 열쇠가 끊기면 나머지도 다 실패 → 한 번만 알리고 멈춤
                if state.get('yt_key_warned') != today:
                    state['yt_key_warned'] = today
                    post(state, f'⚠️ 밀린 영상 유튜브 업로드 멈춤: {str(e)[:300]}' + yt_hint(e))
                break
            if 'quota' in repr(e).lower() or '403' in repr(e): break
            continue
        js['youtube'] = vid; state['jobs'][jid] = js; left.remove(jid); sent += 1; day['n'] += 1
        yt_thumb(state, jid, info, out, vid)
        post(state, f'▶️ {label(jid, info)} 유튜브에 올렸어요 (밀린 영상): https://youtube.com/shorts/{vid}')
        yt_comment(state, jid, info, js)
        yt_playlist(state, jid, info, js)
    if left:
        open(YT_REQ, 'w', encoding='utf-8').write('\n'.join(left) + '\n')
    else:
        os.remove(YT_REQ)
    if sent and left: post(state, f'밀린 영상은 올리는 시간({SLOTS_TEXT})마다 한 편씩 올려요. 남은 {len(left)}편.')
    elif sent: post(state, '밀린 영상을 유튜브에 다 올렸어요.')


# ---------------------------------------------------------------- 정해진 시간에 올리기
# 2026-12-13 사용자 결정: 사진은 아무 때나 보내고, 영상은 만들어 둔 뒤 매일 한국시간 12:00·19:30에
# 한 편씩(대기열 순서) 결과 창 알림 + 유튜브·인스타·스레드 업로드. 유튜브 밀린 영상(youtube_request.txt)도
# 같은 시각에 한 편씩만 → 유튜브는 하루 최대 4편 (채널 하루 업로드 한도 대비).
# 2026-12-21 사용자 승인: 저녁 시각을 19:30 → 21:00 으로 옮겨 6편 실험 (빵집 편이 21시대에 가장 잘 됨).
SLOTS = [(12, 0), (21, 0)]    # 한국시간
SLOTS_TEXT = '·'.join(f'{h:02d}:{m:02d}' for h, m in SLOTS)
SLOT_LATE = 4 * 3600          # 봇이 늦게 깨어 이보다 늦으면 그 시각은 건너뛰고 다음 시각에 올림
PRE_RENDER = 25 * 60          # 영상 파일은 실행이 바뀌면 사라지므로, 올리기 25분 전에 저장된 목소리로 다시 만들어 둠
KST = 9 * 3600


def slot_times(now):
    """now 앞뒤의 올리는 시각들(epoch 초) — 어제·오늘·내일."""
    day0 = (int(now + KST) // 86400) * 86400 - KST
    return [day0 + d * 86400 + h * 3600 + m * 60 for d in (-1, 0, 1) for h, m in SLOTS]


def last_slot(now):
    return max(t for t in slot_times(now) if t <= now)


def next_slot(now):
    return min(t for t in slot_times(now) if t > now)


def kst_hm(t):
    return time.strftime('%H:%M', time.gmtime(t + KST))


def when_text(state, jid):
    """대기열에서 jid 가 올라갈 시각 안내 ("오늘 19:30에" 등)."""
    q = state.get('publish_queue', [])
    i = q.index(jid) if jid in q else len(q)
    now = time.time(); t = next_slot(now)
    if state.get('last_slot', 0) < last_slot(now) and now - last_slot(now) < SLOT_LATE:
        t = last_slot(now)   # 지난 시각을 아직 안 올렸으면 곧 올라감
    for _ in range(i):
        t = next_slot(t)
    day = (int(t + KST) // 86400) - (int(now + KST) // 86400)
    d = {0: '오늘', 1: '내일', 2: '모레'}.get(day, time.strftime('%m/%d', time.gmtime(t + KST)))
    if t <= now: return '곧'
    return f'{d} {kst_hm(t)}에' + (f' (앞에 {i}편 대기)' if i else '')


def published(js):
    try:
        import youtube, meta
        need = [k for k, on in (('youtube', youtube.enabled()), ('instagram', meta.ig_enabled()), ('threads', meta.th_enabled())) if on]
    except Exception:
        need = ['youtube']
    return bool(need) and all(js.get(k) for k in need)


def ensure_video(jid, info):
    """완성 영상 파일이 없으면(다른 실행에서 만든 것) 저장된 목소리·사진으로 다시 만든다. 경로 또는 None."""
    out = os.path.join('out', f"동네경제학_{jid}_{info['slug']}.mp4")
    if os.path.exists(out): return out
    p = subprocess.run([sys.executable, 'render.py', info['file']] + (['--dummy'] if os.environ.get('DONGNE_DUMMY') else []), capture_output=True, text=True)
    if p.returncode == 0 and os.path.exists(out): return out
    print('re-render failed', jid, (p.stdout + p.stderr)[-800:])
    return None


def send_result(state, jid, info, out, js, head='✅'):
    """결과 창으로 완성 영상·캡션·커버."""
    mb = os.path.getsize(out) / 1e6
    cap = f'{head} {label(jid, info)} ({mb:.1f}MB)\n{js.get("check", "")}'.strip()
    r = tg_file('sendVideo', 'video', out, chat_id=out_chat(state), supports_streaming='true', caption=cap)
    if not r.get('ok'):
        tg_file('sendDocument', 'document', out, chat_id=out_chat(state), caption=cap)
    if info['caption']: post(state, info['caption'])
    send_cover(state, jid, info, out.replace('.mp4', '_cover.png'))


def clean_queue(state, jobs):
    q = state.setdefault('publish_queue', [])
    q[:] = [j for j in q if j in jobs and state['jobs'].get(j, {}).get('status') == 'done' and not published(state['jobs'][j])]
    return q


EXTRA_REQ = 'jobs/extra_publish.txt'


def extra_publish(state, jobs):
    """일회성 추가 업로드 (2026-12-21 사용자 요청). jobs/extra_publish.txt 에 한 줄씩 'now' 또는 'YYYY-MM-DD HH:MM'(한국시간).
    시각이 지난 줄마다 대기열 맨 앞 한 편을 올리고 그 줄을 지운다. 정해진 시각(SLOTS) 규칙은 그대로.
    'now 52' 처럼 번호를 붙이면 대기열 순서와 상관없이 그 편을 바로 올린다."""
    if not os.path.exists(EXTRA_REQ) or not state.get('owner'): return
    lines = [l.strip() for l in open(EXTRA_REQ, encoding='utf-8') if l.strip() and not l.startswith('#')]
    now = time.time(); left = []
    for l in lines:
        is_now, _, pick = l.partition(' ')
        is_now = is_now == 'now'
        try:
            due = 0 if is_now else calendar.timegm(time.strptime(l, '%Y-%m-%d %H:%M')) - KST
        except Exception:
            print('bad extra line', l); continue
        if due > now: left.append(l); continue
        q = clean_queue(state, jobs)
        if not q: print('extra publish: queue empty'); continue
        if now - due > SLOT_LATE and not is_now:
            post(state, f'⚠️ 추가 업로드({l})가 4시간 넘게 늦어 건너뛰었어요.'); continue
        jid = pick.strip().zfill(2) if is_now and pick else q[0]
        if jid not in q: print('extra publish: not in queue', jid); continue
        info = jobs[jid]; js = state['jobs'][jid]
        out = ensure_video(jid, info)
        if not out:
            post(state, f'⏸ 추가 업로드({l}): {label(jid, info)} 원래 목소리로 음성을 못 만들어 대기열에 남겨요.'); continue
        send_result(state, jid, info, out, js, f'✅ 추가 업로드({l})')
        yt_upload(state, jid, info, out, js)
        meta_upload(state, jid, info, out, js)
        q.remove(jid); state['jobs'][jid] = js
    if left: open(EXTRA_REQ, 'w', encoding='utf-8').write('\n'.join(left) + '\n')
    else: os.remove(EXTRA_REQ)
    persist(state)


def publish_due(state, jobs):
    """올리는 시각이 지났으면 대기열 맨 앞 한 편을 올린다. 다음 시각 25분 전엔 영상 파일을 미리 만들어 둔다."""
    if not state.get('owner'): return
    try:
        extra_publish(state, jobs)   # 일회성 추가 업로드 (jobs/extra_publish.txt)
    except Exception as e:
        print('extra publish error', repr(e)[:300])
    now = time.time(); s = last_slot(now)
    q = clean_queue(state, jobs)
    if 'last_slot' not in state:   # 처음 켤 때: 이미 지난 시각은 건너뛰고 다음 시각부터
        state['last_slot'] = s
    if state['last_slot'] < s:
        state['last_slot'] = s
        if now - s > SLOT_LATE:
            print('slot missed', kst_hm(s)); return
        if q:
            jid = q[0]; info = jobs[jid]; js = state['jobs'][jid]
            out = ensure_video(jid, info)
            if out:
                send_result(state, jid, info, out, js, f'✅ {kst_hm(s)} 업로드')
                yt_upload(state, jid, info, out, js)
                meta_upload(state, jid, info, out, js)
                q.remove(jid)
            else:   # 원래 목소리로 못 만들면 다른 목소리로 올리지 않고, 대기열에 남겨 다음 시각에 다시 시도
                post(state, f'⏸ {label(jid, info)} 원래 목소리로 음성을 못 만들어서 이번 시각엔 안 올렸어요. 다음 시각에 다시 시도해요.')
            state['jobs'][jid] = js
        try:
            yt_backlog(state, jobs, limit=1)   # 유튜브 밀린 영상도 이 시각에 한 편
        except Exception as e:
            print('yt backlog error', repr(e)[:300])
        try:
            yt_comment_catchup(state, jobs)   # 못 단 고르기 댓글 다시
        except Exception as e:
            print('yt comment catchup error', repr(e)[:300])
        try:
            sns_comment_catchup(state, jobs)   # 인스타·스레드도
        except Exception as e:
            print('ig comment catchup error', repr(e)[:300])
        try:
            yt_playlist_catchup(state, jobs)   # 재생목록에 아직 안 넣은 영상
        except Exception as e:
            print('yt playlist catchup error', repr(e)[:300])
        persist(state)
    elif q and next_slot(now) - now < PRE_RENDER and (q[0], s) not in _PRE_TRIED:
        _PRE_TRIED.add((q[0], s))   # 실패해도 같은 시각엔 한 번만 시도 (올릴 때 한 번 더 시도함)
        ensure_video(q[0], jobs[q[0]])


_PRE_TRIED = set()


def meta_upload(state, jid, info, out, js):
    """인스타 릴스·스레드에도 올린다 (비밀 IG_TOKEN / THREADS_TOKEN 이 있을 때만). 실패해도 영상 작업은 그대로."""
    try:
        import meta
        if not (meta.ig_enabled() or meta.th_enabled()): return
        meta.upload_all(out, json.load(open(info['file'], encoding='utf-8')), js,
                        say=lambda t: post(state, f'{label(jid, info)} {t}'))
        for k in ('ig', 'th'): sns_comment(state, k, jid, info, js)
    except Exception as e:
        print('meta upload failed', repr(e)[:500])
        post(state, f'⚠️ {label(jid, info)} 인스타·스레드 업로드 실패: {repr(e)[:200]}')


META_REQ = 'jobs/meta_request.txt'
META_PER_RUN = 3


def meta_backlog(state, jobs):
    """jobs/meta_request.txt 에 적힌 번호의 완성 영상을 인스타·스레드에 올린다 (한 번에 3편까지). 영상이 없으면 다시 렌더."""
    import meta
    try: meta.refresh_tokens(say=lambda t: post(state, t))
    except Exception as e: print('meta refresh error', repr(e)[:300])
    if meta.th_enabled() and not meta.ig_enabled() and not state.get('ig_warned'):
        state['ig_warned'] = True
        post(state, '⚠️ 인스타 토큰(IG_TOKEN)이 비어 있어서 인스타 업로드를 건너뛰어요. GitHub 비밀값을 다시 넣어 주세요.')
    if meta.ig_enabled(): state.pop('ig_warned', None)
    if not os.path.exists(META_REQ) or not (meta.ig_enabled() or meta.th_enabled()): return
    want = [l.strip() for l in open(META_REQ, encoding='utf-8') if l.strip() and not l.startswith('#')]
    left = list(want); sent = 0
    for jid in want:
        js = state['jobs'].get(jid, {}); info = jobs.get(jid)
        done = (js.get('instagram') or not meta.ig_enabled()) and (js.get('threads') or not meta.th_enabled())
        if done or not info or 'slug' not in info or js.get('status') != 'done':
            left.remove(jid); continue
        if sent >= META_PER_RUN or time.time() - START > TIME_BUDGET - 20 * 60: break
        out = os.path.join('out', f"동네경제학_{jid}_{info['slug']}.mp4")
        if not os.path.exists(out):
            p = subprocess.run([sys.executable, 'render.py', info['file']], capture_output=True, text=True)
            if p.returncode != 0 or not os.path.exists(out):
                print('meta backlog render failed', jid, (p.stdout + p.stderr)[-800:]); left.remove(jid); continue
        meta_upload(state, jid, info, out, js)
        state['jobs'][jid] = js; left.remove(jid); sent += 1
    if left: open(META_REQ, 'w', encoding='utf-8').write('\n'.join(left) + '\n')
    else: os.remove(META_REQ)


COVER_NOTE = "릴스 올릴 때 '커버 편집'에서 이 사진을 고르세요"


def send_cover(state, jid, info, path):
    """커버 이미지를 원본 화질 그대로(파일로) 보낸다. 실패해도 영상 작업은 그대로."""
    try:
        if os.path.exists(path):
            tg_file('sendDocument', 'document', path, chat_id=out_chat(state),
                    caption=f'🖼️ {label(jid, info)} 커버\n{COVER_NOTE}')
    except Exception as e:
        print('cover send failed', repr(e)[:300])


COVER_REQ = 'jobs/covers_request.txt'

REUPLOAD_REQ = 'jobs/reupload_request.txt'
POST_KEYS = ('youtube', 'yt_playlist', 'yt_comment', 'instagram', 'ig_id', 'ig_comment', 'threads', 'th_id', 'th_comment')


def reupload_request(state, jobs):
    """Claude가 jobs/reupload_request.txt (번호 한 줄씩)를 올리면, 이미 올라간 그 편의 게시 기록을 old_posts 로 옮기고
    영상·목소리를 새로 만들어 대기열 끝에 다시 넣는다 (정해진 시각에 유튜브·인스타·스레드로 다시 올라감).
    예전 게시물은 지우지 않는다 → 사용자가 앱에서 직접 지움. (2026-12-19: 41번 TTS 지시문 낭독 사고)"""
    if not os.path.exists(REUPLOAD_REQ) or not state.get('owner'): return
    want = [l.strip().zfill(2) for l in open(REUPLOAD_REQ, encoding='utf-8') if l.strip() and not l.startswith('#')]
    os.remove(REUPLOAD_REQ)
    q = state.setdefault('publish_queue', [])
    for jid in want:
        js = state['jobs'].get(jid); info = jobs.get(jid)
        if not js or not info or 'slug' not in info or js.get('status') != 'done':
            say(state, f'{jid}번은 완성된 영상이 아니라서 다시 올리기를 건너뛰었어요.'); continue
        old = {k: js.pop(k) for k in POST_KEYS if k in js}
        if old: js.setdefault('old_posts', []).append(dict(old, at=time.strftime('%Y-%m-%d %H:%M', time.gmtime(time.time() + 9 * 3600))))
        out = os.path.join('out', f"동네경제학_{jid}_{info['slug']}.mp4")
        if os.path.exists(out): os.remove(out)
        if jid not in q: q.append(jid)
        post(state, f'🔁 {label(jid, info)}: 새로 만들어서 {when_text(state, jid)} 다시 올릴게요. '
                    f'예전 게시물은 지우지 않았어요 → 유튜브·인스타·스레드 앱에서 직접 지워 주세요.\n'
                    + '\n'.join(v for k, v in old.items() if k in ('instagram', 'threads'))
                    + (f"\nhttps://youtube.com/shorts/{old['youtube']}" if old.get('youtube') else ''))
    persist(state)


def covers_request(state, jobs):
    """Claude가 jobs/covers_request.txt 를 올리면 (번호 한 줄씩, 또는 all = 완성된 전부) 커버만 만들어 보내고 파일을 지운다."""
    if not os.path.exists(COVER_REQ) or not state.get('owner'): return
    want = [l.strip() for l in open(COVER_REQ, encoding='utf-8') if l.strip() and not l.startswith('#')]
    if 'all' in want: want = [j for j, v in state['jobs'].items() if v.get('status') == 'done']
    import cover
    sent = 0
    for jid in sorted(want, key=lambda x: (len(x), x)):
        info = jobs.get(jid)
        if not info or 'need' not in info: continue
        try:
            path = os.path.join('out', f'cover_{jid}.png')
            os.makedirs('out', exist_ok=True)
            cover.make_cover(json.load(open(info['file'], encoding='utf-8-sig')), path)
            send_cover(state, jid, info, path); sent += 1
        except Exception as e:
            print('cover failed', jid, repr(e)[:300])
    os.remove(COVER_REQ)
    post(state, f'🖼️ 커버 이미지 {sent}개를 보냈어요. {COVER_NOTE}.')


def weekly_report(state):
    """/보고서: 조회수 보고서를 바로 만들어 결과 창으로 보낸다 (report.py). 매주 자동 보고서는 report.yml 워크플로가 따로 보낸다."""
    try:
        import report
        post(state, report.run(state))
    except Exception as e:
        print('report failed', repr(e)[:400])
        post(state, f'⚠️ 조회수 보고서 만들기 실패: {repr(e)[:200]}')


# ---------------------------------------------------------------- 유튜브 커뮤니티 퀴즈 (2026-12-15 사용자: 주 1회)
# 유튜브 API 의 게시물 올리기(posts.insert)는 아직 일부 파트너 전용 시범 기능이고 퀴즈 형식도 없음 →
# 매주 월요일 09:00(KST) 이미 올라간 영상 하나의 퀴즈 글을 1:1 대화로 보내고, 사용자가 앱 커뮤니티에 붙여 넣는다.
# 퀴즈 내용은 대본 JSON "quiz": {"q", "options"(2~4개), "answer"(1부터)} (Claude가 씀). 같은 영상은 다시 안 씀(state quiz_done).
QUIZ_WEEKDAY, QUIZ_HM = 0, (9, 0)   # 월요일 09:00 KST
NUMS = '①②③④'


def quiz_week(now):
    """이번 주 퀴즈 시각(월요일 09:00 KST)의 시각값."""
    kst = now + KST
    day0 = (int(kst) // 86400) * 86400
    wd = time.gmtime(kst).tm_wday
    return day0 - ((wd - QUIZ_WEEKDAY) % 7) * 86400 + QUIZ_HM[0] * 3600 + QUIZ_HM[1] * 60 - KST


def send_quiz(state, jobs):
    done = state.setdefault('quiz_done', [])
    for jid in sorted(jobs, key=lambda x: (len(x), x)):
        info = jobs[jid]; vid = state['jobs'].get(jid, {}).get('youtube')
        if jid in done or not vid or 'need' not in info: continue
        try:
            qz = json.load(open(info['file'], encoding='utf-8-sig')).get('quiz')
        except Exception:
            continue
        if not qz or not 2 <= len(qz.get('options', [])) <= 4: continue
        opts = qz['options']; ans = int(qz['answer'])
        link = f'https://youtube.com/shorts/{vid}'
        say(state, f'📝 이번 주 유튜브 커뮤니티 퀴즈 ({label(jid, info)})\n'
                   '유튜브 앱 → ＋ → 게시물 → 퀴즈 에서:\n'
                   '1) 다음 메시지(질문)를 통째로 복사해 글 칸에\n'
                   '2) 보기를 하나씩 칸에 넣고\n'
                   f'3) 정답으로 {NUMS[ans - 1]}번 고르기\n\n'
                   + '\n'.join(f'{NUMS[i]} {o}' for i, o in enumerate(opts))
                   + f'\n\n✅ 정답: {NUMS[ans - 1]} {opts[ans - 1]}')
        say(state, f'{qz["q"]}\n\n💡 정답과 이유는 영상에 있어요 👉 {link}')
        done.append(jid)
        return True
    return False


def weekly_quiz(state, jobs):
    """매주 월요일 09:00(KST) 이후 첫 실행에서 한 번. 그 주에 못 보냈으면 주중에 늦게라도 보낸다."""
    if not state.get('owner'): return
    w = quiz_week(time.time())
    if time.time() < w: return
    if 'quiz_week' not in state:   # 처음 켤 때: 이번 주는 건너뛰고 다음 월요일부터
        state['quiz_week'] = w; return
    if state['quiz_week'] >= w: return
    state['quiz_week'] = w
    if not send_quiz(state, jobs) and state.get('quiz_empty_warned') != w:
        state['quiz_empty_warned'] = w
        say(state, '📝 이번 주 커뮤니티 퀴즈로 보낼 영상이 없어요 (올라간 영상 퀴즈를 다 썼어요). Claude에게 새 퀴즈를 써 달라고 해 주세요.')


NOTICE = 'jobs/notice.txt'


def notice(state):
    """Claude가 jobs/notice.txt 를 올리면 (예: 내일 새벽 쓸 대본 주제 미리보기) 그 글을 그대로 보내고 파일을 지운다."""
    if not os.path.exists(NOTICE) or not state.get('owner'): return
    txt = open(NOTICE, encoding='utf-8').read().strip()
    os.remove(NOTICE)
    if txt: say(state, txt); state['notice_at'] = time.time()   # 예고 뒤 새벽 작업 때까지 깨어서 '빼줘' 답을 받는다


def prune(state, jobs):
    """대본 파일을 지운(안 하기로 한) 번호는 완성 전이면 상태에서 빼서 더는 사진을 기다리지 않는다."""
    for jid in [j for j, v in state['jobs'].items() if j not in jobs and v.get('status') != 'done']:
        state['jobs'].pop(jid, None)


def busy(state):
    now = time.time()
    if now - state.get('notice_at', 0) < 5.5 * 3600: return True   # 주제 예고 후 새벽 대본 작업까지
    p = state.get('proposal') or {}
    if p and not p.get('answer') and now - p.get('at', 0) < 6 * 3600: return True   # 제안 뒤 6시간은 답을 바로 받음
    if any(v.get('status') == 'ready' for v in state['jobs'].values()): return True
    if state.get('publish_queue'): return True   # 올릴 영상이 있으면 정해진 시각까지 깨어 있음
    # 사진을 기다리는 대본: 알린 뒤 18시간까지만 깨어서 기다림 (그 뒤엔 메시지가 오면 다시 깸)
    if any(v.get('status') == 'waiting' and now - v.get('since', now) < 18 * 3600 for v in state['jobs'].values()): return True
    return now - state.get('last_msg', 0) < IDLE_KEEP


def git(*a):
    return subprocess.run(['git', *a], capture_output=True, text=True)


def persist(state):
    """깨어 있는 동안 받은 사진·상태를 바로 저장소에 올리고, Claude가 새로 올린 대본을 받아온다."""
    save(state)
    if not os.environ.get('GITHUB_ACTIONS'): return
    git('add', '-A')
    if git('diff', '--cached', '--quiet').returncode:
        git('commit', '-q', '-m', 'bot: update [skip ci]')
    if git('pull', '-q', '--rebase', '-X', 'theirs').returncode:   # 상태 파일은 봇만 쓰므로 충돌 나면 봇 쪽을 따름
        git('rebase', '--abort')
    git('push', '-q')


def wake_again():
    """이번 실행 시간이 다 됐는데 할 일이 남았으면 다음 실행을 바로 예약한다."""
    tok = os.environ.get('GITHUB_TOKEN'); repo = os.environ.get('GITHUB_REPOSITORY')
    if not (tok and repo): return
    req = urllib.request.Request(f'https://api.github.com/repos/{repo}/actions/workflows/bot.yml/dispatches',
                                 json.dumps({'ref': 'main'}).encode(),
                                 {'Authorization': f'Bearer {tok}', 'Accept': 'application/vnd.github+json'})
    try:
        urllib.request.urlopen(req, timeout=30); print('next run requested')
    except Exception as e:
        print('wake_again failed', e)


_kkuk_checked = 0


def kkuk_kick():
    """Mr. Airplane(kkuk) 게시 시각이 20분 넘게 지났는데 GitHub 예약 실행이 안 돌았으면 대신 daily 실행을 부른다.
    (GitHub 예약 실행은 몇 시간씩 밀리거나 빠지기도 함. 이미 게시했거나 실행 중이면 아무것도 안 함)"""
    global _kkuk_checked
    if time.time() - _kkuk_checked < 600: return
    _kkuk_checked = time.time()
    tok = os.environ.get('GITHUB_TOKEN'); repo = os.environ.get('GITHUB_REPOSITORY')
    if not (tok and repo): return
    try:
        from datetime import datetime, timezone, timedelta
        hdr = {'Authorization': f'Bearer {tok}', 'Accept': 'application/vnd.github+json'}
        def api(url, data=None):
            req = urllib.request.Request(f'https://api.github.com/repos/{repo}/{url}', data, hdr)
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(); return json.loads(body) if body else {}
        import base64
        st = json.loads(base64.b64decode(api('contents/kkuk/state.json?ref=main')['content']))
        review = st.get('review') or {}
        if review.get('status') != 'ready' or not review.get('publish_at'): return
        if datetime.now(timezone.utc) < datetime.fromisoformat(review['publish_at']) + timedelta(minutes=20): return
        runs = api('actions/workflows/kkuk.yml/runs?per_page=5').get('workflow_runs', [])
        recent = datetime.now(timezone.utc) - timedelta(minutes=45)
        if any(r['status'] != 'completed' or datetime.fromisoformat(r['created_at'].replace('Z', '+00:00')) > recent for r in runs):
            return
        api('actions/workflows/kkuk.yml/dispatches', json.dumps({'ref': 'main', 'inputs': {'action': 'daily'}}).encode())
        print('kkuk daily 실행을 대신 불렀어요', review.get('id'))
    except Exception as e:
        print('kkuk_kick failed', repr(e)[:200])


def main():
    state = json.load(open(STATE_PATH, encoding='utf-8')) if os.path.exists(STATE_PATH) else {}
    state.setdefault('offset', 0); state.setdefault('jobs', {})
    jobs = load_jobs(); prune(state, jobs)
    for jid, v in state['jobs'].items():
        if v.get('status') != 'waiting': continue
        v.setdefault('since', time.time())
        info = jobs.get(jid, {})
        # 사진이 다 있는데 '기다리는 중'이면 어긋난 상태: 목소리 캐시가 있으면 이미 만든 것, 없으면 만들 차례
        if 'need' in info and len(have(jid, info['need'])) == len(info['need']):
            v['status'] = 'done' if os.path.exists(os.path.join('work', jid, 'full_raw.wav')) else 'ready'
    kkuk_kick()
    try:
        if state.get('owner') and not state.get('notify') and not state.get('notify_hint'):
            state['notify_hint'] = True
            say(state, '📢 이제 봇이 결과 창을 따로 쓸 수 있어요. 텔레그램에서 새 채널(비공개)을 만들고 '
                       '@dongne_shorts_bot 을 관리자로 넣어 주세요. 그러면 완성 영상·업로드 알림은 그 채널로 가고, '
                       '이 대화에는 사진 프롬프트와 사진 받기만 남아요.\n'
                       '(이미 넣었다면 그 채널에 아무 글이나 하나 써 주세요)')
        if state.get('owner'): announce(state, jobs)   # 새 대본 먼저 알려야 사진이 그 대본으로 들어감
        covers_request(state, jobs); reupload_request(state, jobs); notice(state); proposal(state); weekly_quiz(state, jobs)
        try:
            handle_updates(state, jobs)
        except Exception as e:   # 시작하자마자 텔레그램 연결이 끊겨도(502·reset) 죽지 않고 반복에서 다시 받음
            print('first getUpdates failed', repr(e)[:300])
        if state.get('owner'):
            announce(state, jobs)
            render_ready(state, jobs)
            publish_due(state, jobs)
            try:
                yt_playlist_catchup(state, jobs)   # 시작할 때 한 번: 재생목록에 안 넣은 영상 정리
            except Exception as e:
                print('yt playlist catchup error', repr(e)[:300])
            try:
                meta_backlog(state, jobs)
            except Exception as e:
                print('meta backlog error', repr(e)[:300])
            persist(state)
            last_sync = time.time()
            errors = 0
            while time.time() - START < LISTEN and busy(state):
                try:
                    before = json.dumps(state['jobs'], sort_keys=True)
                    handle_updates(state, jobs, poll=25)
                    render_ready(state, jobs)
                    publish_due(state, jobs)
                    weekly_quiz(state, jobs)
                    kkuk_kick()
                    if json.dumps(state['jobs'], sort_keys=True) != before or time.time() - last_sync > 120:
                        persist(state); last_sync = time.time()
                        jobs = load_jobs(); prune(state, jobs); announce(state, jobs); covers_request(state, jobs); reupload_request(state, jobs); notice(state); proposal(state)
                        if os.path.exists(META_REQ):   # 깨어 있는 동안 올라온 인스타·스레드 요청도 바로
                            try: meta_backlog(state, jobs)
                            except Exception as e: print('meta backlog error', repr(e)[:300])
                    errors = 0
                except Exception as e:   # 텔레그램 502 같은 일시적 오류로 봇이 죽지 않게
                    errors += 1
                    print('loop error', repr(e)[:300])
                    time.sleep(min(60, 5 * errors))
            if busy(state) and time.time() - START >= LISTEN:
                wake_again()
    except Exception:
        if state.get('owner') and busy(state): wake_again()   # 예상 못한 오류로 끝나도 다음 실행을 불러둠
        raise
    finally:
        save(state)


def save(state):
    json.dump(state, open(STATE_PATH, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
