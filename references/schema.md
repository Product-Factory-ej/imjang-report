# data.json 규격

보고서는 이 JSON 하나로 그려진다. **값이 없는 키는 빼거나 비워 두면 해당 칸·섹션이 자동으로 숨는다.** 없는 값을 지어내 채우지 않는다.

금액 숫자 필드(`appraisal`, `minPrice`, `price`, `amount`, calc의 모든 금액)는 **원 단위 정수**. 나머지 표시용 필드는 문자열 그대로 보여준다(예: `"5,000 / 110"`, `"2.95억"`).

이미지 필드(`src`, `card`)에는 작업 폴더 기준 상대경로(`img/photo1.jpg`)를 넣는다. 빌드 스크립트가 data URI로 바꿔 HTML 한 파일에 넣는다.

## meta
| 키 | 설명 |
|---|---|
| kind | `"물건추천"` 또는 `"임장보고서"`. 물건추천이면 현장 사진·부동산 조사·관리실 조사 섹션과 "손품 vs 현장"이 숨는다. 스터디원이 편집 모드의 [임장보고서로 바꾸기]로 바꿀 수 있다 |
| kindFrom | [임장보고서로 바꾸기]를 누르면 원래 구분(`"물건추천"`)이 기록된다. 이 값이 있을 때만 [물건추천으로 되돌리기]가 보인다. Claude가 쓰지 않는다 |
| type | `"아파트"` `"빌라"` `"오피스텔"` `"근린주택"` `"근린상가"` `"지식산업센터"` (지산은 상업용 중개사 양식 + 층별 입주 업종) |
| title | 보고서 제목 (예: "강서구 방화동 라센트로 602호 (투룸 오피스텔)") |
| date / fieldDate / author | 작성일, 임장일(임장보고서일 때만 보임 · 편집 모드 맨 위에서 고칠 수 있음), 작성자(닉네임, 여러 명이면 쉼표) |
| areaText | 히어로 카드에 보일 면적 요약 (예: "전용 13.47평 · 6층") |
| pinLabel | 지도 본건 핀 이름 (예: "라센트로 602호") |
| fetchedAt | 레벨업 MCP 조회일 (예: "2026-11-08") — MCP 출처 표시에 함께 보인다 |
| auctionSite | 경매 정보를 붙여넣은 사이트 이름 (예: `"굿옥션"`). 출처 태그에 이 이름이 나온다. 생략하면 "옥션원" |
| savedAt | HTML의 저장 버튼이 자동으로 기록. Claude가 쓰지 않는다 |

## auction — 옥션원 복붙 내용 (출처 태그: 옥션원)
`lat, lng`(본건 좌표 — plan.md 3-1 좌표 찾기 참고. 비어 있으면 지도에 핀이 안 올라가고, 사용자가 HTML 편집 모드의 [본건 위치] 칸에 구글 지도 좌표·링크를 붙여넣어 채울 수 있다), `caseNo, itemNo, court, saleDate, category, address, roadAddress, appraisal, minPrice, bidDeposit, landArea, buildingArea, saleItems, startDate, caseName, owner, debtor, creditor, claimAmount, summary(한 줄 물건설명), photos[{src,caption}]`
- `rounds[]`: `{round, date, price, result}` — 진행 중인 회차의 result에 "진행"을 넣으면 강조된다
- `extra[]`: `[["라벨","값"], ...]` 위 키에 없는 정보지 항목

## appraisal — 감정평가서 (선택, 출처 태그: 감정평가서)
감정평가서 PDF를 받으면 `scripts/extract_appraisal.py`로 꺼낸 결과를 넣는다. "물건 현황" 섹션의 매각물건현황 아래에 카드로 나온다.
`firm`(감정평가법인), `date`(가격시점), `survey`(현장조사 기간), `notes[[항목, 내용]]`(요항표: 위치 및 주위환경 · 교통상황 · 이용상태 등), `images[{src, caption, group}]` — group `"photo"` 사진(위), `"doc"` 도면(아래): caption에 "구조도 · 평면 · 배치도 · 건물개황도"가 들어가면 "내부구조도"로 한 장씩 전체 폭, 나머지는 "위치도"로 작게. 스캔본에서 꺼낸 그림은 caption이 비어 있으니 PDF를 보고 채운다 (내부구조도 caption 규칙은 plan.md 2-2)
- 슬라이드에서는 내부구조도 쪽 그림이 "내부구조도" 장으로 따로 나간다(물건 현황 다음 · 4장까지 · 잘라 내지 않고 통째로). 위치도 쪽 첫 그림은 "해당지역 조사" 옆에 들어간다
- 요항표 중 매각물건현황 위치 문장과 같은 항목(한두 글자 다른 것 포함) · 건물의 구조는 화면에서 자동으로 빠진다
- 사진은 감정 당시 모습이라 화면에 가격시점 날짜와 "지금과 다를 수 있다"는 안내가 함께 나온다
- 개인 소유자 · 임차인 실명이 PDF에 있어도 보고서에는 가려서 쓴다

