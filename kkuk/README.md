# 꾹멈춰 (타이밍 게임 릴스, 리얼 3D)

물체가 카메라 쪽으로 날아와 빨간 손그림 윤곽에 딱 맞는 순간, 화면을 꾹 눌러 멈추는 게임.
등록된 배경과 Blender에서 만든 3D 비행기를 합성한다.

## 자동 업로드 (인스타만)
- GitHub의 매일 19:07(한국) 예약 실행은 기본 브랜치의 `kkuk.yml`을 사용한다.
- 비밀 `KKUK_IG_TOKEN`(꾹멈춰 인스타 토큰)이 있어야 예약 실행이 돈다. 동네경제학 `IG_TOKEN`·`meta_tokens.enc` 와는 따로다 (꾹멈춰 토큰은 `ig_token.enc`).
- 작업 번호, 사용한 배경과 게시 링크는 실행한 브랜치의 `kkuk/state.json`에 남긴다.
- `kkuk-gpt` 버전을 실행하려면 Run workflow의 Branch에서 `kkuk-gpt`를 고른다. job을 비우면 새 작업을 만들고 upload를 체크하면 인스타에도 올린다.

- 작업 파일: `kkuk/jobs/<번호>_<내용>.json` — 3D 모델, 배경, 움직임, 화면 문구, 캡션
- 실행: Actions 탭 → `kkuk (꾹멈춰 3D 영상)` → Run workflow → 작업 파일 이름 입력 → 끝나면 실행 결과의 Artifacts 에서 mp4·캡션 받기
- 상단에는 `STOP THAT PLANE!`과 `Tap when it fits the red outline`을 고정한다. 개별 작업은 `text.top`과 `text.sub`에서 문구를 바꿀 수 있다. 판정은 정답 한 프레임에만 `PERFECT!`를 표시한다. 자동으로 만드는 작업의 캡션과 해시태그도 영어로 쓴다.
- AI 생성 배경을 쓴 작업은 인스타에 게시할 때 `AI 정보` 라벨을 요청한다. 다른 AI 생성 요소를 사용한 개별 작업은 작업 JSON에 `"is_ai_generated": true`를 지정할 수 있다.
- 순서: `fetch_assets.py`(모델·배경 받기) → `scene.py`(블렌더로 배경 한 장과 물체 프레임 계산) → `compose.py`(윤곽선·문구·판정·효과음 → MP4와 캡션)
- 출력은 1080×1920, 30fps. 배경은 원래 해상도로 한 번 계산하고, 화면에 보이는 물체 영역만 기본 67% 해상도와 최대 10샘플로 계산한다. 무료 CPU 러너 기준 한 편 15분 이내가 목표이며 실제 시간은 모델과 화면 점유율에 따라 달라진다.
- 완성 MP4 한 편에 같은 장면과 효과음이 총 3회 나온다. 기본 4.5초 장면은 13.5초 영상이 되며 회차마다 정답 프레임이 한 번 나온다. 개별 작업에서 `repeat_count`를 `1`로 정하면 한 회만 출력한다.
- 출처: 직접 만든 여객기 메시(`airplane.py`) / Poly Haven의 Blouberg Sunrise 2 (CC0) / Black Han Sans·Jua (OFL)

다른 영상을 만들 때는 기존 JSON을 복사해서 `model`, `background`, `motion`, `text`, `caption`을 바꾼다. 외부 모델은 `model.url`에 무료 라이선스 GLB 주소를 넣고 `model.procedural`을 제거한다. `model.length_m`은 장면에서의 모델 길이이며 `model.remove_parts`로 제외할 메시 이름 일부를 지정할 수 있다. 배경은 `background.polyhaven`에 HDRI 이름을 넣고 같은 에셋의 예비 HDR 주소를 `background.fallback_url`에 지정할 수 있다.

CC BY 에셋에는 해당 `model` 또는 `background` 안에 `license`와 `credit`을 넣는다. `credit`의 작품명, 저작자, 출처 링크, 라이선스 링크와 수정 내용을 캡션 끝에 덧붙인다. 영상별 품질 조정은 선택 항목인 `render.foreground_percent`, `render.samples`에서 할 수 있다.

## 배경 PNG

새 자동 작업은 저장소에 등록한 PNG 배경만 사용한다. `background.variation`(좌우 뒤집기·확대·좌우 위치·색감 warm/cool/dusk/haze)을 무작위로 넣어 같은 그림도 매번 다르게 보이게 한다. 실제 도시(real_city)는 뒤집지 않는다.

