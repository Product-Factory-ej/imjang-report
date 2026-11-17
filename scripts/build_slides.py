#!/usr/bin/env python3
"""임장보고서 HTML → 스터디 발표 슬라이드(.pptx).

사용법:
  python3 build_slides.py 보고서.html 발표.pptx [--template slides_template.pptx] [--no-maps] [--comment ai_comment.json]

- 보고서 HTML 안의 데이터(사진 포함)로 만든다. 스터디원이 HTML에서 고치고 [저장]한 최신본을 넣으면 된다.
- 양식은 assets/slides_template.pptx (레벨업 스터디 발표 양식: 표지 · 목차 · 섹션 · 본문 · 결론).
  표는 파워포인트 표로 넣어서 발표 전에 바로 고칠 수 있다. 내용이 넘치면 다음 쪽으로 이어 붙인다.
- 지도(입지 · 월세 · 전세 · 매매 카드 지도)는 헤드리스 브라우저(playwright)로 보고서 화면을 캡처해 넣는다.
  인터넷이 안 되는 환경에서는 지도 배경 없이 핀 · 카드만 찍히니 --no-maps로 빼고, 보고서에서 캡처해 붙인다.
- 슬라이드 메모(발표자 노트)에 출처와 확인할 점을 적는다.

코드가 나뉜 곳:
  slide_content.py  장에 들어갈 내용(표의 줄 · 문장) — build_deck.py와 같이 쓴다
  pptx_sections.py  장 하나마다 함수 하나 + 순서(SECTIONS)
  pptx_draw.py      글 상자 · 표 · 그림 그리기 · 쪽 나누기
  이 파일           순서대로 부르기(build) · 명령줄(main)

필요: pip install python-pptx pillow playwright --break-system-packages && python3 -m playwright install chromium
"""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from pptx_draw import PptxDeck  # noqa: E402
from pptx_sections import SECTIONS, PptxContext  # noqa: E402
from slide_content import Report  # noqa: E402
from slide_data import capture_maps, load, load_comment  # noqa: E402

DEFAULT_TEMPLATE = os.path.join(HERE, '..', 'assets', 'slides_template.pptx')


def build(S, base_dir, html_path, out, template, with_maps=True, comment=None):
    """보고서 자료 → .pptx 파일. → (장 수, 캡처한 지도 종류)

    comment = load_comment()가 돌려준 AI 코멘트 — 있으면 맨 끝에 발표자용 검토 메모 장을 붙인다.
    """
    deck = PptxDeck(template)
    maps = capture_maps(html_path, base_dir) if (with_maps and html_path) else {}
    ctx = PptxContext(Report(S), base_dir, maps, deck, comment)
    for section in SECTIONS:
        section(ctx)
    deck.save(out)
    return len(deck), sorted(maps)


def option_value(args, name):
    """'--이름 값' 꼴 옵션의 값 (옵션이 없으면 None, 값이 빠졌으면 IndexError)"""
    return args[args.index(name) + 1] if name in args else None


def main():
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__)
        sys.exit(1)
    src, out = args[0], args[1]
    template = option_value(args, '--template') or DEFAULT_TEMPLATE
    if not os.path.exists(template):
        sys.exit(f'양식 파일이 없어요: {template}')
    comment = None
    if '--comment' in args:
        try:
            comment = load_comment(option_value(args, '--comment'))
        except IndexError:
            sys.exit('--comment 뒤에 코멘트 파일을 주세요')
        except ValueError as e:
            sys.exit(str(e))
    S, base, html = load(src)
    count, maps = build(S, base, html, out, template, with_maps='--no-maps' not in args, comment=comment)
    sys.stdout.reconfigure(encoding='utf-8')
    print('AI 코멘트: ' + (f'맨 끝 장 · 항목 {len(comment["rows"])}개 · 예상 질문 {len(comment["questions"])}개' if comment
                        else '없음 (--comment 파일을 주면 맨 끝에 발표자용 검토 메모 장이 붙어요)'))
    print(f'완료: {out} · 슬라이드 {count}장 · 지도 캡처 {", ".join(maps) if maps else "없음"}')


if __name__ == '__main__':
    main()