## units[] — 여러 호실 (선택)
사건번호가 다른 호실을 한 보고서에 넣을 때. 있으면 개요·매각물건현황·권리·현장 사진이 호실 탭으로 나뉜다.
`{label, auction{caseNo, saleDate, address, roadAddress, appraisal, minPrice, bidDeposit, landArea, buildingArea, saleItems, startDate, caseName, owner, debtor, creditor, rounds[], extra[]}, saleStatus{…아래와 같음}, rights{…아래와 같음}, photos[{src, caption, memo}]}`
- 이때 최상위 `auction`은 건물 공통: `lat, lng, court, category, address, roadAddress, summary, photos`. caseNo·감정가·최저가를 비워 두면 호실 값을 모아 자동 표시(감정가·최저가 합계).
- 최상위 `photos`는 건물 · 공용부 사진, 호실 내부는 `units[i].photos`.

## location — 물건 분석·입지
- `points[]` 입지 포인트 3~4개 (문장) — 작성자 입력
- `stations[]` `{name, line, distance, note}` — MCP 역 조회 결과 표. distance 예: "280m · 도보 약 4분" (직선거리 ÷ 67m/분)
- `map` 입지 지도:
  - `confirmed` 본건 좌표가 정확하면 true. 주변 지번·역 기준 근사값이면 false → 지도에 "근사값" 안내, 입력 현황에 미완료로 잡힘
  - `radius` 본건 주변 점선 원(m): 300 / 500 / 1000 / 2000 또는 생략
  - `markers[]` `{lat, lng, label, kind, note}` — kind: `station` 역, `school` 학교, `mart` 마트·상권, `comp` 비교 물건, `issue` 호재, `etc`
  - `center`, `zoom` 생략 가능 (본건 중심, 입지 16 / 지역 14)
  - `gview` 구글 지도 종류 `"m"` 지도(기본) / `"k"` 위성, `gzoom` 확대 단계(입지 16, 지역 14 기본, 10~19)
  - `hidePins` 핀 레이어 숨김 여부, `dx`/`dy` 핀 레이어 위치 보정(px) — 스터디원이 HTML에서 조정
  - 구글 지도는 본건 좌표 중심으로 고정되고 markers·radius가 그 위에 겹쳐진다. 본건에서 각 핀까지 직선거리는 선 위에 자동 표시되므로 note에 거리를 쓰지 않는다
  - `capture`, `captureCaption` 지도 캡처 이미지(카카오맵·네이버지도 등)와 설명 — 지도 아래에 함께 보인다. 스터디원이 편집 모드에서 올릴 수도 있다
  - `bg` 지도 배경 그림 — **빌드 스크립트(한국 인터넷) 또는 보고서의 [저장](브라우저)이 채운다(Claude가 쓰지 않는다)**. 없으면 보고서 화면이 브이월드 타일을 바로 불러온다. `src: "google"`이면 구글 지도로 보인다. `{"<지도 id>": {src, by, center:[위도, 경도], zoom, type, w, h, scale, at}}`. id: `location` · `region` · `market`(번호 보기) · `market-rent|jeonse|sale`(카드 지도). by `vworld`|`naver`, type `m` 지도 / `k` 위성, w×h는 화면에 보이는 크기(css px, 그림 실제 픽셀은 ×scale). center · zoom · type이 지금 지도 상태(본건 좌표 · gzoom · gview)와 같을 때만 구글 대신 깔린다 — 다르면 구글로 보이고 다음 빌드 때 새로 받는다
  - `src` 배경 고르기(화면 탭): `img` 지도 그림 · `kakao` · `google` (생략하면 카카오 코드가 있으면 카카오, 아니면 맞는 그림이 있으면 그림, 아니면 구글)
- `images[]` 지도 캡처 등 보조 이미지 (선택)
카카오맵·네이버지도 링크는 주소로 자동 생성된다.

