"""꾹멈춰 자동화: 새 작업 만들기(new) · 인스타 릴스 올리기(upload).

- new: kkuk/state.json 을 보고 다음 번호 작업 파일을 kkuk/jobs/ 에 만든다.
  배경은 Poly Haven 하늘 HDRI 중 아직 안 쓴 것(API가 안 되면 아래 FALLBACK 목록), 비행기 색·날아오는 각도·캡션 첫 줄은 무작위.
- upload: 완성 영상을 꾹멈춰 인스타 계정(비밀 KKUK_IG_TOKEN)에만 릴스로 올린다. 스레드에는 안 올린다.
  동네경제학 토큰(IG_TOKEN, meta_tokens.enc)은 건드리지 않는다. 꾹멈춰 토큰은 7일마다 연장해 kkuk/ig_token.enc 에 암호화 보관.
  결과는 텔레그램 결과 창(동네경제학 봇과 같은 창)으로 알린다.
"""
import json, os, random, sys, time, urllib.parse, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import meta  # 영상 임시 공개(host/unhost), HTTP, 암호화 도구만 빌려 쓴다

HERE = Path(__file__).resolve().parent
STATE = HERE / 'state.json'
TOK_FILE = HERE / 'ig_token.enc'
THREE = 'https://raw.githubusercontent.com/mrdoob/three.js/dev/examples/textures/equirectangular/'
# Poly Haven API 가 안 될 때 쓸 배경 (three.js 저장소에 작은 사본이 있는 것만)
FALLBACK = {
    'blouberg_sunrise_2': 'blouberg_sunrise_2_1k.hdr',
    'venice_sunset': 'venice_sunset_1k.hdr',
    'quarry_01': 'quarry_01_1k.hdr',
    'spruit_sunrise': 'spruit_sunrise_1k.hdr',
    'pedestrian_overpass': 'pedestrian_overpass_1k.hdr',
    'san_giuseppe_bridge': 'san_giuseppe_bridge_2k.hdr',
}
LIVERIES = [  # 꼬리·띠 색
    [0.05, 0.18, 0.55], [0.75, 0.05, 0.08], [0.02, 0.45, 0.30], [0.95, 0.45, 0.02],
    [0.35, 0.10, 0.55], [0.02, 0.55, 0.75], [0.10, 0.10, 0.12], [0.85, 0.65, 0.05],
]
HOOKS = ['상위 1%만 멈출 수 있다 ✈️', '한 번에 멈추면 진짜 고수 ✈️', '이거 멈추는 사람 거의 없음 ✈️',
         '몇 번 만에 성공했어? ✈️', '눈 깜빡이면 놓친다 ✈️']
TAGS = '#반사신경 #타이밍게임 #멈춰챌린지 #반사신경테스트 #pausechallenge'


def load_state():
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {'next': 1, 'used_bg': [], 'posts': []}


def save_state(s):
    STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


def _sky_pool():
    """Poly Haven 하늘·야외 HDRI 이름들. 밤·실내는 뺀다 (비행기가 안 보임)."""
    try:
        req = urllib.request.Request('https://api.polyhaven.com/assets?t=hdris', headers={'User-Agent': 'kkuk-bot'})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        names = [k for k, v in data.items() if {'skies', 'outdoor'} & set(v.get('categories', []))
                 and not {'night', 'indoor', 'studio'} & set(v.get('categories', []))]
        if names: return names, True
    except Exception as e:
        print('polyhaven api 실패, 기본 목록 사용:', repr(e)[:200])
    return list(FALLBACK), False


def new_job():
    s = load_state()
    names, online = _sky_pool()
    fresh = [n for n in names if n not in s['used_bg']] or names
    bg = random.choice(fresh)
    n = s['next']
    job = {
        'id': f'{n:03d}',
        'title': '비행기가 선에 딱 들어올 때',
        'model': {'procedural': 'airplane', 'livery': random.choice(LIVERIES), 'length_m': 38},
        'background': {'polyhaven': bg, 'rotation_deg': random.randrange(0, 360, 15)},
        'motion': {
            'duration_s': 4.5, 'start_s': 0.0, 'pass_s': 3.8,
            'from': [random.choice([-1, 1]) * random.randint(0, 14), 330, random.randint(10, 26)],
            'to': [0, -20, 6], 'target_distance_m': 55.0,
            'rotation': {'pitch': [-3, -3], 'roll': random.choice([-4, -3, 3, 4]), 'yaw': [2, -2]},
        },
        'text': {'perfect': 'PERFECT!'},
        'caption': f'{random.choice(HOOKS)}\n비행기가 빨간 선에 딱 들어올 때 화면을 꾹 눌러 보세요.\n'
                   f'성공하면 댓글에 "꾹" 남기기!\n\n{TAGS}\n\n배경: Poly Haven (CC0)',
    }
    if bg in FALLBACK: job['background']['fallback_url'] = THREE + FALLBACK[bg]
    path = HERE / 'jobs' / f'{n:03d}_비행기_{bg}.json'
    path.write_text(json.dumps(job, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    s['next'] = n + 1
    s['used_bg'].append(bg)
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


def telegram(text):
    tok = os.environ.get('TELEGRAM_BOT_TOKEN', '').strip()
    try:
        st = json.load(open(HERE.parent / 'state.json', encoding='utf-8'))
        chat = st.get('notify') or st.get('owner')
    except Exception:
        chat = None
    print(text)
    if not (tok and chat): return
    try:
        urllib.request.urlopen(f'https://api.telegram.org/bot{tok}/sendMessage',
                               urllib.parse.urlencode({'chat_id': chat, 'text': text}).encode(), timeout=30)
    except Exception as e:
        print('telegram 실패', repr(e)[:200])


def caption_for_ig(caption, limit=5):
    """해시태그 5개까지 (인스타 제한)."""
    tags = []
    for w in caption.split():
        if w.startswith('#') and w not in tags: tags.append(w)
    lines = [l for l in caption.splitlines() if not l.strip().startswith('#')]
    body = '\n'.join(lines).strip()
    credit = ''
    if body.splitlines() and body.splitlines()[-1].startswith('배경:'):
        credit = body.splitlines()[-1]; body = '\n'.join(body.splitlines()[:-1]).rstrip()
    return '\n\n'.join(x for x in (body, ' '.join(tags[:limit]), credit) if x)[:2200]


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
        c = meta._post(f'{base}/{uid}/media', media_type='REELS', video_url=url, caption=caption_for_ig(job['caption']),
                       share_to_feed='true', access_token=tok)['id']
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
    s['posts'].append({'id': job['id'], 'bg': job['background'].get('polyhaven'), 'link': link, 'at': time.strftime('%Y-%m-%d %H:%M')})
    save_state(s)
    telegram(f'✈️ Mr. Airplane {job["id"]} 인스타 릴스 올림\n{link}')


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
