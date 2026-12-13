"""Queue one reviewed reel for the daily 11:00 Korea-time publication."""

import hashlib
import json
import os
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import auto
from reel_job import job_caption
from telegram_bot import send_preview


KST = timezone(timedelta(hours=9), 'KST')
PUBLISH_TIME = time(11, 0)
REVIEW_CUTOFF = timedelta(minutes=30)


def now_korea():
    return datetime.now(KST)


def next_publication(now):
    slot = datetime.combine(now.date(), PUBLISH_TIME, KST)
    if now >= slot - REVIEW_CUTOFF:
        slot += timedelta(days=1)
    return slot


def job_file(name):
    if not name.endswith('.json') or Path(name).name != name or '\\' in name or '\n' in name or '\r' in name:
        raise ValueError('kkuk/jobs 안에 있는 JSON 파일 이름을 입력하세요')
    path = auto.HERE / 'jobs' / name
    if not path.is_file():
        raise ValueError(f'작업 파일을 찾을 수 없어요: {name}')
    return path


def already_published(state, job_id):
    return any(post['id'] == job_id for post in state.get('posts', []))


def hold(job):
    state = auto.load_state()
    review = state.get('review')
    if not review or job not in (review['id'], review['job']):
        raise ValueError('보류할 시안의 작업 번호나 작업 파일 이름을 확인하세요')
    if review['status'] == 'publishing':
        raise ValueError('인스타 게시 요청을 이미 시작했어요. 기존 실행 결과를 확인하세요')
    review['status'] = 'held'
    auto.save_state(state)
    print(f'시안 #{review["id"]} 게시 보류')


def plan(action, job, queue_preview):
    flags = {'render': 'false', 'preview': 'false', 'publish': 'false'}
    if action == 'preview-only':
        return flags | {'render': 'true', 'send_only': 'true', 'job': job_file(job).name}
    if action == 'hold':
        hold(job)
        return flags
    state = auto.load_state()
    review = state.get('review')
    if action == 'daily':
        if not auto._seed():
            print('KKUK_IG_TOKEN 없음 → 예약 실행 건너뜀')
            return flags
        if review:
            if review['status'] != 'ready' or now_korea() < datetime.fromisoformat(review['publish_at']):
                print(f'시안 #{review["id"]} 대기 상태: {review["status"]}')
                return flags
            flags.update(publish='true', run_id=str(review['run_id']))
        flags.update(render='true', preview='true')
    elif action == 'prepare':
        if queue_preview and not auto._seed():
            raise ValueError('시안 예약에 KKUK_IG_TOKEN이 필요해요')
        if queue_preview and review and (review['status'] != 'held' or job != review['job']):
            raise ValueError(f'시안 #{review["id"]}이 이미 대기 중이에요. 수정본은 보류 후 같은 작업으로 실행하세요')
        if job:
            path = job_file(job)
            if queue_preview and already_published(state, json.loads(path.read_text(encoding='utf-8'))['id']):
                raise ValueError('이미 게시된 작업이에요. 다음 편은 작업 이름을 비워 새로 만들어 주세요')
        flags.update(render='true', preview='true' if queue_preview else 'false', job=job)
    else:
        raise ValueError(f'알 수 없는 작업 방식: {action}')
    return flags


def sha256(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def send_only(job_path, video):
    job = json.loads(Path(job_path).read_text(encoding='utf-8'))
    title = job_caption(job).partition('\n')[0] or job['title']
    receipt = send_preview(video, f'{title}\n✈️ Mr. Airplane 검토용 시안 · 게시 예약 없음')
    print(f'텔레그램 영상 시안 전송 확인 · 메시지 {receipt["message_id"]}')


def preview(job_path, video):
    job_path, video = Path(job_path), Path(video)
    job = json.loads(job_path.read_text(encoding='utf-8'))
    state = auto.load_state()
    review = state.get('review')
    if review and (review['status'] != 'held' or review['job'] != job_path.name):
        raise ValueError('다른 시안이 게시 대기 중이에요')
    if already_published(state, job['id']):
        raise ValueError('이미 게시된 작업이에요')
    now = now_korea()
    slot = next_publication(now)
    if review:
        slot = max(slot, datetime.fromisoformat(review['publish_at']))
    cutoff = slot - REVIEW_CUTOFF
    run_id = int(os.environ['GITHUB_RUN_ID'])
    actions_url = f'{os.environ["GITHUB_SERVER_URL"]}/{os.environ["GITHUB_REPOSITORY"]}/actions'
    queued = {
        'status': 'ready', 'id': job['id'], 'job': job_path.name, 'video': video.name, 'run_id': run_id,
        'publish_at': slot.isoformat(), 'job_sha256': sha256(job_path), 'video_sha256': sha256(video),
    }
    message = (f'✈️ Mr. Airplane 시안 #{job["id"]}\n'
               f'게시 예정 {slot:%m/%d %H:%M} (한국 시간)\n'
               f'수정 요청 마감 {cutoff:%m/%d %H:%M} (한국 시간)\n'
               f'고칠 부분이 있으면 Codex나 Claude에 #{job["id"]}과 수정 사항을 알려주세요.\n'
               f'{actions_url}/runs/{run_id}')
    send_preview(video, message)
    state['review'] = queued
    auto.save_state(state)
    print(f'시안 #{job["id"]} 전송 완료 · {slot:%m/%d %H:%M} KST 게시 예정')


def verified_files(state, directory, expected_status):
    review = state.get('review')
    if not review or review['status'] != expected_status:
        raise ValueError('검토 상태가 변경되어 게시할 수 없어요')
    if now_korea() < datetime.fromisoformat(review['publish_at']):
        raise ValueError('시안의 게시 예정 시각 전이에요')
    if already_published(state, review['id']):
        raise ValueError('이미 게시 기록이 있는 시안이에요')
    video = Path(directory) / review['video']
    job = job_file(review['job'])
    if sha256(job) != review['job_sha256'] or sha256(video) != review['video_sha256']:
        raise ValueError('검토한 작업이나 영상이 바뀌었어요. 보류 후 수정 시안을 보내세요')
    return job, video


def claim(directory):
    if not auto._seed():
        raise ValueError('게시하려면 KKUK_IG_TOKEN을 등록하세요')
    state = auto.load_state()
    verified_files(state, directory, 'ready')
    # Persist this before the Instagram request so an interrupted run cannot post again.
    state['review']['status'] = 'publishing'
    auto.save_state(state)


def publish(directory):
    job, video = verified_files(auto.load_state(), directory, 'publishing')
    if not auto.upload(job, video):
        raise RuntimeError('인스타 게시 결과를 확인할 수 없어요')
    state = auto.load_state()
    del state['review']
    auto.save_state(state)


def main():
    command = sys.argv[1]
    if command == 'plan':
        flags = plan('daily' if os.environ['GITHUB_EVENT_NAME'] == 'schedule' else os.environ['REVIEW_ACTION'],
                     os.environ['REQUESTED_JOB'], os.environ['WANT_PREVIEW'] == 'true')
        with Path(os.environ['GITHUB_OUTPUT']).open('a', encoding='utf-8') as output:
            for key, value in flags.items():
                output.write(f'{key}={value}\n')
    elif command == 'preview':
        preview(*sys.argv[2:])
    elif command == 'send-only':
        send_only(*sys.argv[2:])
    elif command == 'claim':
        claim(sys.argv[2])
    elif command == 'publish':
        publish(sys.argv[2])
    else:
        raise SystemExit('사용법: review.py plan | preview <job.json> <video.mp4> | send-only <job.json> <video.mp4> | claim <dir> | publish <dir>')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(str(error)) from None
