"""꾹멈춰 자동화: 새 작업 만들기(new) · 인스타 릴스 올리기(upload).

- new: kkuk/state.json 을 보고 덜 사용한 기체와 그 기체에 어울리는 배경으로 다음 작업을 만든다.
- upload: 완성 영상을 꾹멈춰 인스타 계정(비밀 KKUK_IG_TOKEN)에만 릴스로 올린다. 스레드에는 안 올린다.
  동네경제학 토큰(IG_TOKEN, meta_tokens.enc)은 건드리지 않는다. 꾹멈춰 토큰은 7일마다 연장해 kkuk/ig_token.enc 에 암호화 보관.
  결과는 Mr. Airplane 전용 텔레그램 봇으로 알린다.
"""
import json, math, os, random, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import meta  # 영상 임시 공개(host/unhost), HTTP, 암호화 도구만 빌려 쓴다
from reel_job import CHALLENGE_TEXT, asset_credits, background_catalog, challenge_caption, job_caption, needs_ai_label
from telegram_bot import notify as telegram

HERE = Path(__file__).resolve().parent
STATE = HERE / 'state.json'
TOK_FILE = HERE / 'ig_token.enc'
AIRCRAFT = HERE / 'aircraft.json'
# 댓글 유도: 숫자 하나만 쓰면 되게. 가끔 친구 태그 문구를 섞는다.
CAPTION_HOOK = 'Stopped it on try #__? Drop your number. ✈️'
CAPTION_CTAS = ['Comment your number 👇'] * 3 + ["Tag a friend who can't stop it 👀"]
SCREEN_HOOKS = ['ONLY 3% CAN STOP IT', 'MOST PEOPLE MISS THIS', 'CAN YOU DO IT FIRST TRY?', 'BET YOU CAN\'T STOP IT']
SCREEN_CTAS = ['How many tries did it take?\nComment a number ↓'] * 3 + ["Tag a friend who\ncan't stop it ↓"]


def load_state():
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {'next': 1, 'used_bg': [], 'posts': []}


def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


PRIORITY_COUNTRIES = ('USA',)   # 2026-12-15 사용자: 한국 말고 미국 배경을 먼저 (해외 시청자 겨냥)


def priority_backgrounds(allowed):
    registered = background_catalog()
    return [name for name in allowed or [] if registered.get(name, {}).get('country') in PRIORITY_COUNTRIES]


def choose_background(variant, allowed, used_aircraft, used_bg):
    registered = background_catalog()
    if not allowed or any(name not in registered for name in allowed):
        raise ValueError(f'{variant}: aircraft.json의 배경 후보를 등록된 PNG 파일로 지정하세요')
    allowed = priority_backgrounds(allowed) or allowed
    recent = used_bg[-1] if used_bg else None
    candidates = [name for name in allowed if name != recent] or allowed

    # Older states have background entries from before aircraft history was added.
    paired = zip(reversed(used_aircraft), reversed(used_bg))
    pair_uses = Counter(name for aircraft, name in paired if aircraft == variant)
    total_uses = Counter(used_bg)
    chosen = min(candidates, key=lambda name: (pair_uses[name], total_uses[name]))
    return registered[chosen]


def vary_png(background):
    """같은 PNG도 매번 다르게: 좌우 뒤집기(실제 도시는 제외), 확대·좌우 위치, 색감."""
    real = background.get('category') == 'real_city'
    zoom = random.choice((1.0, 1.06, 1.12))
    return {'flip': (not real) and random.random() < .5, 'zoom': zoom,
            'pan': round(random.random(), 2) if zoom > 1 else .5,
            'tone': random.choice((None, 'warm', 'cool', 'dusk', 'haze'))}


def choose_aircraft(used):
    catalog = json.loads(AIRCRAFT.read_text(encoding='utf-8'))
    recent = used[-1] if used else None
    candidates = [key for key in catalog if key != recent] or list(catalog)
    # 우선 나라(미국) 배경이 있는 기체를 먼저 쓴다
    candidates = [key for key in candidates if priority_backgrounds(catalog[key].get('backgrounds'))] or candidates
    fewest = min(used.count(key) for key in candidates)
    variant = random.choice([key for key in candidates if used.count(key) == fewest])
    return variant, catalog[variant]