## region — 해당지역 조사
`reason`(투자 선정 이유 한 줄), `issues[] {title, desc}`(호재·이슈), `notes[]`, `images[]`, `map`(location.map과 같은 구조 — 호재 위치는 kind `issue`, 기본 radius 1000)
- `age` 건물 노후도 지도 — **빌드 스크립트가 채운다(Claude가 쓰지 않는다)**. 빌라 · 근린주택이면 브이월드로 본건 반경 약 500m 건물을 사용승인 연수별 색(30년 이상 빨강 · 20~30년 주황 · 10~20년 초록 · 10년 미만/2017년 이후 신축 추정 파랑)으로 칠한 그림 `{src, center, zoom, w, h, at, for, total, bands[{name, color, n}], self, basis}`. 다른 유형도 넣으려면 `ageMap: true`, 빼려면 `ageMap: false`.
- `zones` 주변 정비구역 — **빌드 스크립트가 채운다(Claude가 쓰지 않는다)**. 모든 유형에서 브이월드 지구단위계획 중 정비 관련 이름(재개발 · 재건축 · 재정비 · 정비구역 · 모아타운 … 또는 "장위9구역"처럼 번호 붙은 구역)을 본건 반경 2km에서 찾아 경계 · 번호 지도로 그린 것 `{v, src, center, zoom, w, h, at, for, radius, total(반경 안 전체 수), list[{no, name, kind, dist(m, 경계까지 · 0이면 구역 안)}](가까운 15곳), basis}`. 찾지 못하면 src 없이 `list: []`(없다는 뜻이 아니다 — 이 자료에 없는 구역이 있다). 빼려면 `zoneMap: false`.

## building — 건축물대장·토지이용 (출처: 레벨업 MCP)
`name, mainUse, etcUse, zoning, landArea, totalArea, bcRat, vlRat, floorsText, structure, useAprDay, units, parking, elevator, violation(true/false/생략), violationNote, images[]`
- `officialPrice` 공시가격(원 정수) · `officialPriceYear` 기준 연도 — 빌라는 "공시가격 · 전세 보증보험 상한" 카드가 항상 나오고, 값이 있으면 상한(공시가 × 126%)을 자동 계산한다. 다른 유형은 값이 있을 때만 나온다. 공동주택 공시가격은 레벨업 MCP에 없어서 사용자가 준 값만 넣는다(작성자가 편집 모드에서 넣을 수도 있다)
- `floors[]` `{floor, use, area(㎡ 숫자 문자열), note, warn(위반·옥탑 등 강조)}` — 근린주택·통상가는 필수, 위층부터 아래층 순서
- `floorsNote` 제시외 건물 등 보충 설명

## saleStatus — 매각물건현황·감정평가 (옥션원)
`items[] {kind, desc, area, price, note}`, `position[]`(현황 위치 문장), `note`(비고 — 빨간 강조 박스)

## rights — 권리 분석 (옥션원)
`baseRight, claimDeadline, assumeAmount, dividendNote, memo, images[]`
- `tenants[]` `{name, part, moveIn, fixed, claim, deposit, opposing, expected, note}` — opposing에 "있음"이면 빨간 행
- `tenantNote[]` 임차인 관련 기타사항 문장
- `registry[]` `{no, date, kind, holder, amount, note, status}` — note에 "말소기준"이 들어가면 노란 행, status "인수"면 빨간 행
- `checks[]` 확인할 것

## photos · brokers · mgmt — 현장 사진 · 부동산 조사 · 관리실 조사 (임장보고서만)
schema-field.md. 물건추천에서는 섹션이 숨는다.

## extraSections[] — 유형별 추가 분석
`{title, src("field"|"mcp"|"input"|"auction"|"appraisal"), lead, text, kv[[k,v]], table{cols, rows, num[]}, bullets[], images[]}` — 감정평가서 거래사례 · 같은 건물 평가전례 표는 src `"appraisal"`
images는 편집 모드에서 [+ 이미지 추가]로 더할 수 있다(층 도면·배치도). 섹션 제목은 유형에 따라 자동: 아파트 "단지 · 동별 선호도", 근린상가 "상권 분석", 지식산업센터 "단지 · 입주 업종", 근린주택 "건물 · 주변 분석", 오피스텔 "단지 · 수요 분석".

