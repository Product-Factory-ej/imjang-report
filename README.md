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
5. 임장 후에는 HTML을 Claude에게 다시 올리고 "임장 내용 추가해줘"라고 하면 이어서 작업합니다. 클로바노트 녹취 텍스트(부동산별 노트를 이어 붙인 것)를 함께 주면 부동산 조사 표에 답변을 녹취 시각과 함께 채웁니다.
6. 발표 전에는 최신 HTML을 올리고 "슬라이드로 만들어줘"라고 하면 스터디 발표 양식의 파워포인트(.pptx)로 바꿔 줍니다. 인근 낙찰사례 자료도 함께 주면 들어갑니다.

휴대폰의 파일 앱·메신저 미리보기에서는 읽기 전용 화면으로 보이고, 지도·편집·수익률 계산은 브라우저에서 동작합니다.

## 구성

| 경로 | 내용 |
|---|---|
| `SKILL.md` | Claude가 따르는 작업 순서 (입력 → 옥션원 파싱 → MCP 조회 → 지도·좌표 → 수익률 → 빌드) |
| `references/schema.md` | 보고서 데이터(data.json) 규격 |
| `assets/template.html` | 보고서 화면 — 렌더링, 편집·저장, 지도, 수익률 계산기 |
| `assets/leaflet.*` | 지도 라이브러리 (BSD-2) |
| `assets/theme-toss.css` | 토스 스타일 · 파랑 디자인 (시험 중, `--theme toss`로 덧입힘) |
| `scripts/build_report.py` | `data.json` → HTML (이미지 내장, 휴대폰용 정적 미리보기 생성) |
| `scripts/extract_data.py` | 기존 보고서 HTML → `data.json` |
| `scripts/extract_appraisal.py` | 감정평가서 PDF → 사진 · 위치도 · 내부구조도 · 요항표 (PyMuPDF · numpy 필요). 글자 없는 스캔본은 쪽 그림에서 사진 칸을 잘라 냄 |
| `scripts/split_transcript.py` | 클로바노트 녹취 텍스트 → 부동산별 발언(시각) · 금액 언급 정리, 중복 노트 표시 |
| `scripts/build_slides.py` | 보고서 HTML → 스터디 발표 슬라이드(.pptx) — 지도 캡처, 편집 가능한 표 (python-pptx · playwright 필요) |
| `assets/slides_template.pptx` | 레벨업 스터디 발표 양식 (표지 · 목차 · 섹션 · 본문 · 결론 레이아웃) |
| `examples/` | 유형별 예시 data.json |

## 직접 빌드할 때

```bash
pip install pillow pillow-heif pymupdf numpy python-pptx playwright --break-system-packages
python3 -m playwright install chromium
python3 scripts/build_report.py data.json 임장보고서.html
python3 scripts/build_report.py data.json 임장보고서_토스스타일.html --theme toss   # 토스 스타일 · 파랑 (시험 중)
python3 scripts/extract_appraisal.py 감정평가서.pdf img/appraisal --json appraisal.json   # 감정평가서 사진 · 요항표 꺼내기
python3 scripts/extract_appraisal.py 감정평가서.pdf img/appraisal --json appraisal.json --photo 18-21 --doc 15-17   # 스캔본: 쪽 번호 직접 지정
python3 scripts/split_transcript.py 녹취.txt --json transcript.json --md transcript.md   # 클로바노트 녹취를 부동산별로 정리
python3 scripts/build_slides.py 임장보고서.html 발표.pptx            # 발표 슬라이드 (지도 캡처는 인터넷 필요, 없으면 --no-maps)
```

## 알아둘 점

- 본건 좌표 자동 조회는 레벨업 MCP 데이터가 있는 수도권(서울·인천·경기)만 됩니다. 그 밖의 지역은 HTML 편집 모드의 [본건 위치] 칸에 구글 지도 좌표를 붙여넣습니다.
- 지식산업센터 호실 실거래는 지역마다 들어 있는 기간이 다릅니다 (예: 김포 지산은 2023년까지). 보고서 표에 마지막 거래월이 표시됩니다.
- 예시 파일에는 실제 경매 사건 정보가 들어 있으니 저장소는 비공개로 유지하세요.