def flight_style(side, target):
    """실제 비행기처럼 자연스러운 변화만 무작위로: 곧게 / 최종 접근선으로 돌아 들어오기, 약한 감속."""
    style = {'ease': random.choice((0, 0, .1, .2))}
    if random.random() < .5:
        sign = side or random.choice((-1, 1))
        style['curve'] = {'offset_m': sign * random.randint(6, 16), 'until': round((330 - target * .97) / 350, 2), 'bank_deg': random.randint(10, 15)}
    return style


def new_job():
    s = load_state()
    used_aircraft = s.setdefault('used_aircraft', [])
    queue = s.setdefault('bg_queue', [])   # 사용자가 다음 편 배경을 정해 둔 순서 (예: ["sydney.png"])
    catalog = json.loads(AIRCRAFT.read_text(encoding='utf-8'))
    registered = background_catalog()
    # 2026-12-15 사용자: 배경마다 기체를 정하지 말고 기체는 매번 무작위(직전 기체 제외), 배경은 미국 우선·덜 쓴 것
    if queue:
        background = dict(registered[queue.pop(0)])
    else:
        names = list(registered)
        recent_bg = s['used_bg'][-1] if s['used_bg'] else None
        pool = priority_backgrounds(names) or names
        pool = [n for n in pool if n != recent_bg] or pool
        uses = Counter(s['used_bg'])
        fewest = min(uses[n] for n in pool)
        background = dict(registered[random.choice([n for n in pool if uses[n] == fewest])])
    recent = used_aircraft[-1] if used_aircraft else None
    variant = random.choice([k for k in catalog if k != recent] or list(catalog))
    aircraft = catalog[variant]
    background['variation'] = vary_png(background)
    target = aircraft['target_distance_m']
    height_factor = target / 62
    # 경로도 매번 무작위, 직전 편과 다른 모양(정면/왼쪽/오른쪽 × 곧게/돌아 들어오기)
    for _ in range(30):
        side = random.choice((-1, 0, 1))
        style = flight_style(side, target)
        shape = f"{side}:{'curve' if 'curve' in style else 'straight'}"
        if shape != s.get('last_path'): break
    s['last_path'] = shape
    approach = random.randint(*aircraft['approach_deg'])
    side_slope = side * math.tan(math.radians(approach))
    # Pass near the middle of the camera view at the selected model's target distance.
    crossing_y = target * .97
    start_x = round((330 - crossing_y) * side_slope, 1)
    end_x = round((-20 - crossing_y) * side_slope, 1)
    # 속도: 4.5초 한 바퀴(영상은 3번 반복) 안에서 정답 시점이 너무 이르거나 늦지 않게
    pass_s = round(random.uniform(3.5, 4.1), 2)
    n = s['next']
    job = {
        'id': f'{n:03d}',
        'title': CHALLENGE_TEXT['top'],
        'model': {'procedural': 'airplane', 'variant': variant, 'livery': aircraft['livery'],
                  'length_m': aircraft['length_m'], 'gear_down': False},
        'background': background,
        'motion': {
            'duration_s': 4.5, 'start_s': 0.0, 'pass_s': pass_s,
            'from': [start_x, 330, round(26 * height_factor, 1)],
            'to': [end_x, -20, round(14 * height_factor, 1)], 'target_distance_m': target,
            'rotation': {'roll': side * random.randint(6, 10)},
            **style,
        },
        'text': CHALLENGE_TEXT | {'hook': random.choice(SCREEN_HOOKS), 'cta': random.choice(SCREEN_CTAS)},
        'caption': challenge_caption(CAPTION_HOOK, random.choice(CAPTION_CTAS)),
    }
    bg_name = Path(background['png']).stem
    path = HERE / 'jobs' / f'{n:03d}_비행기_{bg_name}.json'
    with path.open('x', encoding='utf-8') as output:
        output.write(json.dumps(job, ensure_ascii=False, indent=2) + '\n')
    s['next'] = n + 1
    s['used_bg'].append(background['png'])
    used_aircraft.append(variant)
    save_state(s)
    print(path.name)
    return path


# ---------- 꾹멈춰 인스타 토큰 (동네경제학과 따로) ----------
def _seed(): return os.environ.get('KKUK_IG_TOKEN', '').strip()


