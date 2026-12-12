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


def challenge_caption(hook, background):
    credit = ' · '.join(filter(None, (background.get('source'), background.get('label'))))
    if not credit and background.get('polyhaven'):
        credit = 'Poly Haven (CC0)'
    caption = (f'{hook}\nTap when the plane fits the red outline.\n'
               f'Got it? Comment "PERFECT!"\n\n{TAGS}')
    return f'{caption}\n\nBackground: {credit}' if credit else caption


def job_caption(job):
    caption = job['caption'].rstrip()
    lines = caption.splitlines()
    # Older automatically generated jobs used this exact instruction and CTA.
    if (job['model'].get('procedural') == 'airplane'
            and lines[1:3] == ['비행기가 빨간 선에 딱 들어올 때 화면을 꾹 눌러 보세요.',
                               '성공하면 댓글에 "꾹" 남기기!']):
        return challenge_caption('Can you stop it on the first try? ✈️', background_details(job['background']))
    return caption


def asset_credits(job):
    return [asset['credit'].strip() for asset in (job['model'], job['background']) if asset.get('credit')]
