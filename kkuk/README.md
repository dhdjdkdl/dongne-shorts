# 꾹멈춰 (타이밍 게임 릴스, 리얼 3D)

물체가 카메라 쪽으로 날아와 빨간 손그림 윤곽에 딱 맞는 순간, 화면을 꾹 눌러 멈추는 게임.
동네경제학과 별개. 사진이 필요 없고 전부 코드로 만든다. **아직 수동 실행 전용** (세부사항 다듬는 중).

- 작업 파일: `kkuk/jobs/<번호>_<내용>.json` — 3D 모델 주소, 배경(Poly Haven HDRI 이름), 움직임, 화면 문구, 캡션
- 실행: Actions 탭 → `kkuk (꾹멈춰 3D 영상)` → Run workflow → 작업 파일 이름 입력 → 끝나면 실행 결과의 Artifacts 에서 mp4·캡션 받기
- 순서: `fetch_assets.py`(모델·배경 받기) → `scene.py`(블렌더로 배경 1장 + 물체 프레임) → `compose.py`(윤곽선·문구·ms 판정·효과음 → mp4)
- 걸리는 시간: 6초 영상 1편에 약 35~40분 (GitHub 무료 컴퓨터, 그래픽카드 없음)
- 출처: 차 = Car Concept by Eric Chadwick (DGG), CC BY 4.0 → 캡션에 표기 필수 / 배경 = Poly Haven, CC0 / 글꼴 = Black Han Sans·Jua, OFL
- 아직 안 한 것: 텔레그램 전송, 인스타 업로드, 예약 실행, 720p로 가볍게 하기
