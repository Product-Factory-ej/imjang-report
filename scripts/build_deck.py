#!/usr/bin/env python3
"""임장보고서 HTML → Claude 슬라이드 아티팩트 파일 (화면에서 바로 고칠 수 있는 발표 자료).

사용법:
  python3 build_deck.py 보고서.html --out <덱 폴더> [--work <작업 폴더>] [--no-maps]

- Claude의 슬라이드(Slides) 아티팩트가 읽는 파일을 만든다: <덱 폴더>/project/deck.json · deck.css · slides/<장 id>.html
  글 · 표가 그림이 아니라 글자라서 올린 뒤 화면에서 바로 고칠 수 있고, 거기서 .pptx · PDF로 내려받을 수도 있다.
- 그림(지도 캡처 · 사진)은 아티팩트에 따로 올린다. 올릴 그림은 <작업 폴더>/upload/ 에 생긴다(기본 작업 폴더: <덱 폴더>/_work).
  올리고 받은 주소를 <작업 폴더>/urls.json 에 {"파일이름": "/_blob/…"} 로 적고 **같은 명령을 한 번 더** 돌리면 장에 들어간다.
  주소가 없는 그림은 빈 그림 틀로 들어간다(화면에서 직접 넣을 수 있다).
- 내용 · 순서 · 숫자는 build_slides.py(.pptx)와 같다. 화면이 16:9이고 글자가 24px 이상이어야 해서 장 수는 더 많다.
- 슬라이드 아티팩트를 만들 수 없는 환경(Codex 등)에서는 build_slides.py로 .pptx를 만든다 (references/slides.md).

코드가 나뉜 곳:
  slide_content.py  장에 들어갈 내용(표의 줄 · 문장) — build_slides.py와 같이 쓴다
  deck_sections.py  장 하나마다 함수 하나 + 순서(SECTIONS)
  deck_layout.py    화면 치수 · 조각 · 쪽 나누기 · 장 모음(Deck)
  deck_assets.py    그림 파일 · 올린 주소
  이 파일           순서대로 부르기(build) · 파일로 쓰기(write) · 명령줄(main)

필요: pillow · 지도 캡처는 playwright (없으면 지도 자리에 사례 표)
"""
import argparse, datetime, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from deck_assets import Assets, DeckError  # noqa: E402
from deck_layout import DECK_CSS, FONT_HREF, Deck  # noqa: E402
from deck_sections import SECTIONS, DeckContext  # noqa: E402
from slide_content import Report  # noqa: E402
from slide_data import capture_maps, load, load_comment  # noqa: E402

FOOT = 'Copyrightⓒ {year}. (주)원인베스트 All rights reserved.'


def build(S, base_dir, html_path, work, with_maps=True, comment=None):
    """보고서 자료 → (덱, 그림 모음, deck.json의 sections, 덱 제목, 캡처한 지도 종류).

    comment = load_comment()가 돌려준 AI 코멘트 — 있으면 맨 끝에 발표자용 검토 메모 장을 붙인다.
    """
    assets = Assets(work)
    maps = capture_maps(html_path, base_dir) if (with_maps and html_path) else {}
    deck = Deck(FOOT.format(year=datetime.date.today().year))
    ctx = DeckContext(Report(S), base_dir, assets, maps, deck, comment)
    for section in SECTIONS:
        section(ctx)
    return deck, assets, ctx.sections, ctx.title, sorted(maps)


def put(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def read_index(path):
    """이미 있는 deck.json — 다시 만들 때 만든 시각 등 있던 값은 그대로 두려고 읽는다. 없거나 깨졌으면 빈 것"""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f)
    except ValueError:
        return {}
    return old if isinstance(old, dict) else {}