## market — 물건 비교·시세 분석
- `stats[] {label, value}` 맨 위 요약 숫자 4개 내외
- `summary` 한 줄 결론
- `comps[]` 비교 물건 카드: `{group, src, self(본건이면 true), tag, name, addr, specs, 매매, 전세, 월세, 평당, 전용평당, 공급평당, 전용률, 수익률, 기타, note}` — 지산은 전용평당·공급평당·전용률을 함께 — group 값으로 카드 묶음이 나뉜다 (예: "본건 매물 (온라인)", "주변 매물 (온라인)", "오프라인 매물 (중개사)")
- `tables[]` 실거래 표: `{title, src, note, cols[], rows[][], num[](오른쪽 정렬 열 index), selfKey(이 문자열이 든 행 강조), mapDup}`
  - `mapDup: true` — 카드 지도에 이미 나온 사례를 모은 표(매매 호가 · 매매 실거래 · 분양 거래 · 임대 매물 — 평균 · 통계 표만 빼고). 카드 보기에서는 숨고(지도 아래 "표 n개는 숨겼어요" 안내), 번호 보기 · 휴대폰 미리보기에서만 보인다. 표에만 있는 값(평당가 · 권리금 · 출처 · 확인일)은 카드 `lines`에도 넣는다
- `images[]` 참고 화면 캡처
- `map` **카드 지도** (넓은 화면에서 매물 정보를 지도 위 카드 + 점선 화살표로 보여줌. 폭 700px 미만 화면 · 휴대폰 미리보기(정적 화면)는 번호 핀 + 표로 자동 전환. 인쇄는 화면에서 보던 모양 그대로 A4 폭에 맞게 줄여서 나온다):
  - `view: "card"` 카드 보기로 시작 (생략하면 번호 보기). 스터디원이 [카드 보기 / 번호 보기]로 바꿀 수 있다
  - markers[]에 카드용 키: `key` 큰 숫자(핵심 가격) · `lines[]` 카드 줄(한 줄에 하나) · `sub` 건물명(머리글 아래 빨간 글씨, 선택). `lines`가 없으면 `note`를 " · "로 나눠 보여준다. `note`는 번호 보기 표의 한 줄 요약으로 계속 쓴다
  - 형광펜: `==노랑==` `++초록++` `^^하늘^^` `!!주황!!`(거래일 · 매각일 · 확인일 — 짝이 맞을 때만) (label · key · lines · headline · memo 어디서나)
  - **사례 종류별로 지도를 한 장씩 그린다**: kind `rent` 월세·임대 → "월세 비교 사례"(상가·지산은 "임대"), `jeonse` 전세 → "전세 비교 사례", `sale` 매매·실거래 → "매매 비교 사례", `auction` 경매 낙찰 → "경매 낙찰 사례"(보라). 핀이 있는 종류만 지도가 생긴다(편집 모드에서는 상가·지산은 임대·매매, 주거용은 월세·전세·매매 지도가 비어 있어도 나와서 클릭으로 첫 사례를 넣을 수 있다 — 낙찰 지도는 `auctions.cases`가 있을 때). 같은 건물의 월세 매물과 매매 매물은 핀을 따로 만든다(같은 좌표, kind만 다르게). 한 지도에 사례가 7곳 이상이면 카드가 자동으로 작아진다
  - 지도마다 그 종류의 핀이 다 들어오도록 확대 단계를 자동으로 낮춘다(`gzoom`이 최대값)
  - 결론 박스: `headline`(월세·임대 지도) · `headlineJeonse`(전세 지도) · `headlineSale`(매매 지도) · `headlineAuction`(경매 낙찰 지도)
  - `memo[]` 첫 번째 지도 오른쪽 위 메모 박스 (작성자 말만. Claude가 결론을 쓰지 않는다)
  - `cx, cy`(카드) · `headPos{rent|jeonse|sale: {x, y}}` · `memoX, memoY` 위치(%) — 스터디원이 편집 모드에서 끌어 옮기면 저장된다. Claude는 쓰지 않는다(자동 배치)
  - 현장 사례 핀(`src: "field"`) · 현장 조사 사례 표(`field`)는 schema-field.md
