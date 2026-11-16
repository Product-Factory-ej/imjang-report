# data.json 규격 — 임장보고서 전용 항목

임장 후 patch(field.md 4)에 쓰는 항목. 그 밖의 항목(meta · auction · location · building · market.map · calc 등)은 schema.md.

금액 숫자 필드(`appraisal`, `minPrice`, `price`, `amount`, calc의 모든 금액)는 **원 단위 정수**. 나머지 표시용 필드는 문자열 그대로 보여준다(예: `"5,000 / 110"`, `"2.95억"`).

이미지 필드(`src`, `card`)에는 작업 폴더 기준 상대경로(`img/photo1.jpg`)를 넣는다. 빌드 스크립트가 data URI로 바꿔 HTML 한 파일에 넣는다.

## meta (임장보고서로 바꿀 때)
`kind` `"임장보고서"` · `fieldDate` 임장일 — 녹취에 날짜가 없으면 사용자에게 묻는다(field.md 2-8).

## photos / photoNotes — 현장 사진 (임장보고서만)
`photos[] {src, caption, memo}`, `photoNotes[]`(현장 전체 메모). 사용자가 HTML 편집 모드에서 직접 올리고 메모할 수 있다.

## market — 현장 사례 · 인근 낙찰사례
- `market.map` markers[]의 `src: "field"` — 스터디원이 편집 모드에서 지도를 클릭해 추가한 현장 사례. 카드와 번호 표에 주황 "현장" 표시가 붙는다. 편집 모드에서는 클릭한 지도의 종류(월세·임대 / 전세 / 매매)로 들어간다
- `auctions` **인근 낙찰사례** (보고서 "물건 비교 · 시세 분석"의 카드, 슬라이드 3쪽) — 경매 사이트 · 스터디원 조사 자료
  `{title, src("user"), source(출처 문장 — 슬라이드 노트), lead(검색 조건), summary{cols, rows}(유형별 요약), bullets[](해석),
  cases{title, cols, rows, grayKey("HUG" — 이 글자가 든 행을 회색), selfKey(본건 건물명 — 노란 행), note},
  basis[{title, lead(표 위 한 줄 — 조회 범위 등), cols, rows, bullets[], slide(슬라이드 제목 — 같은 제목끼리 한 쪽에 모은다. 없으면 "낙찰 기준점 · 본건 적용")}](유형별 해석 · 기준점 · 본건 적용 · 낙찰 물건 실거래 표 — 표마다 해석)}`
- `field[]` **현장 조사 사례 표** (출처: 현장 조사) — 임장 · 중개사에게 들은 시세를 스터디원이 편집 모드 [+ 사례 추가]로 적는다. 지도 위치를 몰라도 된다.
  `{type("월세"|"전세"|"매매", 상업용은 "임대"|"매매"), place, spec(면적·업종), price, source(부동산 이름·현장), date, memo}`. 사용자가 임장 내용을 말로 주면 Claude도 여기에 넣는다

## brokers[] — 부동산 조사 (임장보고서만)
부동산 1곳 = 비교표의 한 열. HTML 편집 모드에서 "+ 부동산 추가"로 열을 늘릴 수 있다.
`{name, phone, addr, attitude, field, note, card(명함 이미지), targetText(조사 대상: 번지·층·면적·업종, 여러 줄), recosText(추천 물건, 한 줄에 하나), brief{sale, rent, comment}, answers{}}`
- `brief` 한 줄 요약(예상 매매가 · 예상 전세 · 월세 · 핵심 코멘트) — 부동산 조사 맨 위 "방문 부동산 의견 종합" 표와 슬라이드 의견 종합 쪽. 비어 있으면 슬라이드는 answers 첫 문장을 쓴다
- 최상위 `brokerNotes[]` — 의견 종합 표 아래 종합 의견(작성자 판단 · 실거래 확인)
(예전 형식 `target[[k,v]]`, `recos[{...}]`도 읽을 때 자동으로 텍스트로 바뀐다)

answers 키 — **주거용** (아파트·오피스텔·근린주택):
`expectSale` 예상 매매가 · `expectRent` 예상 전세·월세 · `investorYield` 투자자 수익률 · `ownerFloor` 실거주자 매매가 마지노선 · `investorFloor` 투자자 기준 마지노선 · `pros` · `cons` · `bestLine` 가장 좋은 라인 · `rank` 비교 단지 대비 선호도 · `rankWhy` · `buyerDemand` 매수 수요 · `tenantDemand` 임차 수요 · `rentTrend` 임대료 추세 · `opinion` 투자 의견 · `etc`

answers 키 — **상업용** (근린상가·지산):
`expectDeposit` 예상 보증금 · `expectRent` 예상 임대료 · `expectSale` 예상 매매가 · `mgmtFee` 평당 관리비 · `tradeYield` 거래 수익률 · `pros` · `cons` · `floorBiz` 층별 입주 업종(지산만) · `bestLine` · `rank` 선호도 순위 · `rankWhy` · `opinion` · `priceBasis` 부동산이 생각하는 가격과 근거 · `etc`

중개사가 답하지 않은 질문은 키를 빼면 "답변 없음"으로 표시된다.

녹취(클로바노트)로 채우는 규칙(근거 시각 · 받아쓰기 숫자)은 field.md 2. 녹취 길이 · 녹취 상태(통화 섞임, 중복 노트)는 `note`에.

## mgmt — 임대차 · 관리실 조사 (임장보고서만, 모든 유형)
`answers{unpaid 미납 관리비, fee 관리비 수준, occupy 점유·임대차 현황, vacancy 공실률·임대 분위기, parking 주차, rules 관리 규약·공사 제한, etc 기타}`, `notes[]`. 빈 키는 "조사 안 함"으로 보인다.

## conclusion — 물건 결론
`gap`(손품 vs 현장 — 달랐던 점, 임장보고서만), `pros[]`, `cons[]`, `risks[]`, `c1`(결론 I), `c2`(결론 II)
