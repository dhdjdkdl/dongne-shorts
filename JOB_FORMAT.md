# 동네경제학 job JSON 형식

영상 1편 = JSON 파일 1개. `jobs/inbox/`에 넣으면 n8n이 자동으로 영상을 만든다.
사진은 `images/<id>/` 폴더에 넣는다 (예: `images/06/a.png`).

```json
{
 "id": "06",
 "slug": "카페컵사이즈",
 "title": ["카페 컵은", "왜 점점 커질까?"],
 "caption": "인스타 본문 + 해시태그",
 "segments": [
  {"say": "읽을 문장 (TTS용, 숫자는 한글로 풀어 써도 됨)",
   "sub": "화면 자막 1줄\n2줄까지",
   "scene": {"type": "photo", "img": "a.png", "chip": "가격 #03"}},
  {"say": "...", "sub": "...", "scene": "same"}
 ]
}
```

- 문장 1개 = 장면 1개. `"scene": "same"`이면 앞 장면을 그대로 쓴다.
- 60초를 넘기려면 문장 16~19개 정도 (문장당 평균 3.5초).
- 자막은 한 줄 18자 안팎, 최대 2줄.
- 기업 시리즈: `"series": {"name": "맥도날드", "ep": 1}` (선택 `"color": "#RRGGBB"`, 기본 빨강)을 넣으면 영상 위쪽 채널명 옆과 커버 사진 위에 "맥도날드의 비밀 1" 배지가 붙는다. 이때 title은 질문 두 줄만 쓴다. 없으면 평소 화면 그대로.

## 장면 틀 (scene.type)

| type | 필드 | 용도 |
|---|---|---|
| photo | img, chip(선택) | 실사 사진 (4:5로 자동 자르기) |
| card | lines: [["작은 글", false], ["큰 글", true]] (1~3줄) | 결론·핵심 문장 (어두운 배경) |
| compare | top(선택), left/right: {title, mark, sub, good} | 두 가지 비교 (O/X 등) |
| bars | heading, items: [{label, value 0~1, hi}], note, note_color | 막대 비교 |
| list | heading, items: [문자열], hi_from(이 번호부터 빨강) | 목록·계획 vs 실제 |
| flow | steps: [2~4개], hi(강조 칸 번호), note | 흐름·동선 |
| big | label, value(큰 글자), color, sub | 숫자 하나 강조 (1/3 등) |
| steps | heading, items: [2~4개] | 번호 매긴 요약 |

공통: 모든 scene에 `"dark": true/false`를 붙일 수 있다. (`"chip"`은 2026-12-07부터 화면에 나오지 않음 — 적어도 무시됨)

화면 배치 (2026-12-07): 제목은 y 262~ (릴스 탭 3:4 잘림 피함), 그림 영역은 91% 크기로 y 492부터. draw 좌표(0~1080, 0~1350)와 "중요한 건 y 960 위" 규칙은 그대로.
커버: 렌더할 때 `out/..._cover.png` (위 사진 + 아래 큰 질문)를 같이 만들고 봇이 영상과 함께 파일로 보낸다. 커버만 다시 받으려면 `jobs/covers_request.txt` 에 번호(한 줄씩) 또는 `all` 을 적어 push.
색 이름: red, green, navy, yellow, orange, gray


## 움직임 (자동)
- 모든 장면은 요소가 차례로 등장한다: 사진은 천천히 줌/이동, 막대는 차오름, 숫자는 카운트(10 이상), O/X·카드는 튀어나옴, 화살표는 그려지듯.
- `"reveal": "seg"` (bars, list, flow, steps, card, compare): 같은 장면이 여러 문장에 걸칠 때 문장이 바뀔 때마다 항목이 하나씩 나온다.
- photo: `"move": "in" | "out" | "left" | "right"` (생략 시 번갈아).

## 맞춤 그림: type "draw"
영상마다 그 주제에만 맞는 그림(매장 동선, 배치도, 가격표 비교 등)을 직접 배치한다. 1편에 1~3개 권장.
좌표: 그림 영역 기준 x 0~1080, y 0~1350. **자막이 y 1000~1220을 가리므로 중요한 건 y 960 위에.** 칩은 왼쪽 위 (0~300, 0~62).

```json
{"type": "draw", "chip": "동선 #04", "dark": false, "elements": [
 {"t": "rect", "x": 60, "y": 100, "w": 960, "h": 840, "r": 28, "fill": "white", "stroke": "navy", "sw": 6},
 {"t": "label", "x": 800, "y": 185, "w": 330, "h": 110, "text": "1+1 음료", "fill": "sky", "size": 50},
 {"t": "person", "x": 170, "y": 820, "s": 0.8},
 {"t": "arrow", "pts": [[170, 690], [170, 185], [620, 185]], "color": "blue", "width": 10, "dur": 1.0},
 {"t": "label", "x": 830, "y": 45, "w": 360, "h": 70, "text": "담은 물건 3개", "seg": 1, "delay": 2.0}
]}
```

| t | 필드 | 기본 애니메이션 |
|---|---|---|
| rect | x, y, w, h, r, fill, stroke, sw | fade |
| circle | x, y(가운데), r, fill, stroke | pop |
| label | x, y(가운데), w, h, text(\n 가능), size, fill, color, stroke | pop |
| text | x, y(위쪽), text, size, color, weight(black/bold/medium), align(center/left/right) | fade |
| arrow / line | pts [[x,y],…], color, width, dash(점선 간격), head | draw (그려지듯) |
| poly | pts, fill, stroke | fade |
| person | x, y(발 위치), s(크기), color | pop |
| img | src(images/<id>/ 안 파일), x, y, w, h, r | fade |

등장 시각: `"at": 초` (장면 시작 기준) 또는 `"seg": n, "delay": 초` (그 장면의 n번째 문장 시작 기준, 0부터). 둘 다 없으면 0.12초 간격으로 차례로.
애니메이션: `"anim": fade | pop | slide | slide_left | wipe | wipe_up | draw | none`, `"dur": 초`.
반복: `"repeat": {"n": 5, "dx": 90, "dy": 0, "every": 0.07}` (줄 선 사람 5명 등).
색: navy, white, cream, yellow, orange, red, green, blue, sky, pink, gray, mute, light, black, 또는 "#RRGGBB".
같은 자리에 나중 요소를 겹치면 바뀌는 효과(예: 담은 물건 1개 → 2개)를 낼 수 있다.
