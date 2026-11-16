#!/usr/bin/env python3
"""법원 감정평가서 PDF에서 사진 · 위치도 · 내부구조도와 요항표 내용을 꺼낸다.

사용법:
  python3 extract_appraisal.py appraisal.pdf img/appraisal [--json appraisal.json] [--photo 18-21] [--doc 15-17]

- 이미지는 img 폴더에 파일로 저장하고, data.json의 `appraisal`에 넣을 JSON을 출력한다
  (--json을 주면 파일로도 저장). 경로는 --json 파일 기준 상대경로, 없으면 현재 폴더 기준.
- 글자를 고를 수 있는 PDF: '사진용지' · '위치도' 같은 쪽 제목으로 사진 쪽과 도면 쪽을 찾는다.
  사진 설명(caption)은 사진 바로 아래 글자 줄로 짝지어서 틀릴 수 있다. Claude가 한 번 훑어보고 고친다.
- 글자 없이 쪽마다 그림 한 장뿐인 스캔본 PDF: 쪽 그림에서 사진 · 지도처럼 색이 꽉 찬 네모 칸을 찾아
  잘라 낸다. 큰 칸이 2개 이상인 쪽은 사진, 아주 큰 칸 1개인 쪽은 도면으로 짐작한다.
  글자를 못 읽으니 사진 설명과 요항표는 Claude가 PDF 쪽을 보고 채운다.
- 짐작이 틀리면 --photo / --doc 으로 쪽 번호를 직접 준다. 주면 그 쪽만 꺼낸다 (예: --photo 18-21 --doc 15,16,17).
- 감정평가법인 로고 · 나침반 · 도장 같은 작은 그림은 뺀다.

필요: pip install pymupdf numpy --break-system-packages
"""
import json, os, re, sys

MIN_SIDE = 500                 # 이보다 작은 그림(로고 · 나침반)은 뺀다
SCAN_DPI, CROP_DPI, PAGE_DPI = 100, 200, 110   # 칸 찾기 · 잘라 낸 사진 · 쪽 통째 저장 해상도
PLAN_SCAN_DPI, PLAN_DPI = 150, 250             # 도면 찾기 · 잘라 낸 도면 해상도 (치수 글자가 읽히게)
DOC_TITLES = ('광역위치도', '상세위치도', '위치도', '지적도', '지적개황도', '내부구조도', '건물개황도', '건물배치도', '배치도', '평면도', '토지이용계획', '지번약도')
PLAN_RE = re.compile(r'구조도|배치도|평면|개황도')   # 선으로 그린 도면 쪽 — 페이지 통째 대신 도면 부분만 잘라 낸다
PHOTO_TITLES = ('사진용지', '사진', '현황사진')
NOTE_KEYS = ['위치 및 주위환경', '교통상황', '건물의 구조', '이용상태', '설비내역', '토지의 형상 및 이용상태',
             '인접 도로상태', '토지이용계획 및 제한상태', '공부와의 차이', '기타참고사항']
SKIP_LINE = re.compile(r'^(A\d{4}-|Page\s*:|소\s*재\s*지|\d+$)|감정평가사|프로퍼티|법인|합동사무소')


def norm(s):
    return re.sub(r'\s+', '', s or '')


def page_title(lines):
    for l in lines[:12]:
        n = norm(l)
        if n in DOC_TITLES or n in PHOTO_TITLES or re.sub(r'\(.{1,8}\)$', '', n) in DOC_TITLES:   # '건물개황도(1층)'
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


def parse_pages(s):
    """'15-17,21' → {15, 16, 17, 21}"""
    out = set()
    for part in re.split(r'[,\s]+', (s or '').strip()):
        if part:
            a, _, b = part.partition('-')
            out.update(range(int(a), int(b or a) + 1))
    return out


def runs(mask, min_len):
    """True가 min_len 이상 이어진 구간 [(시작, 끝)]"""
    out, start = [], None
    for i, v in enumerate(list(mask) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i))
            start = None
    return out


