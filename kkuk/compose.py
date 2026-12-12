"""장면 이미지 + 손그림 윤곽선 + 문구 + 판정 글자 + 효과음 → mp4.
사용: python compose.py JOB FRAME_DIR OUT.mp4 [미리보기프레임]"""
import json, math, os, random, subprocess, sys, wave
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
job = json.load(open(sys.argv[1], encoding='utf-8')); V = sys.argv[2]; OUTV = sys.argv[3]
info = json.load(open(f'{V}/info.json')); FPS = info['fps']; TF = info['target_frame']; NF = info['frames']
W, H = 1080, 1920
BH = lambda s: ImageFont.truetype(f'{HERE}/fonts/BlackHanSans-Regular.ttf', s)
INK = (20, 18, 24); PINK = (255, 79, 139); RED = (235, 30, 40); WHITE = (255, 255, 255)
T = job['text']

def ctext(d, y, s, f, fill, stroke=0):
    w = d.textlength(s, font=f); d.text(((W - w) / 2, y), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=INK)

def outline_layer(path):
    a = np.array(Image.open(path))[:, :, 3]
    m = (a > 60).astype(np.uint8) * 255
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)[:, 0, :].astype(float)
    pts = c[::6]; n = len(pts); random.seed(7); ph = [random.uniform(0, 6.28) for _ in range(3)]
    out = []
    for i, (x, y) in enumerate(pts):  # 손그림처럼 살짝 흔들기
        t = i / n * 2 * math.pi
        j = 3.0 * math.sin(3 * t + ph[0]) + 2.0 * math.sin(7 * t + ph[1]) + 1.2 * math.sin(13 * t + ph[2])
        out.append((x + j, y + j * 0.7))
    out.append(out[0])
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); ImageDraw.Draw(L).line(out, fill=RED + (255,), width=11, joint='curve')
    return L

bg = Image.open(f'{V}/bg.png').convert('RGBA')
OL = outline_layer(f'{V}/obj_{TF:03d}.png')
TXT = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(TXT)
ctext(d, 200, T['top'], BH(92), WHITE, 7)
ctext(d, 315, T['sub'], BH(64), (255, 225, 70), 6)

def grade_layer(f):  # 숫자 없이 판정 글자만
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    if f == TF: label, col = T['perfect'], PINK
    elif f < TF: label, col = T['early'], (255, 170, 60)
    else: label, col = T['late'], (255, 90, 80)
    f_ = BH(96 if f == TF else 76); w = d.textlength(label, font=f_)
    d.rounded_rectangle([(W - w) / 2 - 50, 1380, (W + w) / 2 + 50, 1530], 36, fill=(15, 15, 20, 200))
    bb = f_.getbbox(label); ctext(d, 1455 - (bb[1] + bb[3]) / 2, label, f_, col)
    return L

def frame(f):
    img = bg.copy(); p = f'{V}/obj_{f:03d}.png'
    if os.path.exists(p): img.alpha_composite(Image.open(p).convert('RGBA'))
    img.alpha_composite(OL); img.alpha_composite(TXT)
    if os.path.exists(p): img.alpha_composite(grade_layer(f))
    return img

def audio(path):  # 다가오는 바람 소리 + 엔진 웅웅 (코드로 합성, 배경음악 없음)
    SR = 44100; n = int(SR * NF / FPS); t = np.arange(n) / SR
    noise = np.random.default_rng(1).standard_normal(n); tp = (info['last'] + 1) / FPS
    env = np.where(t < tp, 1 / (1 + 6 * np.maximum(tp - t, 0)) ** 1.6, np.exp(-(t - tp) * 6)); env[t < info['first'] / FPS] = 0
    lp = np.convolve(noise, np.ones(30) / 30, mode='same'); a = (lp * 2.2 + (noise - lp) * 0.25 * env) * env
    fr = np.where(t < tp, 110 + 40 * np.clip(t / tp, 0, 1), 150 - 70 * np.clip((t - tp) * 3, 0, 1))
    a += 0.175 * env * np.sign(np.sin(2 * np.pi * np.cumsum(fr) / SR))
    a = a / (np.abs(a).max() + 1e-9) * 0.8
    with wave.open(path, 'wb') as wv:
        wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR); wv.writeframes((a * 32767).astype(np.int16).tobytes())

if __name__ == '__main__':
    if len(sys.argv) > 4:
        frame(int(sys.argv[4])).convert('RGB').save(OUTV); sys.exit()
    wav = OUTV + '.wav'; audio(wav)
    p = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-i', wav, '-c:v', 'libx264', '-preset', 'medium', '-crf', '19', '-pix_fmt', 'yuv420p',
                          '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', OUTV], stdin=subprocess.PIPE)
    for f in range(NF): p.stdin.write(frame(f).convert('RGB').tobytes())
    p.stdin.close(); p.wait(); os.remove(wav)
    open(OUTV.rsplit('.', 1)[0] + '_캡션.txt', 'w', encoding='utf-8').write(job['caption'])
    print('compose done', OUTV)
