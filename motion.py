"""움직이는 장면 렌더러 (30fps 프레임을 ffmpeg로 바로 보냄).

장면은 '레이어' 여러 개로 쪼개서 미리 그려두고, 프레임마다 등장 애니메이션만 계산해서 겹친다.
- 템플릿 8종(photo, card, compare, bars, list, flow, big, steps): 요소가 차례로 등장, 막대 차오름, 숫자 카운트, 사진 줌
- draw: 영상마다 맞춤 그림 (도형·글자·화살표·사람 아이콘을 JSON으로 직접 배치)
"""
import math, os, re
from PIL import Image, ImageDraw
from scenes import (W, H, NAVY, PANEL, CREAM, YEL, ORG, GRAY, GREEN, RED, MUTE, WHITE, MT, MB, F, fit)

FPS = 30
MH = MB - MT  # 그림 영역 높이 1350
PALETTE = {'navy': NAVY, 'panel': PANEL, 'cream': CREAM, 'yellow': YEL, 'orange': ORG, 'gray': GRAY,
           'green': GREEN, 'red': RED, 'mute': MUTE, 'white': WHITE, 'blue': (52, 110, 200),
           'sky': (150, 195, 240), 'pink': (235, 120, 150), 'black': (0, 0, 0), 'light': (225, 221, 210)}


def C(c, default=NAVY):
    if c is None: return default
    if isinstance(c, (list, tuple)): return tuple(c)
    if isinstance(c, str) and c.startswith('#') and len(c) == 7:
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))
    return PALETTE.get(c, default)


def ease(q): return 1 - (1 - q) ** 3
def back(q, s=1.70158): q -= 1; return 1 + (s + 1) * q ** 3 + s * q ** 2


# ---------------------------------------------------------------- 레이어
class Layer:
    """img: RGBA 조각, (x, y): 프레임 위 위치. at: 블록 시작 기준 등장 시각(초)."""
    def __init__(self, img, x, y, at=0.0, anim='fade', dur=0.35, dyn=None):
        self.img, self.x, self.y, self.at, self.anim, self.dur, self.dyn = img, x, y, at, anim, dur, dyn
        self.until = None  # 이 시각부터 사라짐 (자막)

    def active(self, t):  # 지금 모양이 바뀌는 중인지
        return self.dyn is not None or (self.at <= t < self.at + self.dur and self.anim != 'none')

    def visible(self, t): return t >= self.at and (self.until is None or t < self.until)

    def draw(self, frame, t):
        if not self.visible(t): return
        q = 1.0 if self.dur <= 0 else min(1.0, (t - self.at) / self.dur)
        if self.dyn is not None:
            img, x, y = self.dyn(t - self.at, q)
            if img is not None: _paste(frame, img, x, y)
            return
        img, x, y = self.img, self.x, self.y
        if q < 1 and self.anim != 'none':
            a = self.anim; e = ease(q)
            if a == 'fade':
                img = _alpha(img, e)
            elif a == 'slide':
                img = _alpha(img, e); y = y + int((1 - e) * 46)
            elif a == 'slide_left':
                img = _alpha(img, e); x = x - int((1 - e) * 120)
            elif a == 'pop':
                s = max(0.05, 0.75 + 0.25 * back(q))
                nw, nh = max(1, int(img.width * s)), max(1, int(img.height * s))
                cx, cy = x + img.width / 2, y + img.height / 2
                img = _alpha(img.resize((nw, nh), Image.BILINEAR), min(1, q * 2.5))
                x, y = int(cx - nw / 2), int(cy - nh / 2)
            elif a == 'wipe':  # 왼쪽 → 오른쪽으로 드러남
                w = max(1, int(img.width * e)); img = img.crop((0, 0, w, img.height))
            elif a == 'wipe_up':  # 아래 → 위로 드러남
                h = max(1, int(img.height * e)); img = img.crop((0, img.height - h, img.width, img.height)); y = y + (self.img.height - h)
        _paste(frame, img, x, y)