def boxes_on(page, fitz):
    """쪽을 그림으로 그려서 사진 · 지도처럼 색이 꽉 찬 네모 칸을 찾는다 (위→아래, 왼→오른 순서).
    빈 가로줄로 띠를 나누고, 띠 안을 빈 세로줄로 칸을 나눈 뒤, 칸 안이 40% 넘게 채워진 것만 남긴다
    (사진은 거의 꽉 차고, 흰 도로가 많은 지도도 절반쯤 찬다). 글자 줄 · 표 · 테두리 선은 빈 곳이 많고
    (10~25%), 도장 · 나침반은 작아서 빠진다."""
    import numpy as np
    pix = page.get_pixmap(dpi=SCAN_DPI)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.int16)
    mx, mn = a.max(2), a.min(2)
    ink = (mx < 215) | (mx - mn > 30)            # 진하거나 색이 있는 점
    min_px, s, out = int(SCAN_DPI * 0.8), 72 / SCAN_DPI, []
    for y0, y1 in runs(ink.mean(1) >= 0.012, min_px):
        for x0, x1 in runs(ink[y0:y1].mean(0) >= 0.3, min_px):
            ys = np.where(ink[y0:y1, x0:x1].mean(1) >= 0.3)[0]
            if len(ys) < min_px:
                continue
            t, b = y0 + int(ys[0]), y0 + int(ys[-1]) + 1
            if ink[t:b, x0:x1].mean() >= 0.4:
                out.append(fitz.Rect(x0 * s, t * s, x1 * s, b * s))
    return sorted(out, key=lambda r: (round(r.y0 / 20), r.x0))


