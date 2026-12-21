# 동네경제학 job JSON 형식

영상 1편 = JSON 파일 1개. `jobs/inbox/`에 넣으면 n8n이 자동으로 영상을 만든다.
사진은 `images/<id>/` 폴더에 넣는다 (예: `images/06/a.png`).

```json
{
 "id": "06",
 "slug": "카페컵사이즈",
 "title": ["카페 컵은", "왜 점점 커질까?"],
 "caption": "인스타 본문 + 해시태그(5개 이내, #동네경제학 맨 앞)",
 "pick": {"q": "내가 가게 사장이라면, 주문을?", "a": "키오스크로 받는다", "b": "직원이 받는다"},
 "quiz": {"q": "좌석이 100개인 비행기, 항공사는 표를 몇 장 팔까요?", "options": ["딱 100장", "100장보다 조금 더", "90장만"], "answer": 2},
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
- 둘 중 고르기 댓글 `"pick"` (2026-12-15, 매 영상 필수): 유튜브·인스타·스레드에 올린 뒤 각 계정이 댓글로 단다 → "질문 / 🅰️ a / 🅱️ b / 댓글로 A 또는 B 남겨 주세요! / 궁금한 동네 속 경제 이야기도 댓글로 적어 주시면 영상으로 풀어 드릴게요 🙌".
  - **"내가 사장이라면?" 형식** (2026-12-15 사용자 선택): 시청자를 운영하는 사람 자리에 세우고, 영상 속 운영 결정을 그대로 A/B로. 예) "내가 햄버거 가게 사장이라면, 메뉴를?" 🅰️ 늘린다 🅱️ 줄인다. 정답이 바로 안 보여야 함. "~해 본 적 있나요?" 같은 경험 묻기는 쓰지 않는다.
  - q 는 한 줄(30자 안팎), a·b 는 짧게(12자 안팎). 시리즈 영상도 똑같이.
  - 고정(pin)은 유튜브 API 에 없어서 사용자가 앱에서 손으로 (댓글 ⋮ → 고정). 열쇠에 youtube.force-ssl 권한이 있어야 댓글이 달린다.
- 유튜브 커뮤니티 퀴즈 `"quiz"` (2026-12-15, 매 영상 필수): 매주 월요일 09:00(KST) 봇이 이미 유튜브에 올라간 영상 하나(번호 순, 한 번 쓴 영상은 다시 안 씀, state quiz_done)의 퀴즈 글을 1:1 대화로 보내고, 사용자가 유튜브 앱 커뮤니티 "퀴즈"에 붙여 넣는다 (게시물 API 는 일부 파트너 전용 시범이라 자동 게시 안 됨). /퀴즈 로 바로 받기도 됨.
  - q 는 영상 속 숫자·사실·용어로 답이 딱 하나인 질문 (취향 질문 X, pick 과 다른 내용). options 2~4개, answer 는 1부터 센 정답 번호. 정답 위치는 영상마다 섞는다.
  - 글 뒤에 "💡 정답과 이유는 영상에 있어요 👉 영상 링크"는 코드가 붙인다.
- 유튜브 재생목록 `"playlist"` (2026-12-15, 일반 대본): 업로드 때 그 이름의 재생목록에 자동으로 넣는다(없으면 만듦). 지금 목록: "할인·서비스에 숨은 계산", "기다림과 흐름의 비밀", "사장님의 숨은 계산", "동네 가게는 왜 사라질까", "이 회사는 뭘로 돈을 버나"(2026-12-17: 편의점 본사·다이소·배달앱·은행·무료 앱 편, 화면 배지 없이 일반편으로 섞고 재생목록에서만 묶음) (설명은 playlists.json). 새 묶음이 필요하면 playlists.json topics 에도 설명을 넣는다. 시리즈 대본은 안 써도 "<기업>의 비밀" 목록에 편 순서로 들어간다.
- 기업 시리즈: `"series": {"name": "맥도날드", "ep": 1}` (선택 `"color": "#RRGGBB"`, 기본 빨강)을 넣으면 영상 위쪽 채널명 옆과 커버 사진 위에 "맥도날드의 비밀 1" 배지가 붙는다. 이때 title은 질문 두 줄만 쓴다. 없으면 평소 화면 그대로.

- 캡션 끝 질문 (2026-12-21 사용자, 43번부터): 고정 문구 "일상 속 경제와 운영관리, 동네경제학에서 풀어드려요." 바로 다음 줄에 댓글을 부르는 **구체적인 질문 한 줄**(?로 끝, 45자 안쪽), 그다음 빈 줄과 해시태그. 예) "여러분 동네 빵집은 마감 할인 하나요?" 막연한 "어떻게 생각하세요?" 대신 영상 속 장소·숫자를 묻는다. (pick 의 "경험 묻기 금지"는 유튜브 고르기 댓글에만 해당)

## 대본 점검 (2026-12-21 사용자: "주제랑 대본이 좋은지 판단하는 프로세스")
대본을 올리기 전에 두 단계로 점검한다. 49번부터 필수.

1. **점검표 `"review"` — 별도 심사 에이전트가 채운다** (2026-12-21 사용자: "다른 AI 에이전트가 따로", "점검은 오푸스가"). 대본을 쓴 Claude 가 스스로 채점하지 않고, 처음 보는 심사 에이전트(config.json "review_model", 기본 opus)를 불러 `tools/review_prompt.md` 지시대로 채점·사실 확인하게 하고 결과를 그대로 넣는다(`"by": "opus"`, `"round": n`). 미달이면 `fix` 를 보고 고쳐 다시 심사, **최대 2번 고쳐 쓰기**. 각 칸은 `{"ok": true/false, "why": "근거 한 줄"}`.
   - `friend_guess`: 친구가 제목만 듣고 바로 할 대답 / `real_answer`: 영상의 진짜 답. 둘이 같으면 뻔한 주제 → 주제를 바꾼다.
   - `topic` — 안뻔함*, 반전*(겉보기 이유 ≠ 진짜 원리, 손해처럼 보이는 계산된 선택), 안겹침*(기존·지운 대본과 장소·원리), 동네가게(누구나 가 본 가게·음식), 숫자계산(원 단위로 손해/이익 계산)
   - `script` — 첫문장*(상황 설명 아닌 발견), 핵심문장*, 사실출처*(실제 수치·연도·제도·연구는 확인해 sources 에, 가상 수치는 화면에 "예시"), 단정금지*, 숫자장면(draw 에서 숫자가 원인→결과로 바뀜)
   - `*` 는 꼭 통과. 10칸 중 8칸 이상 통과해야 올린다. 떨어지면 고쳐 쓰거나 예비 주제로 바꾼다.
   - 동네가게·숫자계산은 조회수 상위(13 빵집 20,518회·29 미리 만든 햄버거 14,936회)의 공통점 — 익숙한 음식 가게 + "미리 만들면/남으면 손해" 반전 + 원 단위 계산.
2. **`"sources"`** — 실제 수치·연도·연구·제도를 쓰면 `[{"claim": "무슨 사실", "url": "https://…"}]`. 영상·캡션엔 안 나오고 점검·기록용.
3. **형식 점검 `python tools/check_script.py jobs/<파일>.json`** — 문장 수 12~14, 자막 20자·2줄, 맞춤 장면 1~3개, 끝 문장, 캡션 형식(고정 문구·끝 질문·해시태그 5개·#동네경제학 맨 앞·시리즈 첫 줄), pick/quiz, 시리즈 외 브랜드명, 제목 겹침, sources·review. ❌ 가 없어야 push. push 뒤엔 GitHub Actions `check.yml` 이 다시 돌리고, ❌ 면 텔레그램 1:1 로 알린다.

```json
"sources": [{"claim": "2025 회계연도 순이익 약 81억 달러", "url": "https://investor.costco.com/..."}],
"review": {
 "by": "opus", "round": 1, "score": 9, "pass": true, "fix": ["…"],
 "friend_guess": "많이 팔아서 남긴다",
 "real_answer": "순이익 대부분이 연회비에서 나온다",
 "topic": {"안뻔함": {"ok": true, "why": "…"}, "반전": {"ok": true, "why": "…"}, "안겹침": {"ok": true, "why": "…"},
           "동네가게": {"ok": true, "why": "…"}, "숫자계산": {"ok": false, "why": "달러 단위 큰 숫자뿐"}},
 "script": {"첫문장": {"ok": true, "why": "…"}, "핵심문장": {"ok": true, "why": "…"}, "사실출처": {"ok": true, "why": "…"},
            "단정금지": {"ok": true, "why": "…"}, "숫자장면": {"ok": true, "why": "…"}}
}
```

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

## 사진 프롬프트 (ChatGPT) 작성 규칙 (2026-12-11 개정, 12-21 8·9번 추가)
이상하게 나온 사례에서 찾은 원인: ① 14 카페 "유리문을 여는 순간" → 문이 비현실적으로 크고 경첩·여닫는 방향이 어색함 (움직이는 순간 + 구조물). ② 19 식당 "4인석에 둘만 + 얼굴 안 보이게" → 두 사람이 테이블 반대편에 등을 지고 나란히 앉음 (얼굴 숨기기가 몸 방향을 비틀고, 자리 배치가 안 정해짐). ③ 24 휴지처럼 개수가 대본 핵심인데 문장 중간에 한 번만 나오면 개수가 틀리기 쉬움.
1. **꼭 보여야 할 것 먼저.** 사진마다 그 장면 자막의 핵심 요소 1~2개(개수·빈자리·크기 차이 등)를 정하고 프롬프트 둘째 문장에 쓴다. 개수는 "exactly two (2)"처럼 숫자로, 끝의 `Must show:` 줄에서 한 번 더 반복.
2. **카메라 위치와 배치를 구체적으로.** 어디서 찍는지(eye level from the aisle, at the short end of the table, straight on), 사람이 어느 자리에 어느 쪽을 보고 있는지(sitting across from each other, facing the table), 빈 것이 어디 있는지(two empty chairs on the near side, closest to the camera).
3. **얼굴은 숨기지 말고 작게.** "faces not visible / turned away / seen from behind"를 앉거나 일하는 사람에게 쓰지 않는다 (몸이 비틀림). 대신 "faces small, partly hidden or softly out of focus, not identifiable". 앉아서 먹는 사람은 반드시 "facing the table and their food". 손만 나오는 클로즈업, 걸어가는 뒷모습은 괜찮음.
4. **움직이는 순간·기계 구조 피하기.** 문 여는 중, 테이블 미는 중, 건네는 중 대신 그 앞이나 뒤의 멈춘 상태로 쓴다 (문은 닫혀 있고 사람은 문 앞에 서 있음). 문·의자·테이블·휴지걸이처럼 구조가 있는 물건에는 "standard size, normal proportions"를 붙인다.
5. **한 장면 한 가지.** 주요 요소 4개 이하. 나머지는 "in the background, out of focus". 1번 사진은 커버에도 쓰이니 제목의 핵심 요소가 가운데 크게.
6. **고정 꼬리문구:** "Realistic smartphone photo, natural proportions, physically plausible layout. No readable text, no company names, no brand logos, no watermarks." 다음 줄 `Must show: ...`.
7. **확인 줄.** 사진마다 프롬프트 아래에 한국어 `✅ 확인:` 한 줄 (받은 사진에서 볼 것)과 틀렸을 때 ChatGPT에 바로 보낼 고침 문장 한 줄 `↻ 틀리면:` 을 둔다 (예: "휴지 롤을 정확히 2개로, 하나는 거의 다 쓴 것으로 다시 그려줘"). 같은 대화에서 고쳐 달라고 하면 추가 비용 없이 다시 뽑을 수 있다.
8. **소재별 정형 문구 (소재가 나오면 아래 문구를 그대로 프롬프트에 넣는다).** ChatGPT 는 '그래프'·'은행'을 막연히 그리면 어디서 본 듯한 엉뚱한 그림을 낸다. 업종·물건은 한눈에 알아보는 사물로 지정한다.
   - **주식 앱 화면/차트:** "a Korean stock trading app screen: a candlestick chart with a volume bar chart underneath, a few thin gridlines. Korean convention: rising candles and rising volume bars are RED, falling ones are BLUE (never green). No numbers, no words, no app logos." 단순 꺾은선만 그리지 않는다. 한 화면에 오르는 차트와 내리는 차트를 같이 둘 땐 위·아래로 나누고 각각 색(상승 빨강·하락 파랑)을 적는다. 기본 색은 한국식이다(미국식 초록/빨강 금지). 영상 안 draw 장면의 색도 같은 규칙.
   - **은행:** 간판 글자는 비워도 업종이 보여야 한다. "bank branch with a visible ATM next to the entrance and teller windows with a counter seen through the glass, a blank sign". 은행·약국·병원·부동산처럼 간판이 없으면 구분이 안 되는 곳은 그 업종의 대표 사물 2개(은행=ATM+창구, 약국=초록 십자 간판 모양+약 진열장, 부동산=유리창 가득 붙은 매물 종이, 세탁소=옷 비닐커버가 걸린 행거, 편의점=냉장 음료 진열장+계산대)를 지정한다.
   - **돈:** "Korean won banknotes" 로 쓰고 "yellow-orange 50,000-won notes" 처럼 색을 적는다. 달러·엔 같은 외국 돈이 나오지 않게.
   - **가격표·꼬리표(옷):** 옷의 가격표는 목 안쪽 라벨이나 단추 구멍에 달려 있다. 소매·팔에 달았다고 쓰지 않는다. 신발은 혀 쪽, 가방은 손잡이, 병·통은 목에 걸린 종이.
   - **스티커·할인 표시:** 포장 윗면이나 옆면에 붙인 둥근 스티커. 글자는 없게.
   - **한국 일상 배경:** 거리는 "Korean street", 집은 "Korean apartment"(바닥 난방·현관 신발장 가능), 마트·카페는 한국식 진열. 서양식 교외 주택·미국 슈퍼 풍경이 나오지 않게 장소를 적는다.
9. **써 놓은 뒤 점검: "일상에서 실제로 그렇게 보이는가?"** 프롬프트마다 아래를 하나씩 확인하고, 하나라도 걸리면 고쳐서 올린다.
   1. 이 물건·화면이 실제로 있는 모양인가? (진짜 앱 화면, 진짜 매장 진열)
   2. 물건이 놓이거나 달리는 위치가 자연스러운가? (택은 목 라벨, 휴지는 걸이, 카트는 통로)
   3. 한국 관례와 맞는가? (상승 빨강·하락 파랑, 한국 지폐, 한국 거리)
   4. 글자 없이도 무엇인지 아는가? (간판이 비어도 ATM·창구·진열대로 업종이 보이는가)
   5. 구도에 물리적 억지가 없는가? (손 3개, 뒤집힌 화면, 공중에 뜬 물건)
   6. 개수가 대본과 맞고 `Must show` 에 한 번 더 있는가?
   7. 사용자가 사진을 받고 "이게 뭐야?" 할 장면이 없는가? (한 줄로 말해 보고 모호하면 사물을 더 구체적으로)
   점검 결과는 푸시 전에 스스로 한 줄 요약(고친 것)으로 보고서에 남긴다. 사용자가 사진을 받고 고쳐 달라고 한 내용이 있으면 이 규칙에 한 줄로 추가한다 (사례: 2026-12-21 41·42번 - 선 그래프가 주식 같지 않음, 상승/하락 색이 반대, 은행이 은행 같지 않음, 코트 택이 소매에 달림).

형식 예 (jobs/24_프롬프트.txt 참고):
```
──────────────── 1번 (첫 장면 · 두 롤짜리 휴지걸이) ────────────────
Photorealistic vertical photo, 4:5 ratio. <장소·카메라 위치>. <꼭 보여야 할 것, 숫자로>. <배경>. Realistic smartphone photo, natural proportions, physically plausible layout. No readable text, no company names, no brand logos, no watermarks.
Must show: exactly two rolls on one holder, one nearly empty and one full.
✅ 확인: 휴지 롤이 2개인가요? (하나는 거의 다 씀, 하나는 새것)
↻ 틀리면: 휴지 롤을 정확히 2개로, 왼쪽은 거의 다 쓴 것으로 다시 그려줘
```
