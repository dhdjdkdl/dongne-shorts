"""Load the shared background settings and viewer-facing text for a reel job."""

import json
from pathlib import Path


CATALOG = Path(__file__).resolve().parent / 'backgrounds' / 'catalog.json'
CHALLENGE_TEXT = {
    'top': 'STOP THAT PLANE!',
    'sub': 'Tap when it fits the red outline',
    'perfect': 'PERFECT!',
}
TAGS = '#PauseChallenge #TimingChallenge #ReflexTest #Aviation'


def background_catalog():
    groups = json.loads(CATALOG.read_text(encoding='utf-8'))
    return {entry['png']: {**entry, 'category': group}
            for group, entries in groups.items() for entry in entries}


def background_details(background):
    if not (png := background.get('png')):
        return background
    return background_catalog().get(png, {}) | background


def viewer_text(job):
    defaults = CHALLENGE_TEXT if job['model'].get('procedural') == 'airplane' else {}
    return defaults | job['text']


def legacy_challenge_caption(hook):
    return (f'{hook}\nTap when the plane fits the red outline.\n'
            f'Got it? Comment "PERFECT!"\n\n{TAGS}')


def challenge_caption(hook, cta='Comment your number 👇'):
    return f'{hook}\nTap when the plane fits the red outline.\n{cta}\n\n{TAGS}'


def normalize_challenge_caption(caption):
    if not caption:
        return caption
    lines = caption.splitlines()
    # Older automatically generated jobs used this exact instruction and CTA.
    if lines[1:3] == ['비행기가 빨간 선에 딱 들어올 때 화면을 꾹 눌러 보세요.',
                     '성공하면 댓글에 "꾹" 남기기!']:
        return legacy_challenge_caption('Can you stop it on the first try? ✈️')
    body, _, footer = caption.rpartition('\n\nBackground: ')
    if body == legacy_challenge_caption(lines[0]) and '\n' not in footer:
        if footer == 'Poly Haven (CC0)' or footer.startswith('AI-generated · '):
            return body
    return caption


def job_caption(job):
    caption = job['caption'].rstrip()
    if job['model'].get('procedural') != 'airplane':
        return caption

    background = background_catalog().get(job['background'].get('png'), {})
    flag = background.get('caption_flag')
    if not flag:
        return normalize_challenge_caption(caption)

    place = background.get('caption_place', background['label'])
    title = f'{flag} {place}'
    first_line, _, remainder = caption.partition('\n')
    body = remainder.lstrip('\r\n') if first_line.rstrip() == title else caption
    return '\n\n'.join(part for part in (title, normalize_challenge_caption(body)) if part)


def needs_ai_label(job):
    source = background_details(job['background']).get('source')
    return job.get('is_ai_generated') is True or source in ('AI-generated', 'AI 생성')


def asset_credits(job):
    return [asset['credit'].strip() for asset in (job['model'], job['background']) if asset.get('credit')]