자동 제작은 먼저 최근 덜 사용한 기체를 고르고, `kkuk/aircraft.json`에 등록된 그 기체의 `backgrounds` 후보에서 덜 사용한 조합을 고른다. 동률이면 전체 영상에서 덜 쓴 배경을 먼저 고른다. 가능한 경우 직전 편과 다른 배경을 사용한다. `approach_deg`는 기체별 비스듬한 접근 각도 범위다. 서울과 뉴욕은 실제 랜드마크를 반영한 생성 이미지다. 캡션에는 작업에 등록한 `credit`을 붙인다.

배경을 추가할 때는 비행기와 문구가 없는 세로 PNG를 `kkuk/backgrounds/`에 넣고 `catalog.json`에 파일 이름, 표시 이름, 출처를 등록한다. 자동 제작에 쓰려면 기체의 `backgrounds` 목록에도 파일 이름을 추가한다. `sky_bottom`은 화면 위에서부터 방해물 없는 하늘이 끝나는 비율이다. 정답 프레임의 기체와 윤곽선에 화면 가장자리와 스카이라인 위 여백이 있어야 렌더링이 시작된다.

개별 작업은 `background.png`에 배경 파일 이름을 지정할 수 있다. 자동 제작과 수동 작업 모두 등록된 PNG의 `sky_bottom`과 `lighting`을 기본값으로 쓴다. PNG 배경에서 비행기의 착륙장치는 기본적으로 접힌다. 활주로 착륙 장면을 만들 때는 개별 작업에서 `model.gear_down`을 `true`로 설정하고, 경로를 활주로 방향에 맞춘다.

## 비행기 모델

`kkuk/aircraft.json`에 쌍발 여객기, 후방 엔진 지역 제트기, 쌍발 터보프롭, 4발 대형 화물기, 민간 고속 델타 제트기가 등록돼 있다. 자동 제작은 최근 사용한 기체를 제외하고 사용 횟수가 적은 기체를 고른다. 기체마다 전용 도색과 정답 거리, 접근 높이를 적용하며, 터보프롭은 영상에서 프로펠러가 회전한다.

기수 곡면과 조종석 창, 날개 뿌리, 엔진 흡입구와 배기 끝부분은 3D 메시에서 표현한다. 도시와 하늘 PNG 장면에서는 방향성 햇빛과 환경광이 기체 표면의 반사와 그림자를 만든다.

개별 작업의 `model.procedural`은 `airplane`로 지정하고 `model.variant`에 `narrowbody`, `regional`, `turboprop`, `cargo`, `delta` 중 하나를 넣는다. `model.variant`를 생략한 기존 작업은 기본 쌍발 여객기로 렌더링된다. 각 기체의 권장 `model.length_m`, `motion.target_distance_m`, `model.livery` 값은 모델 목록에서 확인할 수 있다.

## Mr. Airplane 전용 텔레그램 봇

1. 텔레그램의 [@BotFather](https://t.me/BotFather)에서 `/newbot`으로 별도 봇을 만들고 새 봇 대화에 `/start`를 보낸다.
2. 저장소 폴더에서 `python kkuk/telegram_bot.py chat-id`를 실행한 뒤 숨김 입력창에 새 토큰을 입력한다. 표시된 숫자가 대화 ID다.
3. GitHub 저장소의 **Settings → Secrets and variables → Actions**에 새 봇 토큰을 `KKUK_TELEGRAM_BOT_TOKEN`, 대화 ID를 `KKUK_TELEGRAM_CHAT_ID`로 등록한다.

게시 옵션을 켜면 완성 MP4와 작업 번호를 먼저 전용 봇 대화로 보낸다. 전송 성공 후 기본 30분 동안 기다렸다가 해당 MP4를 **꾹멈춰 인스타 계정**에 게시한다. GitHub의 Actions 변수 `KKUK_REVIEW_MINUTES`로 1~90분 사이에서 조정할 수 있다. 시안 전송이 실패하면 실행이 게시 단계로 진행되지 않는다.

수정할 부분이 있으면 대기 중에 Codex나 Claude에게 작업 번호와 원하는 변경을 알려준다. 에이전트는 메시지에 있는 GitHub 실행 링크의 **시안 검토 대기** 상태를 확인하고 **Cancel workflow**로 먼저 멈춘다. 작업 JSON은 시안을 보내기 전에 브랜치에 저장되므로, 같은 작업을 수정해 새로 실행하면 수정본에 대해 검토 시간이 다시 시작된다.

알림만 확인하려면 Actions에서 실행할 브랜치를 고르고, 작업 이름에 `telegram-test`를 입력한 뒤 `upload`를 끈 상태로 실행한다. 이 모드는 텔레그램 테스트 메시지 한 건을 보낸다.