def token(say):
    seed = _seed()
    if not seed: return ''
    t = {'ig': seed, 'at': 0}
    if TOK_FILE.exists() and meta._key():
        try:
            saved = json.loads(meta._crypt(TOK_FILE.read_bytes(), True))
            if saved.get('seed') == seed[-12:] and saved.get('ig'): t = {'ig': saved['ig'], 'at': saved.get('at', 0)}
        except Exception as e:
            print('kkuk token file unreadable', repr(e)[:200])
    if not t['at']:
        t['at'] = time.time()   # 막 받은 토큰은 24시간 지나야 연장 가능
    elif time.time() - t['at'] > 7 * 86400 and t['ig'].startswith('IG'):
        try:
            t['ig'] = meta._get(f'{meta.IG}/refresh_access_token', grant_type='ig_refresh_token', access_token=t['ig'])['access_token']
            t['at'] = time.time()
        except Exception as e:
            say(f'⚠️ 꾹멈춰 인스타 토큰 연장 실패: {repr(e)[:200]}\n만료되기 전에 새 토큰을 KKUK_IG_TOKEN 에 넣어 주세요.')
    if meta._key():
        TOK_FILE.write_bytes(meta._crypt(json.dumps({**t, 'seed': seed[-12:]}).encode(), False))
    return t['ig']


def caption_for_ig(caption, limit=5, *, credits=()):
    """해시태그 5개까지 (인스타 제한)."""
    tags = []
    for w in caption.split():
        if w.startswith('#') and w not in tags: tags.append(w)
    lines = [l for l in caption.splitlines() if not l.strip().startswith('#')]
    body = '\n'.join(lines).strip()
    credit = ''
    body_lines = body.splitlines()
    if body_lines and body_lines[-1].startswith(('Background:', '배경:')):
        credit = body_lines.pop()
        body = '\n'.join(body_lines).rstrip()
    footer = '\n\n'.join(x for x in (' '.join(tags[:limit]), credit, *credits) if x)
    if not footer:
        return body[:2200]
    body = body[:max(0, 2198 - len(footer))].rstrip()
    return '\n\n'.join(x for x in (body, footer) if x)[:2200]


def upload(job_path, video):
    job = json.loads(Path(job_path).read_text(encoding='utf-8'))
    tok = token(telegram)
    if not tok:
        print('KKUK_IG_TOKEN 없음 → 업로드 건너뜀'); return
    name = f'kkuk_{job["id"]}_{int(time.time())}.mp4'
    url, asset = meta.host(str(video), name)
    try:
        if tok.startswith('IG'):
            me = meta._get(f'{meta.IG}/me', fields='user_id,username', access_token=tok); base, uid = meta.IG, me['user_id']
        else:
            uid = os.environ.get('KKUK_IG_USER_ID', '').strip() or '17841464632073897'   # mister.airplane (공개 id)
            base, me = meta.FB, {'username': 'mister.airplane'}
        caption = caption_for_ig(job_caption(job), credits=asset_credits(job))
        ai_label = {'is_ai_generated': 'true'} if needs_ai_label(job) else {}
        c = meta._post(f'{base}/{uid}/media', media_type='REELS', video_url=url, caption=caption,
                       share_to_feed='true', access_token=tok, **ai_label)['id']
        meta._wait(f'{base}/{c}', tok, 'status_code', ('FINISHED',), ('ERROR', 'EXPIRED'))
        mid = meta._post(f'{base}/{uid}/media_publish', creation_id=c, access_token=tok)['id']
        try: link = meta._get(f'{base}/{mid}', fields='permalink', access_token=tok)['permalink']
        except Exception: link = f'https://www.instagram.com/{me.get("username", "")}/'
    except Exception as e:
        telegram(f'⚠️ Mr. Airplane {job["id"]} 인스타 업로드 실패: {repr(e)[:300]}')
        raise
    finally:
        meta.unhost(asset)
    s = load_state()
    background = job['background']
    s['posts'].append({'id': job['id'], 'bg': background.get('png') or background.get('polyhaven'),
                       'link': link, 'at': time.strftime('%Y-%m-%d %H:%M')})
    save_state(s)
    telegram(f'✈️ Mr. Airplane {job["id"]} 인스타 릴스 올림\n{link}')
    return link


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'new':
        p = new_job()
        if gh := os.environ.get('GITHUB_ENV'):
            open(gh, 'a').write(f'KKUK_JOB=kkuk/jobs/{p.name}\n')
    elif cmd == 'upload':
        upload(sys.argv[2], sys.argv[3])
    else:
        sys.exit('사용법: auto.py new | upload <job.json> <video.mp4>')