def max_run(b):
    """2차원 참거짓 배열에서 가로로 가장 길게 이어진 참의 길이"""
    import numpy as np
    if not b.size:
        return 0
    d = np.diff(np.pad(b, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    s, e = np.argwhere(d == 1), np.argwhere(d == -1)
    return int((e[:, 1] - s[:, 1]).max()) if len(s) else 0


def drawing_boxes(page, fitz):
    """선으로 그린 도면 쪽(내부구조도 · 배치도 · 평면도)에서 도면 부분만 찾는다 (위→아래, 왼→오른 순서).
    쪽 제목 · 소재지 같은 글자와 테두리 선(쪽 폭 · 높이의 60% 넘게 곧게 이어진 줄)을 지우고, 가까운 선끼리 묶은 덩어리 중
    크고(쪽의 2% 이상) 안에 빈 가로줄이 거의 없는 것만 남긴다 — 글자 덩어리(설명 · 주의 문구)는 줄 사이가 비어 빠진다.
    표 · 범례처럼 납작한 띠(가로세로 3배 넘음)와 다른 도면을 통째로 감싼 테두리 덩어리도 뺀다.
    한 쪽에 배치도와 호실 평면이 함께 있으면 따로 잘린다. 못 찾으면 빈 목록."""
    import numpy as np
    from collections import deque
    pix = page.get_pixmap(dpi=PLAN_SCAN_DPI)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.int16)
    mx, mn = a.max(2), a.min(2)
    ink = (mx < 210) | (mx - mn > 40)
    H, W = ink.shape
    k = PLAN_SCAN_DPI / 72
    for b in page.get_text('blocks'):          # 글자 칸(제목 · 소재지 · 쪽 번호)은 지운다
        if b[4].strip():
            x0, y0, x1, y1 = [int(round(v * k)) for v in b[:4]]
            ink[max(0, y0 - 2):y1 + 2, max(0, x0 - 2):x1 + 2] = False
    for axis in (0, 1):                        # 테두리 · 표 줄
        m = ink if axis == 0 else ink.T
        long_ = [i for i in range(m.shape[0]) if m[i].sum() >= 0.6 * m.shape[1] and max_run(m[i][None, :]) >= 0.6 * m.shape[1]]
        m[long_, :] = False
    c = 4                                      # 4픽셀 칸으로 줄이고 2칸씩 넓혀 가까운 선을 한 덩어리로
    gh, gw = H // c, W // c
    g = ink[:gh * c, :gw * c].reshape(gh, c, gw, c).any(axis=(1, 3))
    dl = g.copy()
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            dl |= np.roll(np.roll(g, dy, 0), dx, 1)
    lab, comps = np.zeros(dl.shape, np.int32), []
    for y0, x0 in zip(*np.nonzero(dl)):
        if lab[y0, x0]:
            continue
        n = len(comps) + 1
        lab[y0, x0] = n
        q, t, bt, l, r = deque([(y0, x0)]), y0, y0, x0, x0
        while q:
            y, x = q.popleft()
            t, bt, l, r = min(t, y), max(bt, y), min(l, x), max(r, x)
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < gh and 0 <= xx < gw and dl[yy, xx] and not lab[yy, xx]:
                    lab[yy, xx] = n
                    q.append((yy, xx))
        comps.append((t * c, (bt + 1) * c, l * c, (r + 1) * c))
    keep = []
    for t, bt, l, r in comps:
        bw, bh = r - l, bt - t
        if bw < 0.08 * W or bh < 0.06 * H or bw * bh < 0.02 * W * H or max(bw, bh) > 3 * min(bw, bh):
            continue
        if (ink[t:bt, l:r].sum(1) == 0).mean() < 0.15:   # 글자 덩어리는 줄 사이가 비고(빈 가로줄 35% 넘음), 도면은 벽선이 위아래로 이어진다(10% 아래)
            keep.append((t, bt, l, r))
    inside = lambda a, b: a[0] >= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] <= b[3]
    keep = [a for a in keep if not any(b is not a and inside(b, a) for b in keep)]
    pad = 0.015 * page.rect.width
    out = [(fitz.Rect(l / k - pad, t / k - pad, r / k + pad, bt / k + pad) & page.rect) for t, bt, l, r in keep]
    return sorted(out, key=lambda r: (round(r.y0 / 20), r.x0))


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    pdf, img_dir = a[0], a[1]
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    out_json = opt('--json')
    want_photo, want_doc = parse_pages(opt('--photo')), parse_pages(opt('--doc'))
    explicit = bool(want_photo or want_doc)
    try:
        import fitz
    except ImportError:
        print('PyMuPDF가 없어요: pip install pymupdf --break-system-packages', file=sys.stderr); sys.exit(2)
    os.makedirs(img_dir, exist_ok=True)
    base = os.path.dirname(os.path.abspath(out_json)) if out_json else os.getcwd()
    d = fitz.open(pdf)
    images, notes, seen, guessed, blind, plans = [], [], set(), [], [], []
    no_text = sum(len(p.get_text().strip()) for p in d) < 20 * len(d)

    def save(pix, page_no, group, cap, where=''):
        fn = os.path.join(img_dir, f'appraisal_{len(images) + 1:02d}.jpg')
        try:
            pix.save(fn, jpg_quality=85)
        except TypeError:
            pix.save(fn)
        images.append({'src': os.path.relpath(fn, base).replace('\\', '/'), 'caption': cap, 'group': group, 'page': page_no})
        if not cap:
            blind.append(f'{os.path.basename(fn)} ← {page_no}쪽 {where}'.rstrip())

    for pi, page in enumerate(d):
        pno, area = pi + 1, page.rect.get_area()
        text = page.get_text()
        lines = [l.strip() for l in text.split('\n') if l.strip()]
        if '요항표' in text:  # 페이지 위쪽 목차 줄을 건너뛰고 '요항표' 제목 뒤부터 읽는다 (여러 쪽이면 이어 붙임)
            for k, v in parse_notes(text[text.rindex('요항표') + 3:]):
                if k not in [x for x, _ in notes]:
                    notes.append([k, v])
        title = page_title(lines)
        boxes = None
        if explicit:
            role = 'photo' if pno in want_photo else 'doc' if pno in want_doc else None
        elif title:
            role = 'photo' if title in PHOTO_TITLES else 'doc'
        elif not text.strip():  # 글자 없는 스캔 쪽: 꽉 찬 칸 모양으로 짐작
            try:
                boxes = [r for r in boxes_on(page, fitz) if r.get_area() >= 0.04 * area]
            except ImportError:
                print('numpy가 없어 스캔본 사진을 못 잘라요: pip install numpy --break-system-packages', file=sys.stderr); sys.exit(2)
            role = 'photo' if len(boxes) >= 2 else ('doc' if boxes[0].get_area() >= 0.3 * area else 'photo') if boxes else None
            if role:
                guessed.append((pno, role))
        else:
            role = None
        if not role:
            continue
        is_doc = role == 'doc'
        group = 'doc' if is_doc else 'photo'
        spans = [(b[0], b[1], b[2], b[3], b[4].strip()) for b in page.get_text('blocks') if b[4].strip()]
        caps = [title] if is_doc else [l for l in lines if norm(l) != title and not SKIP_LINE.search(l)]

        def below(r):  # 사진 바로 아래 글자 줄을 설명으로
            c = [s for s in spans if s[1] >= r.y1 - 3 and s[0] < r.x1 and s[2] > r.x0 and not SKIP_LINE.search(s[4]) and norm(s[4]) != title]
            return min(c, key=lambda s: s[1])[4].replace('\n', ' ') if c else ''

        def plan_cut():  # 도면 쪽: 페이지 통째가 아니라 도면 부분만 (배치도 · 평면이 따로 있으면 따로)
            try:
                rs = drawing_boxes(page, fitz)
            except ImportError:
                return False
            if not rs or (len(rs) == 1 and rs[0].get_area() >= 0.8 * area):
                return False
            for x in page.get_images(full=True):
                seen.add(x[0])
            first = len(images) + 1
            for k, r in enumerate(rs):
                cap = (f'{title} {"①②③④⑤⑥⑦⑧⑨"[k]}' if len(rs) > 1 and k < 9 else title) if title else ''
                save(page.get_pixmap(dpi=PLAN_DPI, clip=r), pno, 'doc', cap, f'도면 {k + 1}' if len(rs) > 1 else '도면')
            plans.append(f'{pno}쪽 {len(rs)}개(appraisal_{first:02d}' + (f'~{len(images):02d}' if len(rs) > 1 else '') + ')')
            return True

        if is_doc and PLAN_RE.search(title) and plan_cut():
            continue

        # 1) 사진이 한 장씩 따로 들어 있는 PDF: 원본 그림 파일을 그대로 꺼낸다 (쪽 전체를 덮는 스캔 그림은 제외)
        def rect(x):
            r = page.get_image_rects(x[0])
            return r[0] if r else None
        emb = [x for x in page.get_images(full=True) if x[2] >= MIN_SIDE and x[3] >= MIN_SIDE and x[0] not in seen]
        emb = [x for x in emb if not rect(x) or rect(x).get_area() < 0.7 * area]
        if emb:
            emb.sort(key=lambda x: (round(rect(x).y0 / 20), rect(x).x0) if rect(x) else (0, 0))
            for k, x in enumerate(emb):
                seen.add(x[0])
                info = d.extract_image(x[0])
                ext = 'jpg' if info['ext'] in ('jpeg', 'jpg') else info['ext']
                fn = os.path.join(img_dir, f'appraisal_{len(images) + 1:02d}.{ext}')
                with open(fn, 'wb') as f:
                    f.write(info['image'])
                cap = caps[0] if is_doc else (caps[k] if k < len(caps) else '')
                if rect(x) and not is_doc:
                    cap = below(rect(x)) or cap
                images.append({'src': os.path.relpath(fn, base).replace('\\', '/'), 'caption': cap, 'group': group, 'page': pno})
            continue
        # 2) 스캔한 쪽: 꽉 찬 칸을 잘라 낸다. 도면은 가장 큰 칸 하나(쪽의 25% 이상일 때), 없으면 쪽 통째로
        if boxes is None:
            try:
                boxes = [r for r in boxes_on(page, fitz) if r.get_area() >= 0.04 * area]
            except ImportError:
                boxes = []
        if is_doc:
            boxes = [max(boxes, key=lambda r: r.get_area())] if boxes and max(r.get_area() for r in boxes) >= 0.25 * area else []
        if not boxes and is_doc and not PLAN_RE.search(title) and plan_cut():   # 꽉 찬 칸이 없는 도면 쪽(스캔본 내부구조도 등)
            continue
        if not boxes:
            save(page.get_pixmap(dpi=PAGE_DPI), pno, group, title if is_doc else '', '쪽 통째')
            continue
        for k, r in enumerate(boxes):
            cap = title if is_doc else below(r) if text.strip() else ''
            save(page.get_pixmap(dpi=CROP_DPI, clip=r), pno, group, cap, f'{k + 1}번째 칸' if len(boxes) > 1 else '')

    # 사진 먼저, 도면은 뒤로 (보고서에서 사진이 위)
    images.sort(key=lambda i: (i['group'] == 'doc', i['page']))
    result = {'images': images, 'notes': notes}
    js = json.dumps(result, ensure_ascii=False, indent=2)
    if out_json:
        with open(out_json, 'w', encoding='utf-8') as f:
            f.write(js)
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    print(js)
    err = lambda m: print(m, file=sys.stderr)
    err(f'\n이미지 {len(images)}개 (사진 {sum(i["group"] == "photo" for i in images)} · 도면 {sum(i["group"] == "doc" for i in images)}) → {img_dir}')
    if guessed:
        pick = lambda g: ','.join(str(p) for p, r in guessed if r == g) or '없음'
        err(f'글자 없는 스캔 쪽이라 모양으로 짐작했어요: 사진 {pick("photo")}쪽 · 도면 {pick("doc")}쪽. '
            '틀리면 --photo / --doc 로 쪽 번호를 주세요 (예: --photo 18-21 --doc 15-17).')
    if plans:
        err('도면 쪽은 도면 부분만 잘라 냈어요: ' + ' · '.join(plans) + ' — 캡션에 배치도 · 평면 구분과 도면에 적힌 치수를 적으세요 (plan.md 2-2)')
    if blind:
        err('설명(caption)을 못 읽은 그림이에요. PDF 쪽을 보고 채우세요: ' + ' · '.join(blind))
    if no_text and not notes:
        err('글자 없는 스캔본이라 요항표(notes)를 못 읽었어요. PDF의 "감정평가요항표" 쪽을 보고 직접 채우세요.')


if __name__ == '__main__':
    main()
