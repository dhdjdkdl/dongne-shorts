"""Compose the background, outline, verdict and synthesized sound into an MP4."""
import argparse
import json
import math
import random
import subprocess
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from reel_job import asset_credits, background_catalog, job_caption, viewer_text


HERE = Path(__file__).resolve().parent
FONTS = HERE / 'fonts'
FLAGS = HERE / 'flags'
CHALLENGE_FONT = FONTS / 'BlackHanSans-Regular.ttf'
DETAIL_FONT = FONTS / 'LiberationSans-Bold.ttf'
W, H = 1080, 1920
DEFAULT_REPEAT_COUNT = 3
INK, WHITE, RED = (20, 18, 24), (255, 255, 255), (235, 30, 40)


def font(size, font_path=CHALLENGE_FONT):
    return ImageFont.truetype(str(font_path), size)


def centered_text(draw, y, text, face, color, stroke=0):
    width = draw.textlength(text, font=face)
    draw.text(((W - width) / 2, y), text, font=face, fill=color,
              stroke_width=stroke, stroke_fill=INK)


def fitting_font(text, size, available_width, font_path=CHALLENGE_FONT):
    face = font(size, font_path)
    width = face.getlength(text)
    if width <= available_width:
        return face
    return font(max(1, math.floor(size * available_width / width)), font_path)


def city_flag(entry):
    if entry.get('category') != 'real_city' or not (name := entry.get('flag')):
        return None
    path = FLAGS / name
    if Path(name).name != name or path.suffix.lower() != '.png' or not path.is_file():
        raise ValueError(f'등록한 국기 PNG를 kkuk/flags에서 찾을 수 없어요: {name}')
    return path


def draw_challenge_text(base, text):
    draw = ImageDraw.Draw(base)
    if headline := text.get('top'):
        face = fitting_font(headline, 88, W - 96)
        width = round(draw.textlength(headline, font=face))
        left = (W - width) // 2
        draw.text((left, 200), headline, font=face, fill=WHITE, stroke_width=7, stroke_fill=INK)
    if instruction := text.get('sub'):
        face = fitting_font(instruction, 54, W - 96)
        centered_text(draw, 307, instruction, face, (255, 225, 70), 5)


