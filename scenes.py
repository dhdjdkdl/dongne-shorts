"""동네경제학 장면 틀 (1080x1920 세로 영상).

job JSON의 각 segment에 "scene": {"type": ...} 으로 지정한다.
type 목록: photo, card, compare, bars, list, flow, big, steps
"""
import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
NAVY, PANEL, CREAM = (11, 18, 38), (26, 35, 64), (245, 242, 234)
YEL, ORG, GRAY = (255, 210, 63), (180, 80, 26), (169, 179, 204)
GREEN, RED, MUTE, WHITE = (40, 150, 90), (200, 60, 60), (91, 100, 128), (255, 255, 255)
MT, MB = 380, 1730          # 가운데 그림 영역
HERE = os.path.dirname(os.path.abspath(__file__))
_fc = {}

def F(w, s):
    k = (w, s)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(os.path.join(HERE, 'fonts', f'NotoSansKR-{w}.otf'), s)
    return _fc[k]

COLORS = {'red': RED, 'green': GREEN, 'navy': NAVY, 'yellow': YEL, 'orange': ORG, 'gray': MUTE}
def col(c, default=NAVY): return COLORS.get(c, default) if c else default

def ctext(d, y, t, f, fill, x=W // 2):
    w = d.textlength(t, font=f); d.text((x - w / 2, y), t, font=f, fill=fill)

def fit(d, t, weight, size, maxw):
    while size > 24 and d.textlength(t, font=F(weight, size)) > maxw: size -= 2
    return F(weight, size)

def base(title, channel, dark):
    im = Image.new('RGB', (W, H), NAVY); d = ImageDraw.Draw(im)
    cw = d.textlength(channel, font=F('Bold', 36))
    x0 = (W - cw - 32) / 2
    d.ellipse((x0, 62, x0 + 18, 80), fill=YEL)
    d.text((x0 + 32, 46), channel, font=F('Bold', 36), fill=GRAY)
    ctext(d, 112, title[0], fit(d, title[0], 'Black', 84, 1000), WHITE)
    ctext(d, 222, title[1], fit(d, title[1], 'Black', 84, 1000), YEL)
    d.rectangle((0, MT, W, MB), fill=PANEL if dark else CREAM)
    return im, d

def chip(d, text):
    w = d.textlength(text, font=F('Black', 36)) + 48
    d.rectangle((0, MT, w, MT + 62), fill=YEL); d.text((24, MT + 6), text, font=F('Black', 36), fill=NAVY)

def subtitle(im, text, y=1380):
    d = ImageDraw.Draw(im); f = F('Bold', 58)
    lines = text.split('\n')
    bw = max(d.textlength(l, font=f) for l in lines) + 72; bh = len(lines) * 84 + 40
    ov = Image.new('RGBA', (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    od.rounded_rectangle(((W - bw) / 2, y, (W + bw) / 2, y + bh), radius=22, fill=(11, 18, 38, 236))
    im = Image.alpha_composite(im.convert('RGBA'), ov).convert('RGB')
    d = ImageDraw.Draw(im)
    for i, l in enumerate(lines): ctext(d, y + 18 + i * 84, l, f, WHITE)
    return im

# ---------------- 장면 틀 ----------------
def s_photo(im, d, s, ctx):
    path = s['img'] if os.path.isabs(s['img']) else os.path.join(ctx['img_dir'], s['img'])
    src = Image.open(path).convert('RGB'); tw, th = W, MB - MT
    r = max(tw / src.width, th / src.height)
    src = src.resize((int(src.width * r) + 1, int(src.height * r) + 1), Image.LANCZOS)
    l, t = (src.width - tw) // 2, (src.height - th) // 2
    im.paste(src.crop((l, t, l + tw, t + th)), (0, MT))

def s_card(im, d, s, ctx):
    """lines: [["작은 글", false], ["큰 글", true], ...] (2~3줄)"""
    d.rounded_rectangle((90, 560, 990, 1060), radius=36, fill=NAVY, outline=YEL, width=6)
    lines = s['lines']; ys = {1: [760], 2: [680, 830], 3: [630, 770, 900]}[len(lines)]
    for (t, big), y in zip(lines, ys):
        ctext(d, y, t, fit(d, t, 'Black', 90 if big else 64, 840), YEL if big else WHITE)

def s_compare(im, d, s, ctx):
    """top(선택), left/right: {title, mark(큰 글자), sub, good(bool)}"""
    y0 = 430
    if s.get('top'):
        d.rounded_rectangle((300, 430, 780, 560), radius=18, fill=WHITE, outline=NAVY, width=5)
        ctext(d, 455, s['top'], fit(d, s['top'], 'Black', 48, 440), RED); y0 = 640
    for x, side in ((300, s['left']), (780, s['right'])):
        c = GREEN if side.get('good') else RED
        d.rounded_rectangle((x - 210, y0, x + 210, y0 + 480), radius=28, fill=WHITE, outline=c, width=8)
        ctext(d, y0 + 40, side['title'], fit(d, side['title'], 'Black', 52, 380), NAVY, x)
        ctext(d, y0 + 150, side.get('mark', ''), fit(d, side.get('mark', ''), 'Black', 150, 380), c, x)
        ctext(d, y0 + 380, side.get('sub', ''), fit(d, side.get('sub', ''), 'Bold', 40, 380), c, x)

def s_bars(im, d, s, ctx):
    """heading, items: [{label, value(0~1), hi(bool)}], note"""
    y = 430
    if s.get('heading'):
        d.text((100, y), s['heading'], font=fit(d, s['heading'], 'Black', 60, 880), fill=NAVY); y += 110
    for it in s['items']:
        d.text((100, y), it['label'], font=fit(d, it['label'], 'Bold', 42, 880), fill=NAVY)
        w = max(60, int(880 * float(it.get('value', 1))))
        d.rounded_rectangle((100, y + 60, 100 + w, y + 130), radius=14, fill=YEL if it.get('hi') else NAVY, outline=NAVY, width=5)
        y += 180
    if s.get('note'):
        d.text((100, y + 10), s['note'], font=fit(d, s['note'], 'Black', 48, 880), fill=col(s.get('note_color'), NAVY))

def s_list(im, d, s, ctx):
    """heading, items: [문자열], hi_from(이 번호부터 강조색), box(bool)"""
    y = 440
    if s.get('heading'):
        d.text((100, y), s['heading'], font=fit(d, s['heading'], 'Black', 60, 880), fill=NAVY); y += 120
    hi = s.get('hi_from', 99)
    d.rounded_rectangle((90, y - 20, 990, y + len(s['items']) * 110 + 20), radius=26, fill=WHITE, outline=YEL, width=6)
    for i, t in enumerate(s['items']):
        d.text((140, y + i * 110), t, font=fit(d, t, 'Black', 58, 800), fill=RED if i >= hi else NAVY)

def s_flow(im, d, s, ctx):
    """steps: [문자열 2~4개] → 화살표로 연결, note"""
    steps = s['steps']; n = len(steps); bw = int(880 / n) - 40
    xs = [100 + (i + 0.5) * 880 / n for i in range(n)]
    for i, (x, t) in enumerate(zip(xs, steps)):
        hi = i == s.get('hi', 0)
        d.rounded_rectangle((x - bw / 2, 520, x + bw / 2, 760), radius=28, fill=YEL if hi else WHITE, outline=NAVY, width=6)
        ctext(d, 610, t, fit(d, t, 'Black', 50, bw - 20), NAVY, x)
        if i < n - 1:
            a, b = x + bw / 2 + 6, xs[i + 1] - bw / 2 - 6
            d.line((a, 640, b - 18, 640), fill=NAVY, width=8); d.polygon([(b - 28, 620), (b, 640), (b - 28, 660)], fill=NAVY)
    if s.get('note'):
        d.rounded_rectangle((160, 900, 920, 1080), radius=28, fill=YEL, outline=NAVY, width=6)
        ctext(d, 960, s['note'], fit(d, s['note'], 'Black', 52, 720), NAVY)

def s_big(im, d, s, ctx):
    """label, value(큰 글자), color, sub"""
    ctext(d, 520, s.get('label', ''), fit(d, s.get('label', ''), 'Bold', 52, 900), NAVY)
    ctext(d, 620, s['value'], fit(d, s['value'], 'Black', 200, 900), col(s.get('color'), RED))
    if s.get('sub'): ctext(d, 920, s['sub'], fit(d, s['sub'], 'Black', 52, 900), NAVY)

def s_steps(im, d, s, ctx):
    """번호 매긴 핵심 요약: items: [문자열 2~4개], heading"""
    y = 440
    if s.get('heading'):
        ctext(d, y, s['heading'], fit(d, s['heading'], 'Black', 60, 900), NAVY); y += 130
    for i, t in enumerate(s['items']):
        d.ellipse((110, y, 200, y + 90), fill=YEL, outline=NAVY, width=5)
        ctext(d, y + 8, str(i + 1), F('Black', 56), NAVY, 155)
        d.text((230, y + 12), t, font=fit(d, t, 'Black', 54, 740), fill=NAVY); y += 140

TYPES = {'photo': (s_photo, True), 'card': (s_card, True), 'compare': (s_compare, False), 'bars': (s_bars, False),
         'list': (s_list, False), 'flow': (s_flow, False), 'big': (s_big, False), 'steps': (s_steps, False)}

def render_scene(scene, sub, ctx):
    fn, dark = TYPES[scene['type']]
    dark = scene.get('dark', dark)
    im, d = base(ctx['title'], ctx['channel'], dark)
    fn(im, d, scene, ctx)
    if scene.get('chip'): chip(ImageDraw.Draw(im), scene['chip'])
    return subtitle(im, sub)