def _alpha(img, k):
    if k >= 0.999: return img
    a = img.getchannel('A').point(lambda v: int(v * k))
    out = img.copy(); out.putalpha(a); return out


def _paste(frame, img, x, y):
    frame.paste(img, (int(x), int(y)), img if img.mode == 'RGBA' else None)


def make_layer(drawfn, at=0.0, anim='fade', dur=0.35):
    """전체 크기 투명 캔버스에 그린 뒤, 그린 부분만 잘라 레이어로 만든다."""
    cv = Image.new('RGBA', (W, H), (0, 0, 0, 0)); drawfn(ImageDraw.Draw(cv))
    bb = cv.getbbox()
    if not bb: return None
    return Layer(cv.crop(bb), bb[0], bb[1], at, anim, dur)


def ctext(d, y, t, f, fill, x=W // 2):
    w = d.textlength(t, font=f); d.text((x - w / 2, y), t, font=f, fill=fill)


# ---------------------------------------------------------------- 공통 바탕·자막·칩
def base_frame(title, channel, dark):
    """안쪽 캔버스(옛 좌표계 그대로). 제목은 finalize 에서 새 자리에 그린다."""
    im = Image.new('RGB', (W, H), NAVY); d = ImageDraw.Draw(im)
    d.rectangle((0, MT, W, MB), fill=PANEL if dark else CREAM)
    return im


# 화면 배치 (2026-12 수정): 인스타 프로필 3:4 잘림(위아래 240px)·릴스 위쪽 UI를 피해
# 제목을 아래로 내리고, 그림 영역(1080x1350 좌표 그대로)을 조금 줄여서 그 아래에 붙인다.
TITLE_Y, TITLE_SIZE, PANEL_TOP, PANEL_SCALE = (262, 356), 76, 492, 0.91
PW, PH = round(W * PANEL_SCALE), round(MH * PANEL_SCALE)


SERIES_RED = (224, 36, 46)


def series_badge(d, cx, y, h, series, sizes=(58, 40, 56)):
    """기업 시리즈 배지: 빨간 알약 안에 "토요타(크게) 편(작게) 1(노랑)". cx 가운데, y 위쪽. 너비를 돌려준다."""
    fn, fs, fe = F('Black', sizes[0]), F('Bold', sizes[1]), F('Black', sizes[2])
    parts = [(str(series['name']), fn, WHITE), (' 편 ', fs, WHITE), (str(series['ep']), fe, YEL)]
    pad = h * 0.45; tw = sum(d.textlength(t, font=f) for t, f, _ in parts) + 6
    x = cx - (tw + pad * 2) / 2
    d.rounded_rectangle((x, y, x + tw + pad * 2, y + h), radius=h // 2, fill=C(series.get('color'), SERIES_RED))
    x += pad; base = y + h / 2 + sizes[0] * 0.36
    for i, (t, f, c) in enumerate(parts):
        d.text((x, base), t, font=f, fill=c, anchor='ls'); x += d.textlength(t, font=f) + (6 if i == 0 else 0)
    return tw + pad * 2


def header_frame(title, channel, series=None):
    im = Image.new('RGB', (W, H), NAVY); d = ImageDraw.Draw(im)
    if series:  # 기업 시리즈: 채널명 옆에 큰 배지 (대본 JSON의 "series")
        fc = F('Bold', 30); cw = d.textlength(channel, font=fc)
        bw = series_badge(ImageDraw.Draw(Image.new('RGB', (1, 1))), -5000, 0, 84, series); x0 = (W - (cw + 22 + bw)) / 2
        d.text((x0, 182), channel, font=fc, fill=GRAY); series_badge(d, x0 + cw + 22 + bw / 2, 150, 84, series)
    else:
        cw = d.textlength(channel, font=F('Bold', 34)); x0 = (W - cw - 30) / 2  # 채널명: 썸네일에선 잘려도 되는 자리
        d.ellipse((x0, 196, x0 + 16, 212), fill=YEL); d.text((x0 + 30, 182), channel, font=F('Bold', 34), fill=GRAY)
    ctext(d, TITLE_Y[0], title[0], fit(d, title[0], 'Black', TITLE_SIZE, 1000), WHITE)
    ctext(d, TITLE_Y[1], title[1], fit(d, title[1], 'Black', TITLE_SIZE, 1000), YEL)
    return im


def finalize(header, img):
    out = header.copy()
    out.paste(img.crop((0, MT, W, MB)).resize((PW, PH), Image.BILINEAR), ((W - PW) // 2, PANEL_TOP))
    return out


def subtitle_layer(text, at, y=1380):
    def fn(d):
        f = F('Bold', 58); lines = text.split('\n')
        bw = max(d.textlength(l, font=f) for l in lines) + 72; bh = len(lines) * 84 + 40
        d.rounded_rectangle(((W - bw) / 2, y, (W + bw) / 2, y + bh), radius=22, fill=(11, 18, 38, 236))
        for i, l in enumerate(lines): ctext(d, y + 18 + i * 84, l, f, WHITE)
    return make_layer(fn, at, 'pop', 0.16)


def chip_layer(text, at=0.15):
    def fn(d):
        w = d.textlength(text, font=F('Black', 36)) + 48
        d.rectangle((0, MT, w, MT + 62), fill=YEL); d.text((24, MT + 6), text, font=F('Black', 36), fill=NAVY)
    return make_layer(fn, at, 'slide_left', 0.3)


# ---------------------------------------------------------------- 템플릿 장면
def _times(s, blk, n, start=0.15, gap=0.22):
    """요소 n개의 등장 시각. reveal: "seg" 이면 문장(자막)이 바뀔 때마다 하나씩."""
    if s.get('reveal') == 'seg' and len(blk['seg_starts']) > 1:
        st = blk['seg_starts']
        return [st[min(i, len(st) - 1)] + (0.1 if i else start) for i in range(n)]
    return [start + i * gap for i in range(n)]


def L_photo(s, ctx, blk):
    path = s['img'] if os.path.isabs(s['img']) else os.path.join(ctx['img_dir'], s['img'])
    src = Image.open(path).convert('RGB'); tw, th = W, MH
    z = 1.14; r = max(tw / src.width, th / src.height) * z
    big = src.resize((int(src.width * r) + 2, int(src.height * r) + 2), Image.LANCZOS)
    kb = ctx.setdefault('_kb', 0); mode = s.get('move') or ['in', 'out', 'left', 'right'][kb % 4]; ctx['_kb'] = kb + 1
    D = max(0.5, blk['dur'])

    def dyn(t, q):
        p = min(1.0, t / D); p = p * p * (3 - 2 * p)  # 부드럽게
        if mode == 'in': k = 1 + (z - 1) * p; ox, oy = 0.5, 0.5
        elif mode == 'out': k = z - (z - 1) * p; ox, oy = 0.5, 0.5
        elif mode == 'left': k = z * 0.94; ox, oy = 0.8 - 0.6 * p, 0.5
        else: k = z * 0.94; ox, oy = 0.2 + 0.6 * p, 0.5
        cw = tw * (z / k); ch = th * (z / k)  # 큰 그림에서 잘라낼 크기
        cw, ch = min(cw, big.width), min(ch, big.height)
        l = (big.width - cw) * ox; tp = (big.height - ch) * oy
        return big.resize((tw, th), Image.BILINEAR, box=(l, tp, l + cw, tp + ch)), 0, MT
    return [Layer(None, 0, MT, 0, 'none', 0, dyn=dyn)]


def L_card(s, ctx, blk):
    lines = s['lines']; ys = {1: [760], 2: [680, 830], 3: [630, 770, 900]}[len(lines)]
    out = [make_layer(lambda d: d.rounded_rectangle((90, 560, 990, 1060), radius=36, fill=NAVY, outline=YEL, width=6), 0.05, 'pop', 0.4)]
    ts = _times(s, blk, len(lines), 0.3, 0.25)
    for (t, big), y, at in zip(lines, ys, ts):
        out.append(make_layer(lambda d, t=t, big=big, y=y: ctext(d, y, t, fit(d, t, 'Black', 90 if big else 64, 840), YEL if big else WHITE),
                              at, 'pop' if big else 'slide', 0.35))
    return out


def L_compare(s, ctx, blk):
    out = []; y0 = 430
    if s.get('top'):
        out.append(make_layer(lambda d: (d.rounded_rectangle((300, 430, 780, 560), radius=18, fill=WHITE, outline=NAVY, width=5),
                                         ctext(d, 455, s['top'], fit(d, s['top'], 'Black', 48, 440), RED)), 0.1, 'slide', 0.3))
        y0 = 640
    ts = _times(s, blk, 2, 0.3, 0.45)
    for (x, side), at in zip(((300, s['left']), (780, s['right'])), ts):
        c = GREEN if side.get('good') else RED
        def box(d, x=x, side=side, c=c):
            d.rounded_rectangle((x - 210, y0, x + 210, y0 + 480), radius=28, fill=WHITE, outline=c, width=8)
            ctext(d, y0 + 40, side['title'], fit(d, side['title'], 'Black', 52, 380), NAVY, x)
            ctext(d, y0 + 380, side.get('sub', ''), fit(d, side.get('sub', ''), 'Bold', 40, 380), c, x)
        out.append(make_layer(box, at, 'slide', 0.35))
        out.append(make_layer(lambda d, x=x, side=side, c=c: ctext(d, y0 + 150, side.get('mark', ''), fit(d, side.get('mark', ''), 'Black', 150, 380), c, x),
                              at + 0.25, 'pop', 0.4))
    return out


def L_bars(s, ctx, blk):
    out = []; y = 430
    if s.get('heading'):
        out.append(make_layer(lambda d: d.text((100, 430), s['heading'], font=fit(d, s['heading'], 'Black', 60, 880), fill=NAVY), 0.05, 'slide', 0.3)); y += 110
    ts = _times(s, blk, len(s['items']), 0.3, 0.35)
    for it, at in zip(s['items'], ts):
        out.append(make_layer(lambda d, it=it, y=y: d.text((100, y), it['label'], font=fit(d, it['label'], 'Bold', 42, 880), fill=NAVY), at, 'fade', 0.25))
        w = max(60, int(880 * float(it.get('value', 1))))
        out.append(make_layer(lambda d, it=it, y=y, w=w: d.rounded_rectangle((100, y + 60, 100 + w, y + 130), radius=14,
                                                                             fill=YEL if it.get('hi') else NAVY, outline=NAVY, width=5),
                              at + 0.1, 'wipe', 0.7))
        y += 180
    if s.get('note'):
        out.append(make_layer(lambda d: d.text((100, y + 10), s['note'], font=fit(d, s['note'], 'Black', 48, 880), fill=C(s.get('note_color'))),
                              ts[-1] + 0.8, 'pop', 0.35))
    return out


def L_list(s, ctx, blk):
    out = []; y = 440
    if s.get('heading'):
        out.append(make_layer(lambda d: d.text((100, 440), s['heading'], font=fit(d, s['heading'], 'Black', 60, 880), fill=NAVY), 0.05, 'slide', 0.3)); y += 120
    hi = s.get('hi_from', 99); n = len(s['items'])
    out.append(make_layer(lambda d: d.rounded_rectangle((90, y - 20, 990, y + n * 110 + 20), radius=26, fill=WHITE, outline=YEL, width=6), 0.15, 'fade', 0.3))
    for i, (t, at) in enumerate(zip(s['items'], _times(s, blk, n, 0.35, 0.3))):
        out.append(make_layer(lambda d, t=t, i=i: d.text((140, y + i * 110), t, font=fit(d, t, 'Black', 58, 800), fill=RED if i >= hi else NAVY),
                              at, 'slide_left', 0.35))
    return out


def L_flow(s, ctx, blk):
    steps = s['steps']; n = len(steps); bw = int(880 / n) - 40
    xs = [100 + (i + 0.5) * 880 / n for i in range(n)]; out = []
    ts = _times(s, blk, n, 0.15, 0.45)
    for i, (x, t, at) in enumerate(zip(xs, steps, ts)):
        hi = i == s.get('hi', 0)
        out.append(make_layer(lambda d, x=x, t=t, hi=hi: (d.rounded_rectangle((x - bw / 2, 520, x + bw / 2, 760), radius=28, fill=YEL if hi else WHITE, outline=NAVY, width=6),
                                                         ctext(d, 610, t, fit(d, t, 'Black', 50, bw - 20), NAVY, x)), at, 'pop', 0.35))
        if i < n - 1:
            a, b = x + bw / 2 + 6, xs[i + 1] - bw / 2 - 6
            out.append(make_layer(lambda d, a=a, b=b: (d.line((a, 640, b - 18, 640), fill=NAVY, width=8), d.polygon([(b - 28, 620), (b, 640), (b - 28, 660)], fill=NAVY)),
                                  ts[i + 1] - 0.2 if i + 1 < len(ts) else at + 0.3, 'wipe', 0.25))
    if s.get('note'):
        out.append(make_layer(lambda d: (d.rounded_rectangle((160, 900, 920, 1080), radius=28, fill=YEL, outline=NAVY, width=6),
                                         ctext(d, 960, s['note'], fit(d, s['note'], 'Black', 52, 720), NAVY)), ts[-1] + 0.5, 'slide', 0.35))
    return out


def L_big(s, ctx, blk):
    out = [make_layer(lambda d: ctext(d, 520, s.get('label', ''), fit(d, s.get('label', ''), 'Bold', 52, 900), NAVY), 0.05, 'fade', 0.3)]
    val = str(s['value']); color = C(s.get('color'), RED)
    m = re.match(r'^([^\d]*)([\d,]+(?:\.\d+)?)(.*)$', val)
    num = float(m.group(2).replace(',', '')) if m else None
    if m and num is not None and num >= 10 and '/' not in val:
        pre, suf, comma, dec = m.group(1), m.group(3), ',' in m.group(2), ('.' in m.group(2))
        f = fit(ImageDraw.Draw(Image.new('RGB', (1, 1))), val, 'Black', 200, 900)
        cache = {}

        def dyn(t, q, D=1.0):
            p = ease(min(1.0, t / D)); v = num * p
            s_ = (f'{v:,.1f}' if comma else f'{v:.1f}') if dec else (f'{int(round(v)):,}' if comma else str(int(round(v))))
            txt = pre + s_ + suf
            if txt not in cache:
                cv = Image.new('RGBA', (W, 300), (0, 0, 0, 0)); dd = ImageDraw.Draw(cv); ctext(dd, 0, txt, f, color)
                bb = cv.getbbox(); cache[txt] = (cv.crop(bb), bb[0], bb[1]) if bb else (None, 0, 0)
            img, x, y = cache[txt]
            return img, x, 620 + y
        out.append(Layer(None, 0, 0, 0.25, 'none', 1.0, dyn=lambda t, q: dyn(t, q)))
    else:
        out.append(make_layer(lambda d: ctext(d, 620, val, fit(d, val, 'Black', 200, 900), color), 0.25, 'pop', 0.45))
    if s.get('sub'):
        out.append(make_layer(lambda d: ctext(d, 920, s['sub'], fit(d, s['sub'], 'Black', 52, 900), NAVY), 0.9, 'slide', 0.35))
    return out


def L_steps(s, ctx, blk):
    out = []; y = 440
    if s.get('heading'):
        out.append(make_layer(lambda d: ctext(d, 440, s['heading'], fit(d, s['heading'], 'Black', 60, 900), NAVY), 0.05, 'slide', 0.3)); y += 130
    for i, (t, at) in enumerate(zip(s['items'], _times(s, blk, len(s['items']), 0.3, 0.35))):
        yy = y + i * 140
        out.append(make_layer(lambda d, i=i, yy=yy: (d.ellipse((110, yy, 200, yy + 90), fill=YEL, outline=NAVY, width=5),
                                                    ctext(d, yy + 8, str(i + 1), F('Black', 56), NAVY, 155)), at, 'pop', 0.35))
        out.append(make_layer(lambda d, t=t, yy=yy: d.text((230, yy + 12), t, font=fit(d, t, 'Black', 54, 740), fill=NAVY), at + 0.1, 'slide_left', 0.35))
    return out


# ---------------------------------------------------------------- 맞춤 그림 (draw)
WEIGHTS = {'black': 'Black', 'bold': 'Bold', 'medium': 'Medium'}


def _el_draw(e, ctx, oy):
    """요소 하나를 그리는 함수 반환. 좌표는 그림 영역 기준 (x 0~1080, y 0~1350)."""
    t = e['t']; Y = lambda v: v + oy
    fill, stroke, sw = e.get('fill'), e.get('stroke'), int(e.get('sw', 6))
    fc = C(fill) if fill else None; sc = C(stroke) if stroke else None
    if t == 'rect':
        x, y, w, h = e['x'], e['y'], e['w'], e['h']
        return lambda d: d.rounded_rectangle((x, Y(y), x + w, Y(y + h)), radius=e.get('r', 18), fill=fc, outline=sc, width=sw if sc else 0)
    if t == 'circle':
        x, y, r = e['x'], e['y'], e['r']
        return lambda d: d.ellipse((x - r, Y(y - r), x + r, Y(y + r)), fill=fc, outline=sc, width=sw if sc else 0)
    if t == 'poly':
        pts = [(p[0], Y(p[1])) for p in e['pts']]
        return lambda d: d.polygon(pts, fill=fc, outline=sc, width=sw if sc else 1)
    if t == 'text':
        f = F(WEIGHTS.get(e.get('weight', 'black'), 'Black'), int(e.get('size', 56))); txt = str(e['text'])
        color = C(e.get('color'))
        def fn(d):
            for i, ln in enumerate(txt.split('\n')):
                yy = Y(e['y']) + i * int(f.size * 1.3)
                if e.get('align', 'center') == 'center': ctext(d, yy, ln, f, color, e['x'])
                elif e.get('align') == 'right': d.text((e['x'] - d.textlength(ln, font=f), yy), ln, font=f, fill=color)
                else: d.text((e['x'], yy), ln, font=f, fill=color)
        return fn
    if t == 'label':  # 글자가 들어간 둥근 상자 (x, y = 가운데)
        x, y, w, h = e['x'], e['y'], e.get('w', 300), e.get('h', 120); txt = str(e['text'])
        def fn(d):
            d.rounded_rectangle((x - w / 2, Y(y - h / 2), x + w / 2, Y(y + h / 2)), radius=e.get('r', 24),
                                fill=C(fill, WHITE), outline=C(stroke, NAVY), width=sw)
            lines = txt.split('\n'); size = int(e.get('size', 48)); wt = WEIGHTS.get(e.get('weight', 'black'), 'Black')
            f = F(wt, size)
            while size > 22 and max(d.textlength(l, font=f) for l in lines) > w - 30: size -= 2; f = F(wt, size)
            lh = int(size * 1.25); top = Y(y) - len(lines) * lh / 2 - size * 0.12
            for i, l in enumerate(lines): ctext(d, top + i * lh, l, f, C(e.get('color'), NAVY), x)
        return fn
    if t == 'person':  # 사람 아이콘 (x, y = 발 위치 가운데), s = 크기 배율
        x, y, s = e['x'], e['y'], float(e.get('s', 1)); c = C(e.get('color'), NAVY)
        def fn(d):
            hr = 22 * s
            d.ellipse((x - hr, Y(y - 150 * s), x + hr, Y(y - 150 * s + 2 * hr)), fill=c)
            d.rounded_rectangle((x - 30 * s, Y(y - 100 * s), x + 30 * s, Y(y)), radius=int(22 * s), fill=c)
        return fn
    if t == 'img':
        path = e['src'] if os.path.isabs(e['src']) else os.path.join(ctx['img_dir'], e['src'])
        src = Image.open(path).convert('RGB'); x, y, w, h = e['x'], e['y'], e['w'], e['h']
        r = max(w / src.width, h / src.height); src = src.resize((int(src.width * r) + 1, int(src.height * r) + 1), Image.LANCZOS)
        l, tp = (src.width - w) // 2, (src.height - h) // 2; src = src.crop((l, tp, l + w, tp + h))
        mask = Image.new('L', (w, h), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=e.get('r', 20), fill=255)
        def fn(d):
            d._image.paste(src, (x, Y(y)), mask)
            if sc: d.rounded_rectangle((x, Y(y), x + w, Y(y + h)), radius=e.get('r', 20), outline=sc, width=sw)
        return fn
    raise ValueError(f'draw 요소 종류를 모름: {t}')


def _arrow_layer(e, oy, at, dur, anim):
    """선/화살표: 'draw' 애니메이션이면 선이 그려지듯 늘어난다."""
    pts = [(p[0], p[1] + oy) for p in e['pts']]; c = C(e.get('color')); wd = int(e.get('width', 8))
    head = e['t'] == 'arrow' and e.get('head', True); dash = e.get('dash')
    segs = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]; total = sum(segs) or 1

    def render(frac):
        cv = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(cv)
        left = total * frac; cur = [pts[0]]
        for i, L in enumerate(segs):
            if left <= 0: break
            k = min(1.0, left / L) if L else 1
            p = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k)
            cur.append(p); left -= L
        if dash:
            for a, b in zip(cur, cur[1:]):
                L = math.dist(a, b); n = int(L // (dash * 2)) + 1
                for j in range(n):
                    s0, s1 = j * dash * 2 / L if L else 0, min(1, (j * dash * 2 + dash) / L) if L else 0
                    if s0 >= 1: break
                    d.line([(a[0] + (b[0] - a[0]) * s0, a[1] + (b[1] - a[1]) * s0), (a[0] + (b[0] - a[0]) * s1, a[1] + (b[1] - a[1]) * s1)], fill=c, width=wd)
        elif len(cur) > 1:
            d.line(cur, fill=c, width=wd, joint='curve')
        if head and len(cur) > 1 and frac > 0.02:
            (x1, y1), (x2, y2) = cur[-2], cur[-1]; ang = math.atan2(y2 - y1, x2 - x1); hl = wd * 3.2
            d.polygon([(x2 + math.cos(ang) * hl * 0.4, y2 + math.sin(ang) * hl * 0.4),
                       (x2 - math.cos(ang - 0.5) * hl, y2 - math.sin(ang - 0.5) * hl),
                       (x2 - math.cos(ang + 0.5) * hl, y2 - math.sin(ang + 0.5) * hl)], fill=c)
        bb = cv.getbbox()
        return (cv.crop(bb), bb[0], bb[1]) if bb else (None, 0, 0)

    full = render(1.0)
    if anim != 'draw':
        return Layer(full[0], full[1], full[2], at, anim, dur) if full[0] else None
    steps = {}

    def dyn(t, q):
        if q >= 1: return full
        k = round(ease(q) * 40)  # 40단계로 캐시
        if k not in steps: steps[k] = render(k / 40)
        return steps[k]
    lay = Layer(None, 0, 0, at, 'none', dur, dyn=dyn)
    lay.active = lambda t, lay=lay: lay.at <= t < lay.at + lay.dur
    return lay


def L_draw(s, ctx, blk):
    """맞춤 그림. elements: [{t, ..., at(초) 또는 seg(문장 번호), anim, dur, repeat}]"""
    out = []; auto = 0.1; st = blk['seg_starts']
    for e in s['elements']:
        if 'seg' in e: at = st[min(int(e['seg']), len(st) - 1)] + float(e.get('delay', 0.1))
        elif 'at' in e: at = float(e['at'])
        else: at = auto; auto += 0.12
        rep = e.get('repeat') or {'n': 1}
        for k in range(int(rep.get('n', 1))):
            ee = dict(e); dx, dy = rep.get('dx', 0) * k, rep.get('dy', 0) * k
            for key in ('x',):
                if key in ee: ee[key] = ee[key] + dx
            if 'y' in ee: ee['y'] = ee['y'] + dy
            if 'pts' in ee: ee['pts'] = [[p[0] + dx, p[1] + dy] for p in ee['pts']]
            a = at + k * float(rep.get('every', 0.07))
            anim = e.get('anim', 'draw' if e['t'] in ('arrow', 'line') else 'pop' if e['t'] in ('person', 'circle', 'label') else 'fade')
            dur = float(e.get('dur', 0.6 if anim == 'draw' else 0.35))
            if e['t'] in ('arrow', 'line'): lay = _arrow_layer(ee, MT, a, dur, anim)
            else: lay = make_layer(_el_draw(ee, ctx, MT), a, anim, dur)
            if lay: out.append(lay)
    return out


BUILDERS = {'photo': (L_photo, True), 'card': (L_card, True), 'compare': (L_compare, False), 'bars': (L_bars, False),
            'list': (L_list, False), 'flow': (L_flow, False), 'big': (L_big, False), 'steps': (L_steps, False),
            'draw': (L_draw, False)}


# ---------------------------------------------------------------- 영상 전체
def build_blocks(segs, durs):
    """연속된 "same" 문장들을 한 장면 블록으로 묶는다."""
    blocks = []; t = 0.0
    for s, d in zip(segs, durs):
        if s.get('scene', 'same') != 'same' or not blocks:
            blocks.append({'scene': s['scene'], 'start': t, 'dur': 0.0, 'seg_starts': [], 'subs': []})
        b = blocks[-1]; b['seg_starts'].append(t - b['start']); b['subs'].append((t - b['start'], s['sub'])); b['dur'] += d; t += d
    return blocks


def frames(segs, durs, ctx, log=print):
    """프레임(RGB bytes)을 차례로 내보내는 제너레이터."""
    blocks = build_blocks(segs, durs); total = sum(durs); n = int(round(total * FPS))
    bases = {}; prepared = []; header = header_frame(ctx['title'], ctx['channel'], ctx.get('series'))
    for bi, b in enumerate(blocks):
        sc = b['scene']; fn, dark = BUILDERS[sc['type']]; dark = sc.get('dark', dark)
        if dark not in bases: bases[dark] = base_frame(ctx['title'], ctx['channel'], dark)
        layers = [l for l in fn(sc, ctx, b) if l]
        subs = b['subs']
        for k, (st, sub) in enumerate(subs):
            lay = subtitle_layer(sub, st)
            if lay and k + 1 < len(subs): lay.until = subs[k + 1][0]
            if lay: layers.append(lay)
        prepared.append((bases[dark], layers))
    log(f'장면 {len(blocks)}개, 프레임 {n}개 렌더링')
    bi = 0; last = None; last_key = None; prev_last_frame = None; last_img = None; XF = 5
    for fi in range(n):
        t = fi / FPS
        while bi + 1 < len(blocks) and t >= blocks[bi + 1]['start']:
            bi += 1; prev_last_frame = last_img
        b = blocks[bi]; lt = t - b['start']; base, layers = prepared[bi]
        k = int(lt * FPS)
        trans = prev_last_frame is not None and k < XF
        active = trans or any(l.active(lt) for l in layers)
        key = (bi, tuple(l.visible(lt) for l in layers))
        if not active and key == last_key and last is not None:
            yield last; continue
        img = base.copy()
        for l in layers: l.draw(img, lt)
        if trans: img = Image.blend(prev_last_frame, img, (k + 1) / (XF + 1))
        last_img = img; last = finalize(header, img).tobytes(); last_key = key if not active else None
        yield last
