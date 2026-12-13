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
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from reel_job import asset_credits, background_catalog, job_caption, viewer_text


HERE = Path(__file__).resolve().parent
FONTS = HERE / 'fonts'
FLAGS = HERE / 'flags'
W, H = 1080, 1920
DEFAULT_REPEAT_COUNT = 3
INK, WHITE, RED = (20, 18, 24), (255, 255, 255), (235, 30, 40)


def font(size):
    return ImageFont.truetype(str(FONTS / 'BlackHanSans-Regular.ttf'), size)


def centered_text(draw, y, text, face, color, stroke=0):
    width = draw.textlength(text, font=face)
    draw.text(((W - width) / 2, y), text, font=face, fill=color,
              stroke_width=stroke, stroke_fill=INK)


def fitting_font(text, size, available_width):
    face = font(size)
    width = face.getlength(text)
    if width <= available_width:
        return face
    return font(max(1, math.floor(size * available_width / width)))


def city_flag(background):
    if not (png := background.get('png')):
        return None
    entry = background_catalog().get(png, {})
    if entry.get('category') != 'real_city' or not (name := entry.get('flag')):
        return None
    path = FLAGS / name
    if Path(name).name != name or path.suffix.lower() != '.png' or not path.is_file():
        raise ValueError(f'등록한 국기 PNG를 kkuk/flags에서 찾을 수 없어요: {name}')
    return path


def draw_challenge_text(base, text, flag_path):
    draw = ImageDraw.Draw(base)
    if headline := text.get('top'):
        flag_space = 112 if flag_path else 0
        face = fitting_font(headline, 88, W - 96 - flag_space)
        width = round(draw.textlength(headline, font=face))
        left = (W - width - flag_space) // 2
        draw.text((left, 200), headline, font=face, fill=WHITE, stroke_width=7, stroke_fill=INK)
        if flag_path:
            with Image.open(flag_path) as source:
                flag = source.convert('RGBA')
            flag = flag.crop(flag.getbbox())
            flag = flag.resize((94, round(94 * flag.height / flag.width)), Image.Resampling.LANCZOS)
            _, top, _, bottom = face.getbbox(headline)
            flag_left = left + width + 18
            flag_top = 200 + round((top + bottom - flag.height) / 2)
            mask = Image.new('L', base.size)
            mask.paste(flag.getchannel('A'), (flag_left, flag_top + 5))
            shadow = Image.new('RGBA', base.size, (17, 30, 49, 0))
            shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(9)).point(lambda value: round(value * .32)))
            base.alpha_composite(shadow)
            base.alpha_composite(flag, (flag_left, flag_top))
    if instruction := text.get('sub'):
        face = fitting_font(instruction, 54, W - 96)
        centered_text(draw, 307, instruction, face, (255, 225, 70), 5)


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


def overlays(text, target_image, *, flag_path=None):
    """Keep the challenge text fixed and show the verdict only on the target frame."""
    base = outline_layer(target_image)
    draw_challenge_text(base, text, flag_path)
    results = {'early': base, 'late': base}
    layer = Image.new('RGBA', (W, H))
    draw = ImageDraw.Draw(layer)
    face = font(110)
    label = text.get('perfect', 'PERFECT!')
    width = draw.textlength(label, font=face)
    draw.rounded_rectangle([(W - width) / 2 - 55, 1370, (W + width) / 2 + 55, 1540],
                           radius=40, fill=(15, 15, 20, 200))
    _, top, _, bottom = face.getbbox(label)
    centered_text(draw, 1455 - (top + bottom) / 2, label, face, (255, 79, 139))
    results['perfect'] = Image.alpha_composite(base, layer)
    return results


def compose_frame(number, target, background, frames, layers):
    image = background.copy()
    path = frames / f'obj_{number:03d}.png'
    if path.exists():
        image.alpha_composite(foreground(path))
    verdict = 'early' if number < target else 'late' if number > target else 'perfect'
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


def mux_repeated_video(cycle, wav, output, repeat_count):
    # Loop the encoded picture and uncompressed audio before the final AAC encode.
    extra_loops = str(repeat_count - 1)
    command = [
        'ffmpeg', '-y', '-loglevel', 'error',
        '-stream_loop', extra_loops, '-i', str(cycle),
        '-stream_loop', extra_loops, '-i', str(wav),
        '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(output),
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
    layers = overlays(viewer_text(job), args.frames / f'obj_{target:03d}.png', flag_path=city_flag(job['background']))
    if args.preview_frame is not None:
        compose_frame(args.preview_frame, target, background, args.frames, layers).convert('RGB').save(args.output)
        return

    repeat_count = job.get('repeat_count', DEFAULT_REPEAT_COUNT)
    if type(repeat_count) is not int or repeat_count < 1:
        raise ValueError('repeat_count must be a positive integer')

    with TemporaryDirectory(dir=args.output.parent) as tmp:
        wav = Path(tmp) / 'sound.wav'
        cycle = Path(tmp) / 'cycle.mp4'
        video = Path(tmp) / 'video.mp4'
        audio(wav, info)
        command = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                   '-s', f'{W}x{H}', '-r', str(info['fps']), '-i', '-',
                   '-c:v', 'libx264', '-preset', 'fast', '-crf', '19', '-pix_fmt', 'yuv420p',
                   str(cycle)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
            try:
                for number in range(info['frames']):
                    image = compose_frame(number, target, background, args.frames, layers)
                    encoder.stdin.write(image.convert('RGB').tobytes())
            finally:
                encoder.stdin.close()
            if encoder.wait() != 0:
                raise RuntimeError('FFmpeg 영상 인코딩 실패')
        mux_repeated_video(cycle, wav, video, repeat_count)
        video.replace(args.output)
    args.output.with_name(args.output.stem + '_캡션.txt').write_text(caption_text(job), encoding='utf-8')
    print('compose done', args.output)


if __name__ == '__main__':
    main()
