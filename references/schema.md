# data.json 규격

보고서는 이 JSON 하나로 그려진다. **값이 없는 키는 빼거나 비워 두면 해당 칸·섹션이 자동으로 숨는다.** 없는 값을 지어내 채우지 않는다.

금액 숫자 필드(`appraisal`, `minPrice`, `price`, `amount`, calc의 모든 금액)는 **원 단위 정수**. 나머지 표시용 필드는 문자열 그대로 보여준다(예: `"5,000 / 110"`, `"2.95억"`).

이미지 필드(`src`, `card`)에는 작업 폴더 기준 상대경로(`img/photo1.jpg`)를 넣는다. 빌드 스크립트가 data URI로 바꿔 HTML 한 파일에 넣는다.

## meta
| 키 | 설명 |
|---|---|
| kind | `"물건추천"` 또는 `"임장보고서"`. 물건추천이면 현장 사진·부동산 조사 섹션이 숨는다 |
| type | `"아파트"` `"오피스텔"` `"근린주택"` `"근린상가"` `"지식산업센터"` (지산은 상업용 중개사 양식 + 층별 입주 업종) |
| title | 보고서 제목 (예: "강서구 방화동 라센트로 602호 (투룸 오피스텔)") |
| date / fieldDate / author | 작성일, 임장일, 작성자(닉네임, 여러 명이면 쉼표) |
| areaText | 히어로 카드에 보일 면적 요약 (예: "전용 13.47평 · 6층") |
| pinLabel | 지도 본건 핀 이름 (예: "라센트로 602호") |
| fetchedAt | 레벨업 MCP 조회일 (예: "2026-11-08") — MCP 출처 표시에 함께 보인다 |
| savedAt | HTML의 저장 버튼이 자동으로 기록. Claude가 쓰지 않는다 |

## auction — 옥션원 복붙 내용 (출처 태그: 옥션원)
`lat, lng`(본건 좌표 — 3-1 좌표 찾기 참고. 비어 있으면 지도에 핀이 안 올라가고, 사용자가 HTML 편집 모드의 [본건 위치] 칸에 구글 지도 좌표·링크를 붙여넣어 채울 수 있다), `caseNo, itemNo, court, saleDate, category, address, roadAddress, appraisal, minPrice, bidDeposit, landArea, buildingArea, saleItems, startDate, caseName, owner, debtor, creditor, claimAmount, summary(한 줄 물건설명), photos[{src,caption}]`
- `rounds[]`: `{round, date, price, result}` — 진행 중인 회차의 result에 "진행"을 넣으면 강조된다
- `extra[]`: `[["라벨","값"], ...]` 위 키에 없는 정보지 항목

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
- `images[]` 지도 캡처 등 보조 이미지 (선택)
카카오맵·네이버지도 링크는 주소로 자동 생성된다.

## region — 해당지역 조사
`reason`(투자 선정 이유 한 줄), `issues[] {title, desc}`(호재·이슈), `notes[]`, `images[]`, `map`(location.map과 같은 구조 — 호재 위치는 kind `issue`, 기본 radius 1000)

## building — 건축물대장·토지이용 (출처: 레벨업 MCP)
`name, mainUse, etcUse, zoning, landArea, totalArea, bcRat, vlRat, floorsText, structure, useAprDay, units, parking, elevator, violation(true/false/생략), violationNote, images[]`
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

## photos / photoNotes — 현장 사진 (임장보고서만)
`photos[] {src, caption, memo}`, `photoNotes[]`(현장 전체 메모). 사용자가 HTML 편집 모드에서 직접 올리고 메모할 수 있다.

## extraSections[] — 유형별 추가 분석
`{title, src("field"|"mcp"|"input"|"auction"), lead, text, kv[[k,v]], table{cols, rows, num[]}, bullets[], images[]}`
images는 편집 모드에서 [+ 이미지 추가]로 더할 수 있다(층 도면·배치도). 섹션 제목은 유형에 따라 자동: 아파트 "단지 · 동별 선호도", 근린상가 "상권 분석", 지식산업센터 "단지 · 입주 업종", 근린주택 "건물 · 주변 분석", 오피스텔 "단지 · 수요 분석".

