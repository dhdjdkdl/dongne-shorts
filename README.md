# 동네경제학 쇼츠 자동 제작 (클라우드)

컴퓨터 없이 GitHub Actions + 텔레그램 봇으로 영상을 만든다.

- `jobs/<번호>_<주제>.json` 대본 (Claude가 올림), `jobs/<번호>_프롬프트.txt` ChatGPT 사진 프롬프트
- 사진은 텔레그램 봇으로 보내면 `images/<번호>/` 에 저장됨
- 10분마다 + 대본이 올라올 때마다 `bot.py` 실행 → 사진이 다 모인 대본을 렌더링해서 텔레그램으로 영상 전송
- 대본 형식은 `JOB_FORMAT.md`
- 비밀 설정(Settings → Secrets and variables → Actions): `TELEGRAM_BOT_TOKEN`, `GEMINI_API_KEY`
- 봇 명령어: /상태, /다시 07, /사진초기화 07, /도움말
