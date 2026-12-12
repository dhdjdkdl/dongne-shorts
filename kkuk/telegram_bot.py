"""Send Mr. Airplane notifications, or discover the new bot's chat ID locally."""
import argparse
import getpass
import json
import os
import urllib.parse
import urllib.request
from urllib.error import HTTPError


def call_telegram(token, method, fields):
    endpoint = f'https://api.telegram.org/bot{token}/{method}'
    payload = urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(endpoint, data=payload, timeout=20) as response:
            reply = json.load(response)
    except HTTPError as error:
        # Keep the operation and status, without the URL or response body.
        code = error.code
        error.close()
        raise RuntimeError(f'텔레그램 {method} 실패 (HTTP {code})') from None
    except (OSError, ValueError) as error:
        # Error URLs may include the bot token.
        raise RuntimeError(f'텔레그램 요청 실패 ({type(error).__name__})') from None
    if not reply.get('ok'):
        raise RuntimeError('텔레그램에서 요청을 거절했어요')
    return reply['result']


def configured_chat():
    token = os.environ.get('KKUK_TELEGRAM_BOT_TOKEN', '').strip()
    chat = os.environ.get('KKUK_TELEGRAM_CHAT_ID', '').strip()
    return token, chat


def notify(text):
    print(text)
    token, chat = configured_chat()
    if not token or not chat:
        return
    try:
        call_telegram(token, 'sendMessage', {'chat_id': chat, 'text': text})
    except RuntimeError as error:
        print(error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['chat-id', 'test'])
    args = parser.parse_args()
    if args.command == 'test':
        token, chat = configured_chat()
        if not token or not chat:
            raise SystemExit('KKUK_TELEGRAM_BOT_TOKEN과 KKUK_TELEGRAM_CHAT_ID를 등록하세요')
        try:
            call_telegram(token, 'sendMessage', {
                'chat_id': chat,
                'text': '✈️ Mr. Airplane 텔레그램 연결 테스트 성공! 이 메시지는 테스트 알림이에요.',
            })
        except RuntimeError as error:
            raise SystemExit(str(error)) from None
        print('텔레그램이 테스트 메시지 전송을 확인했어요.')
        return

    token = getpass.getpass('Mr. Airplane bot token: ').strip()
    if not token:
        raise SystemExit('봇 토큰을 입력하세요')
    try:
        bot = call_telegram(token, 'getMe', {})
        print(f'연결한 봇 @{bot["username"]}')
        updates = call_telegram(token, 'getUpdates', {'allowed_updates': '["message"]', 'limit': 100})
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    ids = {update['message']['chat']['id'] for update in updates if 'message' in update}
    if not ids:
        raise SystemExit('새 봇의 채팅에서 /start를 보낸 뒤 다시 실행하세요')
    for chat_id in sorted(ids):
        print(chat_id)


if __name__ == '__main__':
    main()
