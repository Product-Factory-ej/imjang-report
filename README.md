# imjang-report — 레벨업 경매 스터디 임장보고서 스킬

옥션원 정보를 붙여넣으면 Claude가 레벨업 MCP로 건축물대장·실거래·매물·역 거리·좌표를 조회해 **물건추천 / 임장보고서를 스크롤형 HTML 한 파일**로 만들어 주는 Claude 스킬입니다. PPT 수작업을 대체합니다.

지원 유형: 아파트 · 빌라(연립 · 다세대) · 오피스텔 · 근린주택 · 근린상가 · 지식산업센터 (여러 호실 묶음 보고서 가능)

## 설치

1. 이 저장소를 zip으로 내려받습니다 (Code → Download ZIP).
2. 압축을 풀고, **이 폴더 안의 파일들**(SKILL.md가 맨 위에 오도록)을 다시 zip으로 묶습니다.
   - 맥에서 다시 묶으면 한글 파일 이름이 깨질 수 있어 저장소 안 파일 이름은 모두 영어입니다.
3. claude.ai → 설정 → Skills(내 Skills) → Skill 업로드에서 zip을 올립니다.
4. 레벨업 MCP 커넥터가 연결돼 있어야 자동 조회가 됩니다.

## 사용법

1. Claude에게 옥션원 화면 텍스트를 붙여넣고 "임장보고서 만들어줘" 또는 "물건추천 보고서 만들어줘"라고 말합니다.
2. 받은 HTML을 크롬·엣지·사파리로 엽니다.
3. 오른쪽 위 **[편집 모드]**에서 노란 칸(작성자 입력)을 채우고, 현장 사진을 올리고, 부동산을 열로 추가합니다.
4. **[저장]**으로 최신본 HTML을 내려받습니다. **[입력 현황]**에서 빈 칸을 확인할 수 있습니다.
5. 임장 후에는 HTML을 Claude에게 다시 올리고 "임장 내용 추가해줘"라고 하면 이어서 작업합니다. 클로바노트 녹취 텍스트(부동산별 노트를 이어 붙인 것)를 함께 주면 부동산 조사 표에 답변을 녹취 시각과 함께 채웁니다. Claude는 바뀐 항목만 patch로 적어 보고서와 (원하면) 발표 슬라이드를 한 번에 다시 만듭니다.
6. 발표 전에는 최신 HTML을 올리고 "슬라이드로 만들어줘"라고 하면 스터디 발표 양식의 파워포인트(.pptx)로 바꿔 줍니다. 인근 낙찰사례 자료도 함께 주면 들어갑니다. 회의 뒤 편집 모드에서 고쳐 저장한 HTML을 올리면 슬라이드만 다시 만듭니다.

### 토큰 아끼는 사용법

- 단계마다 **새 대화**를 엽니다(물건추천 → 임장 후 → 슬라이드). 긴 대화는 매번 앞 내용을 다시 읽어 사용량이 늡니다. 새 대화에는 최신 HTML만 올리면 됩니다.
- 임장 후에는 녹취 · 사진 · 메모 · 낙찰사례를 **한 번에** 넘기고 슬라이드도 같이 달라고 하면 보고서와 슬라이드가 한 번에 나옵니다.
- 화면 캡처로 확인하는 일은 따로 부탁할 때만 합니다(기본은 스크립트 출력으로 확인).

휴대폰의 파일 앱·메신저 미리보기에서는 읽기 전용 화면으로 보이고, 지도·편집·수익률 계산은 브라우저에서 동작합니다.

## 구성

