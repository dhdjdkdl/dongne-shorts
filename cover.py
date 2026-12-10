"""릴스 커버 이미지 (C안: 위 사진, 아래 큰 질문). 1080x1920, 중요한 건 릴스 탭 3:4 범위(y 240~1680) 안.

    python cover.py jobs/13_빵집마감.json [out.png]
사진: 대본의 첫 photo 장면 사진 (images/<id>/ 안, 없으면 대본의 "photos_from" 번호 폴더).
"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920; TOP, BOT = 240, 1680
NAVY, YEL, WHITE = (11, 18, 38), (255, 210, 63), (255, 255, 255)


def F(w, s): return ImageFont.truetype(os.path.join(HERE, 'fonts', f'NotoSansKR-{w}.otf'), s)


def fit(d, t, w, s, mx):
    while s > 30 and d.textlength(t, font=F(w, s)) > mx: s -= 2
    return F(w, s)


def ct(d, y, t, f, fill):
    d.text(((W - d.textlength(t, font=f)) / 2, y), t, font=f, fill=fill)


def photo_fill(p, w, h):
    im = Image.open(p).convert('RGB'); s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


def first_photo(job):
    jid = str(job['id'])
    for s in job['segments']:
        sc = s.get('scene')
        if isinstance(sc, dict) and sc.get('type') == 'photo' and sc.get('img'):
            for folder in (jid, str(job.get('photos_from', ''))):
                p = os.path.join(HERE, 'images', folder, sc['img'])
                if folder and os.path.exists(p): return p
            return None
    return None


def make_cover(job, out, channel='동네경제학'):
    title = job.get('title', ['', ''])
    if len(title) < 2: title = ['', title[0] if title else '']
    im = Image.new('RGB', (W, H), NAVY); d = ImageDraw.Draw(im)
    ph = first_photo(job)
    if ph: im.paste(photo_fill(ph, W, 1230 - TOP), (0, TOP))
    d.polygon([(0, 1200), (W, 1140), (W, 1240), (0, 1240)], fill=NAVY)
    f = F('Black', 40); bw = d.textlength(channel, font=f) + 70
    d.rounded_rectangle(((W - bw) / 2, 1190, (W + bw) / 2, 1258), radius=34, fill=YEL)
    ct(d, 1196, channel, f, NAVY)
    ct(d, 1300, title[0], fit(d, title[0], 'Black', 88, 980), WHITE)
    ct(d, 1420, title[1], fit(d, title[1], 'Black', 128, 1000), YEL)
    if job.get('series'):  # 기업 시리즈 배지 (사진 위쪽, 릴스 탭에서도 보이는 자리)
        import motion; motion.series_badge(d, W / 2, 272, 120, job['series'], (84, 56, 80))
    im.save(out)
    return out


if __name__ == '__main__':
    job = json.load(open(sys.argv[1], encoding='utf-8-sig'))
    out = sys.argv[2] if len(sys.argv) > 2 else f"cover_{job['id']}.png"
    print(make_cover(job, out))
