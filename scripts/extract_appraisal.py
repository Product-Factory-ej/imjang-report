#!/usr/bin/env python3
"""법원 감정평가서 PDF에서 사진 · 위치도 · 내부구조도와 요항표 내용을 꺼낸다.

사용법:
  python3 extract_appraisal.py appraisal.pdf img/appraisal [--json appraisal.json]

- 이미지는 img 폴더에 파일로 저장하고, data.json의 `appraisal`에 넣을 JSON을 출력한다
  (--json을 주면 파일로도 저장). 경로는 --json 파일 기준 상대경로, 없으면 현재 폴더 기준.
- 사진 설명(caption)은 '사진용지' 페이지의 글자를 사진 순서대로 짝지은 것이라 틀릴 수 있다.
  Claude가 결과를 한 번 훑어보고 고친다.
- 감정평가법인 로고 · 나침반 같은 작은 그림(가로나 세로 500px 미만)은 뺀다.
- 사진이 한 장씩 들어 있지 않은 스캔본 PDF는 사진 페이지를 통째로 이미지로 저장한다.

필요: pip install pymupdf --break-system-packages
"""
import json, os, re, sys

MIN_SIDE = 500
DOC_TITLES = ('광역위치도', '위치도', '지적도', '내부구조도', '건물배치도', '배치도', '평면도', '토지이용계획', '지번약도')
PHOTO_TITLES = ('사진용지', '사진', '현황사진')
NOTE_KEYS = ['위치 및 주위환경', '교통상황', '건물의 구조', '이용상태', '설비내역', '토지의 형상 및 이용상태',
             '인접 도로상태', '토지이용계획 및 제한상태', '공부와의 차이', '기타참고사항']
SKIP_LINE = re.compile(r'^(A\d{4}-|Page\s*:|소\s*재\s*지|\d+$)|감정평가사|프로퍼티|법인|합동사무소')


def norm(s):
    return re.sub(r'\s+', '', s or '')


def page_title(lines):
    for l in lines[:12]:
        n = norm(l)
        if n in DOC_TITLES or n in PHOTO_TITLES:
            return n
    return ''


def parse_notes(text):
    """요항표: '(1) 위치 및 주위환경' 같은 소제목 아래 문장을 모은다."""
    out, flat = [], re.sub(r'[ \t]+', ' ', text)
    heads = [(m.start(), m.end(), m.group(1).strip()) for m in re.finditer(r'\(\s*\d{1,2}\s*\)\s*([^\n]{2,30})\n', flat)]
    for i, (s, e, h) in enumerate(heads):
        key = next((k for k in NOTE_KEYS if norm(k) in norm(h)), None)
        if not key:
            continue
        body = flat[e:heads[i + 1][0] if i + 1 < len(heads) else len(flat)]
        body = ' '.join(l.strip() for l in body.split('\n') if l.strip() and not SKIP_LINE.search(l.strip()))
        if body and key not in [k for k, _ in out]:
            out.append([key, body.strip()])
    return out


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    pdf, img_dir = a[0], a[1]
    out_json = a[a.index('--json') + 1] if '--json' in a else None
    try:
        import fitz
    except ImportError:
        print('PyMuPDF가 없어요: pip install pymupdf --break-system-packages', file=sys.stderr); sys.exit(2)
    os.makedirs(img_dir, exist_ok=True)
    base = os.path.dirname(os.path.abspath(out_json)) if out_json else os.getcwd()
    d = fitz.open(pdf)
    images, notes, seen, n = [], [], set(), 0
    for pi, page in enumerate(d):
        text = page.get_text()
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if '요항표' in text:  # 페이지 위쪽 목차 줄을 건너뛰고 '요항표' 제목 뒤부터 읽는다 (여러 쪽이면 이어 붙임)
            for k, v in parse_notes(text[text.rindex('요항표') + 3:]):
                if k not in [x for x, _ in notes]:
                    notes.append([k, v])
        title = page_title(lines)
        if not title:
            continue
        big = [x for x in page.get_images(full=True) if x[2] >= MIN_SIDE and x[3] >= MIN_SIDE and x[0] not in seen]
        is_doc = title in DOC_TITLES
        caps = [title] if is_doc else [l for l in lines if norm(l) != title and not SKIP_LINE.search(l)]
        if not big:  # 스캔본: 페이지 통째로
            n += 1
            fn = os.path.join(img_dir, f'appraisal_{n:02d}.jpg')
            page.get_pixmap(dpi=110).save(fn)
            images.append({'src': os.path.relpath(fn, base).replace('\\', '/'), 'caption': title if is_doc else '감정평가서 사진 (p.%d)' % (pi + 1), 'group': 'doc' if is_doc else 'photo', 'page': pi + 1})
            continue
        # 이미지 데이터 순서와 화면 배치 순서가 다를 수 있어서, 페이지 위치(위→아래, 왼→오른)로 정렬하고
        # 설명은 사진 바로 아래에 있는 글자 줄로 짝짓는다
        def rect(x):
            r = page.get_image_rects(x[0])
            return r[0] if r else None
        big = sorted(big, key=lambda x: (round(rect(x).y0) if rect(x) else 0, rect(x).x0 if rect(x) else 0))
        spans = [(b[0], b[1], b[2], b[3], b[4].strip()) for b in page.get_text('blocks') if b[4].strip()]
        for k, x in enumerate(big):
            seen.add(x[0])
            info = d.extract_image(x[0])
            n += 1
            ext = 'jpg' if info['ext'] in ('jpeg', 'jpg') else info['ext']
            fn = os.path.join(img_dir, f'appraisal_{n:02d}.{ext}')
            with open(fn, 'wb') as f:
                f.write(info['image'])
            cap = caps[0] if is_doc else (caps[k] if k < len(caps) else '')
            r = rect(x)
            if r and not is_doc:
                below = [s for s in spans if s[1] >= r.y1 - 3 and s[0] < r.x1 and s[2] > r.x0 and not SKIP_LINE.search(s[4]) and norm(s[4]) != title]
                if below:
                    cap = min(below, key=lambda s: s[1])[4].replace('\n', ' ')
            images.append({'src': os.path.relpath(fn, base).replace('\\', '/'), 'caption': cap, 'group': 'doc' if is_doc else 'photo', 'page': pi + 1})
    # 사진 먼저, 도면은 뒤로 (보고서에서 사진이 위)
    images.sort(key=lambda i: (i['group'] == 'doc', i['page']))
    result = {'images': images, 'notes': notes}
    js = json.dumps(result, ensure_ascii=False, indent=2)
    if out_json:
        with open(out_json, 'w', encoding='utf-8') as f:
            f.write(js)
    sys.stdout.reconfigure(encoding='utf-8')
    print(js)
    print(f'\n이미지 {len(images)}개 (사진 {sum(i["group"] == "photo" for i in images)} · 도면 {sum(i["group"] == "doc" for i in images)}) → {img_dir}', file=sys.stderr)


if __name__ == '__main__':
    main()