| 경로 | 내용 |
|---|---|
| `SKILL.md` | Claude가 먼저 읽는 공통 규칙 — 원칙, 단계별로 읽을 파일 표, 토큰 아끼는 순서, 빌드와 전달 |
| `references/plan.md` | 임장 전 · 물건추천: 입력 → 옥션원 파싱 → 감정평가서 → MCP 조회 → 유형별 → 수익률 → 지도·좌표 |
| `references/field.md` | 임장 후 · 임장보고서: 녹취 · 단톡방 사진 · 발표 자료, 인근 낙찰사례, patch로 고치고 한 번에 빌드 |
| `references/slides.md` | 발표 슬라이드 만들기 · 회의 뒤 다시 만들기 |
| `references/schema.md` | 보고서 데이터(data.json) 규격 — 공통 · 임장 전 항목 |
| `references/schema-field.md` | data.json 규격 — 임장보고서 전용 항목(현장 사진 · 부동산 조사 · 관리실 조사 · 현장 사례 · 인근 낙찰사례) |
| `assets/template.html` | 보고서 화면 — 토스 스타일 · 파랑 디자인(기본), 렌더링, 편집·저장, 지도, 수익률 계산기 |
| `assets/leaflet.*` | 지도 라이브러리 (BSD-2) |
| `scripts/build_all.py` | 자료(data.json 또는 이전 보고서 HTML) [+ patch] → 보고서 HTML [+ 발표 슬라이드]를 명령 하나로 (build_report · build_slides · build_deck을 부름) |
| `scripts/merge_data.py` | data.json에 바뀐 항목만 적은 patch 합치기 (`--diff`로 두 자료의 차이를 patch로) |
| `scripts/build_report.py` | `data.json` → HTML (이미지 내장, 휴대폰용 정적 미리보기 생성) |
| `scripts/extract_data.py` | 기존 보고서 HTML → `data.json` |
| `scripts/extract_appraisal.py` | 감정평가서 PDF → 사진 · 위치도 · 내부구조도 · 요항표 (PyMuPDF · numpy 필요). 글자 없는 스캔본은 쪽 그림에서 사진 칸을 잘라 냄 |
| `scripts/split_transcript.py` | 클로바노트 녹취 텍스트 → 부동산별 발언(시각) · 금액 언급 정리, 중복 노트 표시 (화면엔 요약, 전문은 `--md` 정리본) |
| `scripts/build_slides.py` | 보고서 HTML → 스터디 발표 슬라이드(.pptx) — 지도 캡처, 편집 가능한 표 (python-pptx · playwright 필요) |
| `scripts/build_deck.py` | 보고서 HTML → Claude 슬라이드 아티팩트 파일(deck.json · deck.css · 장 HTML) — 화면에서 바로 고치는 발표 자료. 글 · 표는 글자, 지도 · 사진은 올릴 그림 (pillow · playwright 필요) |
| `scripts/slide_data.py` | 슬라이드 스크립트들이 같이 쓰는 자료 읽기 · 수익률 계산 · 지도 캡처 · AI 코멘트 파일 읽기 |
| `scripts/slide_content.py` | 장에 들어갈 내용(표의 줄 · 문장 · 발표자 노트) — .pptx와 슬라이드 아티팩트가 같이 쓴다. 장의 내용을 바꿀 때는 여기 한 곳만 고친다 |
| `scripts/deck_sections.py` · `deck_layout.py` · `deck_assets.py` | build_deck의 부품 — 장마다 함수 하나(순서는 `SECTIONS`) · 화면 배치와 쪽 나누기 · 그림 파일과 올린 주소 |
| `scripts/pptx_sections.py` · `pptx_draw.py` | build_slides의 부품 — 장마다 함수 하나(순서는 `SECTIONS`) · 글 상자 · 표 · 그림 그리기와 쪽 나누기 |
| `scripts/comment_facts.py` | AI 코멘트 근거 자료 — 발표자의 가정(수익률 표)과 보고서의 조사 값(사례 · 낙찰 · 중개사 · 임차 조건)을 나란히 글자로 뽑는다 |
| `assets/slides_template.pptx` | 레벨업 스터디 발표 양식 (표지 · 목차 · 섹션 · 본문 · 결론 레이아웃) |
| `examples/` | 유형별 예시 data.json |
| `tests/` | 스크립트 테스트 (`python3 -m unittest discover -s tests`) |

## 직접 빌드할 때

```bash
pip install pillow pillow-heif pymupdf numpy python-pptx playwright --break-system-packages
python3 -m playwright install chromium
python3 scripts/build_all.py data.json --out 물건추천.html                      # 보고서 (build_report.py data.json 물건추천.html 과 같음)
python3 scripts/build_all.py 물건추천.html --patch patch.json --out 임장보고서.html --slides 발표.pptx   # 임장 후: 바뀐 것만 patch로 → 보고서 + 슬라이드
python3 scripts/build_all.py 임장보고서.html --slides 발표.pptx                # 편집 모드 저장본 → 슬라이드만
python3 scripts/merge_data.py data.json patch.json -o merged.json        # patch 합치기만 (-o 없으면 바뀐 곳만 보여 줌)
python3 scripts/extract_data.py 임장보고서.html data.json --img-dir img     # 보고서 HTML → data.json
python3 scripts/extract_appraisal.py 감정평가서.pdf img/appraisal --json appraisal.json   # 감정평가서 사진 · 요항표 꺼내기
python3 scripts/extract_appraisal.py 감정평가서.pdf img/appraisal --json appraisal.json --photo 18-21 --doc 15-17   # 스캔본: 쪽 번호 직접 지정
python3 scripts/split_transcript.py 녹취.txt --json transcript.json --md transcript.md   # 클로바노트 녹취를 부동산별로 정리 (화면엔 요약, 전문은 transcript.md)
python3 scripts/build_slides.py 임장보고서.html 발표.pptx            # 발표 슬라이드만 따로 (지도 캡처는 인터넷 필요, 없으면 --no-maps)
python3 scripts/build_deck.py 임장보고서.html --out deck/            # Claude 슬라이드 아티팩트 파일 (올리는 순서는 references/slides.md)
python3 scripts/build_all.py 임장보고서.html --slides 발표.pptx --comment ai_comment.json   # 맨 끝에 AI 코멘트 장 (발표자용 검토 메모 — references/slides.md)
python3 scripts/check_map_key.py                                       # 지도 키 점검 (브이월드 타일 1장 · 네이버 그림 2장)
python3 -m unittest discover -s tests                                  # 테스트
```

## 알아둘 점

- 본건 좌표 자동 조회는 레벨업 MCP 데이터가 있는 수도권(서울·인천·경기)만 됩니다. 그 밖의 지역은 HTML 편집 모드의 [본건 위치] 칸에 구글 지도 좌표를 붙여넣습니다.
- 지식산업센터 호실 실거래는 지역마다 들어 있는 기간이 다릅니다 (예: 김포 지산은 2023년까지). 보고서 표에 마지막 거래월이 표시됩니다.
- 예시 파일에는 실제 경매 사건 정보가 들어 있으니 저장소는 비공개로 유지하세요.
- 지도 배경은 빌드할 때 받은 브이월드 지도 그림이 기본이고, 받지 못하면 구글 지도로 만들어집니다. 키를 바꾸거나 자기 키(브이월드 · 네이버)를 쓰려면 [docs/map-key.md](docs/map-key.md).