- `auctions` **인근 낙찰사례** (물건추천 · 임장보고서 "물건 비교 · 시세 분석"의 카드, 슬라이드) — 옥션원 인근매각물건 · 매각사례분석 붙여넣기(plan.md 2-3), 스터디원 조사 자료
  `{title, src("auction"|"user"), source(출처 문장 — 슬라이드 노트), lead(검색 조건), summary{title, cols, rows, num, note}(매각 통계 · 유형별 요약), bullets[](해석),
  cases{title, cols, rows, num, grayKey("HUG" — 이 글자가 든 행을 회색), selfKey(본건 단지 · 건물명 — 노란 행), note, mapDup},
  ongoing{title(생략하면 "같은 단지 진행 중 경매"), lead, cols, rows, num, selfKey(본건 사건번호 — 노란 행), note}(같은 건물 · 단지에서 **지금 진행 중인** 경매 — plan.md 2-4),
  basis[{title, lead(표 위 한 줄 — 조회 범위 등), cols, rows, bullets[], slide(슬라이드 제목 — 같은 제목끼리 한 쪽에 모은다. 없으면 "낙찰 기준점 · 본건 적용")}](유형별 해석 · 기준점 · 본건 적용 · 낙찰 물건 실거래 표 — 표마다 해석)}`
  - `cases.mapDup: true` — 사례를 낙찰 카드 지도(kind `auction`)에 핀으로 올렸을 때. 보고서 카드 보기에서는 표가 숨고, 슬라이드에는 사건번호 · 입찰 수까지 있는 표가 그대로 나온다
  - `ongoing` — 낙찰된 사례가 아니라 **아직 매각 전인 사건**이다(낙찰가 칸이 없다 · 다음 기일과 최저가를 적는다). 본건도 한 줄로 넣어 견주게 하고 `selfKey`로 강조한다. 보고서의 낙찰사례 카드(사례 표 아래) · 슬라이드 "같은 단지 진행 중 경매" 장 · AI 코멘트 근거 자료에 나온다. 이 표만 있어도 카드가 나온다
- 아래는 번호 보기 설명 (location.map과 같은 구조, 기본 확대 17~18). kind는 `rent` 월세·임대 사례 · `jeonse` 전세 사례 · `sale` 매매·실거래 · `comp` 기타 비교 물건(카드 지도에서는 월세·임대 지도에 들어감). 핀은 번호로 표시되고 지도 아래 번호표(위치·내용·본건에서 거리)가 자동으로 붙는다. 같은 지번 · 같은 종류의 여러 매물은 핀 하나로 합치고 note에 "1층 3,000/220 · 2층 3,000/180"처럼 이어 쓴다. radius는 보통 생략

## calc — 수익률 계산
- `defaults{}` 모든 Case 공통 값. 생략 시 기본값:
  `ltv 0.8, rate 0.05, acqRate (주택 0.01 / 오피스텔·상가·근린주택 0.04), eduRatio 0.1, ruralRate 0.002, bond 1000000, legal 1000000, demolition 0, etcCost 0, deposit 0, rent 0, sale 0, taxRate 0.09`
- `cases[]` `{label, bid, ...defaults 중 바꿀 값}` — 비율은 소수(0.8 = 80%). `label`에 가정을 함께 적는다(예: `"3차 최저가 · 현 임차 유지"` — plan.md 5-0)
- `notes[]` 계산 가정 메모

계산식 (원본 스터디 엑셀과 동일):
대출 = 낙찰가×ltv · 투자금 = 낙찰가−대출 · 취득세 = 낙찰가×acqRate · 지방교육세 = 취득세×10% · 농특세 = 낙찰가×ruralRate · 취득비용 = 세금+채권+법무비 · 기타비용 = 철거+명도·기타 · 한달이자 = 대출×금리÷12 · 표면수익률 = 월세×12÷(낙찰가−보증금) · 실투자 대비 수익률 = (월세−이자)×12÷실투자금 · 잔금 = 투자금+취득+기타 · 총매입 = 낙찰가+취득+기타 · 실투자금 = 총매입−대출−보증금 · 세전 차익 = 매도가−총매입 · 세후 = 차익×(1−taxRate)

## conclusion — 물건 결론
`gap`(손품 vs 현장 — 달랐던 점, 임장보고서만), `pros[]`, `cons[]`, `risks[]`, `c1`(결론 I), `c2`(결론 II)

## 출처 구분 (보고서에 표시되는 방식)
| 표시 | 뜻 | HTML에서 |
|---|---|---|
| 옥션원 (보라) | 스터디원이 붙여넣은 옥션원 텍스트를 Claude가 옮긴 값 | 읽기 전용 — 틀리면 Claude에게 다시 요청 |
| 레벨업 MCP (청록) | 건축물대장·실거래·역·좌표 자동 조회 | 읽기 전용, "자동 불러옴" 표시 |
| 작성자 입력 (노랑) | 한 줄 설명, 입지 포인트, 호재, 지도 핀, 확인할 것, 수익률 가정, 결론 | 편집 모드에서 노란 칸 |
| 현장 조사 (주황) | 현장 사진·메모, 부동산 조사 | 편집 모드에서 업로드·입력 |
| 자동 계산 (회색) | 수익률 결과 | 입력값이 바뀌면 즉시 재계산 |
"입력 현황" 버튼은 노랑·주황 칸 중 비어 있는 것을 세어 보여준다.