## market — 물건 비교·시세 분석
- `stats[] {label, value}` 맨 위 요약 숫자 4개 내외
- `summary` 한 줄 결론
- `comps[]` 비교 물건 카드: `{group, src, self(본건이면 true), tag, name, addr, specs, 매매, 전세, 월세, 평당, 전용평당, 공급평당, 전용률, 수익률, 기타, note}` — 지산은 전용평당·공급평당·전용률을 함께 — group 값으로 카드 묶음이 나뉜다 (예: "본건 매물 (온라인)", "주변 매물 (온라인)", "오프라인 매물 (중개사)")
- `tables[]` 실거래 표: `{title, src, note, cols[], rows[][], num[](오른쪽 정렬 열 index), selfKey(이 문자열이 든 행 강조)}`
- `images[]` 참고 화면 캡처
- `map` 비교 물건 지도 (location.map과 같은 구조, 기본 확대 17~18). kind는 `rent` 임대 사례 · `sale` 매매·실거래 · `comp` 기타 비교 물건. 핀은 번호로 표시되고 지도 아래 번호표(위치·내용·본건에서 거리)가 자동으로 붙는다. 같은 지번의 여러 매물은 핀 하나로 합치고 note에 "1층 3,000/220 · 2층 매매 6.5억"처럼 이어 쓴다. radius는 보통 생략

## brokers[] — 부동산 조사 (임장보고서만)
부동산 1곳 = 비교표의 한 열. HTML 편집 모드에서 "+ 부동산 추가"로 열을 늘릴 수 있다.
`{name, phone, addr, attitude, field, note, card(명함 이미지), targetText(조사 대상: 번지·층·면적·업종, 여러 줄), recosText(추천 물건, 한 줄에 하나), answers{}}`
(예전 형식 `target[[k,v]]`, `recos[{...}]`도 읽을 때 자동으로 텍스트로 바뀐다)

answers 키 — **주거용** (아파트·오피스텔·근린주택):
`expectSale` 예상 매매가 · `expectRent` 예상 전세·월세 · `investorYield` 투자자 수익률 · `ownerFloor` 실거주자 매매가 마지노선 · `investorFloor` 투자자 기준 마지노선 · `pros` · `cons` · `bestLine` 가장 좋은 라인 · `rank` 비교 단지 대비 선호도 · `rankWhy` · `buyerDemand` 매수 수요 · `tenantDemand` 임차 수요 · `rentTrend` 임대료 추세 · `opinion` 투자 의견 · `etc`

answers 키 — **상업용** (근린상가·지산):
`expectDeposit` 예상 보증금 · `expectRent` 예상 임대료 · `expectSale` 예상 매매가 · `mgmtFee` 평당 관리비 · `tradeYield` 거래 수익률 · `pros` · `cons` · `floorBiz` 층별 입주 업종(지산만) · `bestLine` · `rank` 선호도 순위 · `rankWhy` · `opinion` · `priceBasis` 부동산이 생각하는 가격과 근거 · `etc`

중개사가 답하지 않은 질문은 키를 빼면 "답변 없음"으로 표시된다.

## mgmt — 임대차 · 관리실 조사 (임장보고서만, 모든 유형)
`answers{unpaid 미납 관리비, fee 관리비 수준, occupy 점유·임대차 현황, vacancy 공실률·임대 분위기, parking 주차, rules 관리 규약·공사 제한, etc 기타}`, `notes[]`. 빈 키는 "조사 안 함"으로 보인다.

## calc — 수익률 계산
- `defaults{}` 모든 Case 공통 값. 생략 시 기본값:
  `ltv 0.8, rate 0.05, acqRate (주택 0.01 / 오피스텔·상가·근린주택 0.04), eduRatio 0.1, ruralRate 0.002, bond 1000000, legal 1000000, demolition 0, etcCost 0, deposit 0, rent 0, sale 0, taxRate 0.09`
- `cases[]` `{label, bid, ...defaults 중 바꿀 값}` — 비율은 소수(0.8 = 80%)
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