def draw_city_challenge_text(base, text, flag_path, country):
    draw = ImageDraw.Draw(base)
    outline = (14, 27, 48)
    white = (249, 252, 255)
    if headline := text.get('top'):
        face = fitting_font(headline, 97, W - 166)
        shadow = (*outline, 125)
        draw.text((W // 2, 269), headline, font=face, anchor='mm', fill=shadow,
                  stroke_width=7, stroke_fill=shadow)
        draw.text((W // 2, 265), headline, font=face, anchor='mm', fill=white,
                  stroke_width=5, stroke_fill=outline)
    if instruction := text.get('sub'):
        font_path = DETAIL_FONT if instruction.isascii() else CHALLENGE_FONT
        face = fitting_font(instruction, 42, W - 166, font_path)
        draw.text((W // 2, 353), instruction, font=face, anchor='mm',
                  fill=(255, 223, 88), stroke_width=3, stroke_fill=outline)
    with Image.open(flag_path) as source:
        flag = source.convert('RGBA')
    flag = flag.resize((58, round(58 * flag.height / flag.width)), Image.Resampling.LANCZOS)
    face = font(35, DETAIL_FONT)
    width = flag.width + 16 + round(draw.textlength(country, font=face))
    left, y = (W - width) // 2, 443
    draw.rounded_rectangle((left - 20, y - 32, left + width + 20, y + 32), radius=16,
                           fill=(12, 29, 51, 232), outline=(255, 255, 255, 100), width=2)
    base.alpha_composite(flag, (left, y - flag.height // 2))
    draw.text((left + flag.width + 16, y), country, font=face, anchor='lm', fill=white)


def foreground(path):
    with Image.open(path) as image:
        result = image.convert('RGBA')
    if result.size != (W, H):
        result = result.resize((W, H), Image.Resampling.LANCZOS)
    return result


def outline_layer(path):
    alpha = np.asarray(foreground(path))[:, :, 3]
    mask = (alpha > 60).astype(np.uint8) * 255
    brush = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.dilate(mask, brush)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, brush)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contours = [contour for contour in contours if cv2.contourArea(contour) >= 24 and len(contour) >= 18]
    if not contours:
        raise ValueError('정답 프레임에서 윤곽선을 만들 수 없어요. 카메라와 물체 위치를 확인하세요.')
    rng = random.Random(7)
    phases = [rng.uniform(0, math.tau) for _ in range(3)]
    layer = Image.new('RGBA', (W, H))
    draw = ImageDraw.Draw(layer)
    for contour in contours:
        points = contour[::6, 0, :].astype(float)
        line = []
        for i, (x, y) in enumerate(points):
            t = i / len(points) * math.tau
            jitter = sum(a * math.sin(k * t + phase)
                         for a, k, phase in zip((2.5, 1.5, 1.0), (3, 7, 13), phases))
            line.append((x + jitter, y + jitter * .7))
        draw.line(line + line[:1], fill=RED + (255,), width=9, joint='curve')
    return layer


def perfect_layer(label, *, city_top=None):
    layer = Image.new('RGBA', (W, H))
    draw = ImageDraw.Draw(layer)
    if city_top is not None:
        face = fitting_font(label, 95, W - 166)
        width = draw.textlength(label, font=face)
        left = (W - width) / 2 - 43
        draw.rounded_rectangle((left, city_top, W - left, city_top + 118), radius=28,
                               outline=(255, 156, 191, 225), fill=(17, 25, 43, 236), width=3)
        draw.text((W // 2, city_top + 57), label, font=face, anchor='mm', fill=(255, 115, 160))
        return layer

    face = font(110)
    width = draw.textlength(label, font=face)
    draw.rounded_rectangle([(W - width) / 2 - 55, 1370, (W + width) / 2 + 55, 1540],
                           radius=40, fill=(15, 15, 20, 200))
    _, top, _, bottom = face.getbbox(label)
    centered_text(draw, 1455 - (top + bottom) / 2, label, face, (255, 79, 139))
    return layer


HOOK_FRAMES = 24      # 첫 0.8초: 윤곽선 깜빡임 + 도발 문구
BLINK_FRAMES = 4


def banner_layer(lines, y_center, *, color=WHITE, size=70):
    """화면 아래쪽 어두운 상자 안에 짧은 문구 (1~2줄)."""
    layer = Image.new('RGBA', (W, H))
    draw = ImageDraw.Draw(layer)
    faces = [fitting_font(line, size, W - 200, DETAIL_FONT) for line in lines]
    heights = [face.getbbox(line)[3] - face.getbbox(line)[1] for face, line in zip(faces, lines)]
    gap = 26
    total = sum(heights) + gap * (len(lines) - 1)
    widths = [draw.textlength(line, font=face) for face, line in zip(faces, lines)]
    box_w = max(widths) + 110
    top = y_center - total / 2
    draw.rounded_rectangle(((W - box_w) / 2, top - 45, (W + box_w) / 2, top + total + 45),
                           radius=36, fill=(15, 15, 20, 215))
    y = top
    for face, line, height in zip(faces, lines, heights):
        draw.text((W // 2, y + height / 2), line, font=face, anchor='mm', fill=color,
                  stroke_width=3, stroke_fill=INK)
        y += height + gap
    return layer


def overlays(text, target_image, *, background=None):
    """Keep the challenge text fixed and show the verdict only on the target frame."""
    outline = outline_layer(target_image)
    words = Image.new('RGBA', (W, H))
    city_top = None
    entry = background_catalog().get((background or {}).get('png'), {})
    if flag_path := city_flag(entry):
        outline_bottom = outline.getbbox()[3]
        skyline_top = round(entry.get('sky_bottom', 1) * H)
        city_top = max(outline_bottom + 32, min(1014, skyline_top - 134))
        draw_city_challenge_text(words, text, flag_path, entry['country'])
    else:
        draw_challenge_text(words, text)
    base = Image.alpha_composite(outline, words)
    perfect = perfect_layer(text.get('perfect', 'PERFECT!'), city_top=city_top)
    banner_y = (city_top + 59) if city_top is not None else 1455
    layers = {'early': base, 'late': base, 'perfect': Image.alpha_composite(base, perfect)}
    if hook := text.get('hook'):
        taunt = banner_layer([hook], banner_y, color=(255, 223, 88), size=66)
        layers['hook_on'] = Image.alpha_composite(base, taunt)
        layers['hook_off'] = Image.alpha_composite(words, taunt)
    if cta := text.get('cta'):
        layers['cta'] = Image.alpha_composite(base, banner_layer(cta.split('\n'), banner_y, size=62))
    return layers


def compose_frame(number, target, background, frames, layers, info=None, *, hook=True, cta=True):
    image = background.copy()
    path = frames / f'obj_{number:03d}.png'
    if path.exists():
        image.alpha_composite(foreground(path))
    verdict = 'early' if number < target else 'late' if number > target else 'perfect'
    if hook and verdict == 'early' and number < HOOK_FRAMES and 'hook_on' in layers:
        verdict = 'hook_on' if (number // BLINK_FRAMES) % 2 == 0 else 'hook_off'
    elif cta and verdict == 'late' and info and number > info['last'] and 'cta' in layers:
        verdict = 'cta'
    image.alpha_composite(layers[verdict])
    return image


def audio(path, info):
    # Synthesize engine and wind sound.
    sample_rate = 44100
    count = int(sample_rate * info['frames'] / info['fps'])
    t = np.arange(count) / sample_rate
    noise = np.random.default_rng(1).standard_normal(count)
    end = (info['last'] + 1) / info['fps']
    envelope = np.where(t < end, 1 / (1 + 6 * np.maximum(end - t, 0)) ** 1.6, np.exp(-(t - end) * 6))
    envelope[t < info['first'] / info['fps']] = 0
    low = np.convolve(noise, np.ones(30) / 30, mode='same')
    sound = (2.2 * low + .25 * (noise - low) * envelope) * envelope
    frequency = np.where(t < end, 110 + 40 * np.clip(t / end, 0, 1), 150 - 70 * np.clip((t - end) * 3, 0, 1))
    sound += .175 * envelope * np.sign(np.sin(math.tau * np.cumsum(frequency) / sample_rate))
    sound *= .8 / (np.abs(sound).max() + 1e-9)
    with wave.open(str(path), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes((sound * 32767).astype(np.int16).tobytes())


def caption_text(job):
    return '\n\n'.join([job_caption(job), *asset_credits(job)]) + '\n'


def mux_repeated_video(cycles, wav, output):
    # 바퀴별 영상(첫 바퀴만 도발 문구, 마지막 바퀴만 댓글 문구)을 이어 붙이고 소리는 바퀴 수만큼 반복한다.
    listing = output.with_suffix('.txt')
    listing.write_text(''.join(f"file '{path.resolve()}'\n" for path in cycles), encoding='utf-8')
    command = [
        'ffmpeg', '-y', '-loglevel', 'error',
        '-f', 'concat', '-safe', '0', '-i', str(listing),
        '-stream_loop', str(len(cycles) - 1), '-i', str(wav),
        '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
        '-c:a', 'aac', '-b:a', '128k', '-shortest', '-movflags', '+faststart', str(output),
    ]
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', type=Path)
    parser.add_argument('frames', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('preview_frame', type=int, nargs='?')
    args = parser.parse_args()
    job = json.loads(args.job.read_text(encoding='utf-8'))
    info = json.loads((args.frames / 'info.json').read_text(encoding='utf-8'))
    target = info['target_frame']
    with Image.open(args.frames / 'bg.png') as image:
        background = image.convert('RGBA')
    layers = overlays(viewer_text(job), args.frames / f'obj_{target:03d}.png', background=job['background'])
    if args.preview_frame is not None:
        compose_frame(args.preview_frame, target, background, args.frames, layers, info).convert('RGB').save(args.output)
        return

    repeat_count = job.get('repeat_count', DEFAULT_REPEAT_COUNT)
    if type(repeat_count) is not int or repeat_count < 1:
        raise ValueError('repeat_count must be a positive integer')

    with TemporaryDirectory(dir=args.output.parent) as tmp:
        wav = Path(tmp) / 'sound.wav'
        video = Path(tmp) / 'video.mp4'
        audio(wav, info)
        encoded = {}

        def encode(hook, cta):
            if (hook, cta) in encoded:
                return encoded[hook, cta]
            cycle = Path(tmp) / f'cycle_{int(hook)}{int(cta)}.mp4'
            command = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                       '-s', f'{W}x{H}', '-r', str(info['fps']), '-i', '-',
                       '-c:v', 'libx264', '-preset', 'fast', '-crf', '19', '-pix_fmt', 'yuv420p',
                       str(cycle)]
            with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
                try:
                    for number in range(info['frames']):
                        image = compose_frame(number, target, background, args.frames, layers, info,
                                              hook=hook, cta=cta)
                        encoder.stdin.write(image.convert('RGB').tobytes())
                finally:
                    encoder.stdin.close()
                if encoder.wait() != 0:
                    raise RuntimeError('FFmpeg 영상 인코딩 실패')
            encoded[hook, cta] = cycle
            return cycle

        cycles = [encode(i == 0, i == repeat_count - 1) for i in range(repeat_count)]
        mux_repeated_video(cycles, wav, video)
        video.replace(args.output)
    args.output.with_name(args.output.stem + '_캡션.txt').write_text(caption_text(job), encoding='utf-8')
    print('compose done', args.output)


if __name__ == '__main__':
    main()