def write(deck, assets, sections, title, out_root, work):
    """덱을 파일로 쓴다 → (장 id 순서, 이번에 없어진 장 id, 아직 올리지 않은 그림 파일이름)"""
    project = os.path.join(out_root, 'project')
    slide_dir = os.path.join(project, 'slides')
    os.makedirs(slide_dir, exist_ok=True)
    order = [sid for sid, _ in deck.slides]
    removed = sorted(f[:-5] for f in os.listdir(slide_dir) if f.endswith('.html') and f[:-5] not in order)
    for sid in removed:
        os.remove(os.path.join(slide_dir, sid + '.html'))
    for sid, html in deck.slides:
        put(os.path.join(slide_dir, sid + '.html'), html)
    put(os.path.join(project, 'deck.css'), DECK_CSS)

    index_path = os.path.join(project, 'deck.json')
    index = read_index(index_path)
    index.setdefault('createdOnFiles', {'v': 1, 'at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    index.setdefault('designSystems', [])
    index.update({'v': 5, 'lists': 'css', 'format': {'v': 1, 'shared': ['project/deck.css']}, 'title': title, 'cover': 'cover', 'order': order,
                  'sections': sections, 'faces': {'noto-sans-kr': {'family': 'Noto Sans KR', 'href': FONT_HREF}}})
    put(index_path, json.dumps(index, ensure_ascii=False, indent=1) + '\n')

    assets.prune()
    manifest = {'title': title, 'slides': order, 'removed': removed, 'images': [{'file': n, 'url': assets.urls.get(n)} for n in sorted(assets.items)]}
    put(os.path.join(work, 'manifest.json'), json.dumps(manifest, ensure_ascii=False, indent=1) + '\n')
    return order, removed, assets.pending()


def report_result(out_root, order, removed, todo, assets, title, maps, comment):
    """끝난 뒤 알려 줄 것 — 장 수 · AI 코멘트 · 없어진 장 · 올릴 그림"""
    print(f'완료: {out_root} · 슬라이드 {len(order)}장 · 지도 캡처 {", ".join(maps) if maps else "없음"}')
    print(f'덱 제목: {title}')
    if comment:
        print(f'AI 코멘트: 맨 끝 {sum(1 for s in order if s.startswith("ai-comment"))}장 · 항목 {len(comment["rows"])}개 · 예상 질문 {len(comment["questions"])}개')
    else:
        print('AI 코멘트: 없음 (--comment 파일을 주면 맨 끝에 발표자용 검토 메모 장이 붙어요)')
    if removed:
        print(f'없어진 장 {len(removed)}개 (덱에서도 지워야 해요): ' + ', '.join(removed))
    if assets.bad:
        print(f'[경고] urls.json의 주소 {len(assets.bad)}개는 /_blob/… 꼴이 아니라 쓰지 않았어요: ' + ', '.join(assets.bad[:5]), file=sys.stderr)
    count = len(assets.items)
    if not count:
        print('그림: 없음')
    elif todo:
        print(f'그림 {count}장: 주소 있음 {count - len(todo)}장 · 올릴 것 {len(todo)}장 — 아래 파일을 덱에 올리고, 받은 주소를 {assets.urls_path} 에 '
              '{"파일이름": "/_blob/…"} 로 적은 뒤 같은 명령을 다시 실행')
        for name in todo:
            print('  ' + os.path.join(assets.dir, name))
    else:
        print(f'그림 {count}장: 모두 주소가 들어갔어요')


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='임장보고서 HTML → Claude 슬라이드 아티팩트 파일')
    ap.add_argument('src', help='보고서 .html (또는 data.json — 지도 캡처 없음)')
    ap.add_argument('--out', required=True, help='덱 폴더 — 이 안에 project/deck.json · deck.css · slides/ 가 생긴다')
    ap.add_argument('--work', help='올릴 그림(upload/) · 주소(urls.json)를 두는 작업 폴더 (기본: <덱 폴더>/_work)')
    ap.add_argument('--no-maps', action='store_true', help='지도 캡처를 빼고 지도 자리에 사례 표')
    ap.add_argument('--comment', help='AI 코멘트 파일(ai_comment.json) — 맨 끝에 발표자용 검토 메모 장을 붙인다')
    a = ap.parse_args()
    if not os.path.exists(a.src):
        sys.exit(f'입력 파일이 없어요: {a.src}')
    comment = None
    if a.comment:
        try:
            comment = load_comment(a.comment)
        except ValueError as e:
            sys.exit(str(e))
    out_root = os.path.abspath(a.out)
    work = os.path.abspath(a.work) if a.work else os.path.join(out_root, '_work')
    os.makedirs(work, exist_ok=True)
    S, base, html = load(a.src)
    try:
        deck, assets, sections, title, maps = build(S, base, html, work, with_maps=not a.no_maps, comment=comment)
    except DeckError as e:
        sys.exit(str(e))
    order, removed, todo = write(deck, assets, sections, title, out_root, work)
    report_result(out_root, order, removed, todo, assets, title, maps, comment)


if __name__ == '__main__':
    main()
