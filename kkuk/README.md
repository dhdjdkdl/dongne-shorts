# 꾹멈춰 (타이밍 게임 릴스, 리얼 3D)

물체가 카메라 쪽으로 날아와 빨간 손그림 윤곽에 딱 맞는 순간, 화면을 꾹 눌러 멈추는 게임.
동네경제학과 별개. 사진이 필요 없고 전부 코드로 만든다.

## 자동 업로드 (인스타만)
- 매일 19:07(한국) `kkuk.yml` 이 `auto.py new` 로 새 작업(안 쓴 Poly Haven 배경, 무작위 비행기 색·각도·첫 줄)을 만들고 렌더해 **꾹멈춰 인스타 계정에만** 릴스로 올린다. 스레드에는 안 올린다.
- 비밀 `KKUK_IG_TOKEN`(꾹멈춰 인스타 토큰)이 있어야 예약 실행이 돈다. 동네경제학 `IG_TOKEN`·`meta_tokens.enc` 와는 따로다 (꾹멈춰 토큰은 `ig_token.enc`).
- 기록: `state.json` (다음 번호, 쓴 배경, 올린 링크). 결과 알림은 동네경제학 봇 결과 창으로.
- 수동: Run workflow → job 비우면 새 작업, upload 체크하면 인스타에도 올림.

- 작업 파일: `kkuk/jobs/<번호>_<내용>.json` — 3D 모델 주소, 배경(Poly Haven HDRI 이름), 움직임, 화면 문구, 캡션
- 실행: Actions 탭 → `kkuk (꾹멈춰 3D 영상)` → Run workflow → 작업 파일 이름 입력 → 끝나면 실행 결과의 Artifacts 에서 mp4·캡션 받기
- 판정: 비행기 작업은 정답 한 프레임에만 `PERFECT!`를 표시한다. 다른 작업에서도 `text.early`와 `text.late`를 생략하면 정답 프레임에만 판정 문구가 나온다.
- 순서: `fetch_assets.py`(모델·배경 받기) → `scene.py`(블렌더로 배경 한 장과 물체 프레임 계산) → `compose.py`(윤곽선·문구·판정·효과음 → MP4와 캡션)
- 출력은 1080×1920, 30fps. 배경은 원래 해상도로 한 번 계산하고, 화면에 보이는 물체 영역만 기본 67% 해상도와 최대 10샘플로 계산한다. 무료 CPU 러너 기준 한 편 15분 이내가 목표이며 실제 시간은 모델과 화면 점유율에 따라 달라진다.
- 출처: 직접 만든 여객기 메시(`airplane.py`) / Poly Haven의 Blouberg Sunrise 2 (CC0) / Black Han Sans·Jua (OFL)

다른 영상을 만들 때는 기존 JSON을 복사해서 `model`, `background`, `motion`, `text`, `caption`을 바꾼다. 외부 모델은 `model.url`에 무료 라이선스 GLB 주소를 넣고 `model.procedural`을 제거한다. `model.length_m`은 장면에서의 모델 길이이며 `model.remove_parts`로 제외할 메시 이름 일부를 지정할 수 있다. 배경은 `background.polyhaven`에 HDRI 이름을 넣고 같은 에셋의 예비 HDR 주소를 `background.fallback_url`에 지정할 수 있다.

CC BY 에셋에는 해당 `model` 또는 `background` 안에 `license`와 `credit`을 넣는다. `credit`의 작품명, 저작자, 출처 링크, 라이선스 링크와 수정 내용을 캡션 끝에 덧붙인다. 영상별 품질 조정은 선택 항목인 `render.foreground_percent`, `render.samples`에서 할 수 있다.
