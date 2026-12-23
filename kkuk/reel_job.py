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


CITY_CAPTION = """{title}

Tap to pause when the plane fits the red outline. ✈
Too easy, or impossible?

Which city should be next?

{hashtags}"""


def city_caption(background, level):
    """2026-12-23 사용자가 정한 실제 도시 캡션: 국기 도시, 나라 — Level n."""
    city = background.get('caption_place', background['label']).split(',')[0].strip()
    if city == 'New York City':
        city = 'New York'
    country = background['label'].split(',')[-1].strip()
    place = city if city == country else f'{city}, {country}'
    city_tag = '#' + ''.join(ch for ch in city if ch.isalnum())
    return CITY_CAPTION.format(
        title=f"{background['caption_flag']} {place} — Level {level}",
        hashtags=f'{city_tag} #StopThatPlane #PauseChallenge #TimingChallenge #Aviation')


def job_caption(job):
    caption = job['caption'].rstrip()
    if job['model'].get('procedural') != 'airplane':
        return caption

    background = background_catalog().get(job['background'].get('png'), {})
    if background.get('caption_flag') and str(job.get('id', '')).isdigit():
        return city_caption(background, int(job['id']))
    return normalize_challenge_caption(caption)


def needs_ai_label(job):
    source = background_details(job['background']).get('source')
    return job.get('is_ai_generated') is True or source in ('AI-generated', 'AI 생성')


def asset_credits(job):
    return [asset['credit'].strip() for asset in (job['model'], job['background']) if asset.get('credit')]
