#!/usr/bin/env python3
"""임장보고서 HTML → 스터디 발표 슬라이드(.pptx).

사용법:
  python3 build_slides.py 보고서.html 발표.pptx [--template slides_template.pptx] [--no-maps]

- 보고서 HTML 안의 데이터(사진 포함)로 만든다. 스터디원이 HTML에서 고치고 [저장]한 최신본을 넣으면 된다.
- 양식은 assets/slides_template.pptx (레벨업 스터디 발표 양식: 표지 · 목차 · 섹션 · 본문 · 결론).
  표는 파워포인트 표로 넣어서 발표 전에 바로 고칠 수 있다. 내용이 넘치면 다음 쪽으로 이어 붙인다.
- 지도(입지 · 월세 · 전세 · 매매 카드 지도)는 헤드리스 브라우저(playwright)로 보고서 화면을 캡처해 넣는다.
  인터넷이 안 되는 환경에서는 지도 배경 없이 핀 · 카드만 찍히니 --no-maps로 빼고, 보고서에서 캡처해 붙인다.
- 슬라이드 메모(발표자 노트)에 출처와 확인할 점을 적는다.

필요: pip install python-pptx pillow playwright --break-system-packages && python3 -m playwright install chromium
"""
import base64, io, json, math, os, re, sys

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt
from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TEMPLATE = os.path.join(HERE, '..', 'assets', 'slides_template.pptx')
EMU = 914400
FONT = '맑은 고딕'
TEAL, DARK, LIGHT = RGBColor(0x07, 0xAD, 0xB5), RGBColor(0x1A, 0x6E, 0x7A), RGBColor(0xE6, 0xF2, 0xF3)
INK, MUTED, LINE = RGBColor(0x22, 0x22, 0x22), RGBColor(0x5F, 0x6B, 0x78), RGBColor(0xC9, 0xD6, 0xD8)
RED, RED_BG, GRAY_BG, YEL_BG, WHITE = RGBColor(0xB4, 0x23, 0x18), RGBColor(0xFD, 0xEC, 0xEC), RGBColor(0xEE, 0xF1, 0xF4), RGBColor(0xFF, 0xF4, 0xD1), RGBColor(0xFF, 0xFF, 0xFF)
X0, X1, Y0, Y1 = 0.45, 10.38, 1.12, 6.98          # 본문 영역 (인치) — 위 제목, 아래 저작권 줄 사이
W = X1 - X0
L_COVER, L_TOC, L_BODY, L_SECTION, L_CONCL = 0, 1, 2, 4, 5


def I(v):
    return Emu(int(round(v * EMU)))


def has(v):
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ''
    if isinstance(v, (list, dict)):
        return len(v) > 0
    return True


def lines(v):
    if isinstance(v, list):
        return [str(x) for x in v if has(x)]
    return [x for x in str(v or '').split('\n') if x.strip()]


def won(n):
    try:
        return f'{int(round(float(n))):,}'
    except (TypeError, ValueError):
        return '-'


def eok(n):
    try:
        n = int(round(float(n)))
    except (TypeError, ValueError):
        return '-'
    e, r = divmod(abs(n) // 10000, 10000)
    s = (f'{e}억' if e else '') + (f' {r:,}만' if r else '')
    return ('-' if n < 0 else '') + (s.strip() or '0')


def pct(v, d=1):
    return '-' if v is None or not math.isfinite(v) else f'{v * 100:.{d}f}%'


def hexof(c):
    return str(c)


# ── 글자 폭 어림 (줄바꿈 · 표 높이 계산용) ──
def em_width(s):
    w = 0.0
    for ch in s:
        o = ord(ch)
        if ch == ' ':
            w += 0.3
        elif o < 0x80:
            w += 0.62 if ch.isupper() else 0.55
        elif 0x2000 <= o <= 0x206F or ch in '·…→←↑↓':
            w += 0.6
        else:
            w += 1.0
    return w


def n_lines(text, width_in, pt):
    cap = max(1.0, width_in * 72 / pt)
    return sum(max(1, math.ceil(em_width(p) * 1.05 / cap)) for p in str(text).split('\n'))


def text_h(text, width_in, pt, spacing=1.22):
    return n_lines(text, width_in, pt) * pt * spacing / 72


# ── 도형 · 글자 ──
def style_run(r, pt, bold=False, color=INK, font=FONT, italic=False):
    f = r.font
    f.size, f.bold, f.italic = Pt(pt), bold, italic
    f.color.rgb = color
    f.name = font
    rPr = r._r.get_or_add_rPr()
    latin = rPr.find(qn('a:latin'))
    ea = rPr.find(qn('a:ea'))
    if ea is None:
        ea = etree.Element(qn('a:ea'))
        latin.addnext(ea)
    ea.set('typeface', font)


def set_bullet(p):
    pPr = p._p.get_or_add_pPr()
    pPr.set('marL', str(int(0.2 * EMU)))
    pPr.set('indent', str(int(-0.2 * EMU)))
    for tag in ('a:buNone', 'a:buChar', 'a:buAutoNum'):
        for e in pPr.findall(qn(tag)):
            pPr.remove(e)
    etree.SubElement(pPr, qn('a:buChar'), char='•')


def fill_paras(tf, paras, pt, color=INK, bold=False, bullets=False, align=PP_ALIGN.LEFT, space_after=4, font=FONT):
    """paras: 문자열 또는 [(글자, {bold, color, pt})...] 묶음의 리스트"""
    tf.word_wrap = True
    first = True
    for para in paras:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.alignment = align
        p.space_after = Pt(space_after)
        runs = para if isinstance(para, list) else [(str(para), {})]
        for txt, o in runs:
            r = p.add_run()
            r.text = txt
            style_run(r, o.get('pt', pt), o.get('bold', bold), o.get('color', color), font=o.get('font', font))
        if bullets:
            set_bullet(p)


def add_text(slide, x, y, w, h, paras, pt=12, color=INK, bold=False, bullets=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, fill=None, line=None, shape=None, margin=0.06, name=None, font=FONT, space_after=4):
    if shape:
        sh = slide.shapes.add_shape(shape, I(x), I(y), I(w), I(h))
        sh.shadow.inherit = False
        if fill is not None:
            sh.fill.solid(); sh.fill.fore_color.rgb = fill
        else:
            sh.fill.background()
        if line is not None:
            sh.line.color.rgb = line; sh.line.width = Pt(0.75)
        else:
            sh.line.fill.background()
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            sh.adjustments[0] = 0.08
    else:
        sh = slide.shapes.add_textbox(I(x), I(y), I(w), I(h))
        if fill is not None:
            sh.fill.solid(); sh.fill.fore_color.rgb = fill
    if name:
        sh.name = name
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = I(margin)
    tf.margin_top = tf.margin_bottom = I(margin * 0.7)
    tf.vertical_anchor = anchor
    tf.auto_size = None
    fill_paras(tf, paras, pt, color, bold, bullets, align, space_after, font)
    return sh


def set_cell(cell, text, pt, bold=False, color=INK, fill=None, align=PP_ALIGN.LEFT, border=LINE):
    cell.margin_left = cell.margin_right = I(0.05)
    cell.margin_top = cell.margin_bottom = I(0.025)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame
    tf.word_wrap = True
    for i, t in enumerate(str(text if text is not None else '').split('\n')):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run(); r.text = t
        style_run(r, pt, bold, color)
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB', 'a:solidFill', 'a:noFill'):
        for e in tcPr.findall(qn(tag)):
            tcPr.remove(e)
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
        ln = etree.SubElement(tcPr, qn(tag), w='9525', cap='flat', cmpd='sng', algn='ctr')
        etree.SubElement(etree.SubElement(ln, qn('a:solidFill')), qn('a:srgbClr'), val=hexof(border))
        etree.SubElement(ln, qn('a:prstDash'), val='solid')
    if fill is not None:
        etree.SubElement(etree.SubElement(tcPr, qn('a:solidFill')), qn('a:srgbClr'), val=hexof(fill))
    else:
        etree.SubElement(tcPr, qn('a:noFill'))


def row_heights(cols, rows, widths, pt, head_pt):
    hs = [max(text_h(c, w - 0.1, head_pt) for c, w in zip(cols, widths)) + 0.07] if cols else []
    for r in rows:
        hs.append(max(text_h(c, w - 0.1, pt) for c, w in zip(r, widths)) + 0.07)
    return hs


def add_table(slide, x, y, widths, cols, rows, pt=10.5, head_pt=None, num=(), center=(), row_fill=None, row_color=None,
              head_fill=DARK, first_col_fill=None, name=None):
    """표를 그리고 실제로 쓴 높이(인치)를 돌려준다."""
    head_pt = head_pt or pt
    hs = row_heights(cols, rows, widths, pt, head_pt)
    n = len(rows) + (1 if cols else 0)
    shp = slide.shapes.add_table(n, len(widths), I(x), I(y), I(sum(widths)), I(sum(hs)))
    if name:
        shp.name = name
    tbl = shp.table
    tblPr = tbl._tbl.tblPr
    sid = tblPr.find(qn('a:tableStyleId'))
    if sid is None:
        sid = etree.SubElement(tblPr, qn('a:tableStyleId'))
    sid.text = '{2D5ABB26-0587-4C30-8999-92F81FD0307C}'    # 스타일 없음 · 눈금 없음 — 색은 칸마다 직접
    tblPr.set('firstRow', '1' if cols else '0'); tblPr.set('bandRow', '0')
    for i, w in enumerate(widths):
        tbl.columns[i].width = I(w)
    ri = 0
    if cols:
        for j, c in enumerate(cols):
            set_cell(tbl.cell(0, j), c, head_pt, True, WHITE, head_fill, PP_ALIGN.CENTER, border=head_fill)
        tbl.rows[0].height = I(hs[0])
        ri = 1
    for k, r in enumerate(rows):
        fill = row_fill(r) if row_fill else None
        color = row_color(r) if row_color else INK
        for j, c in enumerate(r):
            al = PP_ALIGN.RIGHT if j in num else (PP_ALIGN.CENTER if j in center else PP_ALIGN.LEFT)
            f = fill if fill is not None else (first_col_fill if (j == 0 and first_col_fill is not None) else None)
            set_cell(tbl.cell(ri + k, j), c, pt, bold=(j == 0 and first_col_fill is not None), color=color, fill=f, align=al)
        tbl.rows[ri + k].height = I(hs[ri + k] if cols else hs[k])
    return sum(hs)


def fit_widths(cols, rows, total, pt, minw=0.55, maxw=None):
    """칸마다 글자 양에 비례해 폭을 나눈다."""
    n = len(cols) if cols else len(rows[0])
    need = []
    for j in range(n):
        vals = ([cols[j]] if cols else []) + [r[j] for r in rows]
        longest = max(max(em_width(p) for p in str(v).split('\n')) for v in vals)
        need.append(min(longest, 34) + 1.5)
    s = sum(need)
    ws = [max(minw, total * x / s) for x in need]
    k = total / sum(ws)
    return [w * k for w in ws]


class Deck:
    def __init__(self, template):
        self.prs = Presentation(template)
        self.layouts = self.prs.slide_layouts

    def slide(self, layout, title=None, notes=None):
        s = self.prs.slides.add_slide(self.layouts[layout])
        if title is not None:
            for ph in s.placeholders:
                if ph.placeholder_format.type in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
                    ph.text = title
                    break
        if notes:
            s.notes_slide.notes_text_frame.text = notes
        return s

    def body(self, title, notes=None):
        return self.slide(L_BODY, title, notes)

    def table_pages(self, title, cols, rows, widths=None, pt=10.5, head_pt=None, top=Y0, bottom=Y1, notes=None,
                    before=None, after=None, **kw):
        """표가 한 쪽에 안 들어가면 머리줄을 반복해 여러 쪽으로 나눈다.
        before / after = (그리는 함수(slide, y), 높이) — 표 위 설명 상자 · 표 아래 글머리표. 자리가 모자라면 다음 쪽으로 넘긴다."""
        widths = widths or fit_widths(cols, rows, W, pt)
        hs = row_heights(cols, rows, widths, pt, head_pt or pt)
        head_h, body = (hs[0], hs[1:]) if cols else (0, hs)
        bh = before[1] if before else 0
        chunks, cur, h = [], [], 0.0
        for r, rh in zip(rows, body):
            limit = (bottom - top) - head_h - (bh if not chunks else 0)
            if cur and h + rh > limit:
                chunks.append((cur, h)); cur, h = [], 0.0
            cur.append(r); h += rh
        chunks.append((cur, h))
        n = len(chunks)
        extra = after and (top + (bh if n == 1 else 0) + head_h + chunks[-1][1] + 0.15 + after[1] > bottom)
        total = n + (1 if extra else 0)
        slides = []
        for i, (ch, _) in enumerate(chunks):
            s = self.body(title if total == 1 else f'{title} ({i + 1}/{total})', notes)
            y = top
            if i == 0 and before:
                before[0](s, y); y += bh
            used = add_table(s, X0, y, widths, cols, ch, pt=pt, head_pt=head_pt, **kw) if ch else 0
            if i == n - 1 and after and not extra:
                after[0](s, y + used + 0.15)
            slides.append(s)
        if extra:
            s = self.body(f'{title} ({total}/{total})', notes)
            after[0](s, top)
            slides.append(s)
        return slides

    def drop_last(self):
        lst = self.prs.slides._sldIdLst
        sid = lst[-1]
        self.prs.part.drop_rel(sid.rId)
        lst.remove(sid)


def lead_box(text, pt=11.5):
    """표 위 설명 상자 (그리는 함수, 높이)"""
    if not has(text):
        return None
    hh = text_h(text, W - 0.3, pt) + 0.26
    return (lambda sl, y: add_text(sl, X0, y, W, hh, [text], pt=pt, color=DARK, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.12, anchor=MSO_ANCHOR.MIDDLE), hh + 0.15)


def bullet_box(items, pt=11, color=INK):
    """표 아래 글머리표 (그리는 함수, 높이)"""
    items = lines(items)
    if not items:
        return None
    hh = sum(text_h(t, W - 0.35, pt) for t in items) + 0.08 * len(items) + 0.1
    return (lambda sl, y: add_text(sl, X0, y, W, hh, items, pt=pt, bullets=True, color=color, space_after=3), hh)


def block_h(b):
    pt = b.get('pt', 10.5)
    h = 0.36 if has(b.get('title')) else 0
    if has(b.get('lead')):
        h += text_h(b['lead'], W - 0.3, 11) + 0.26 + 0.12
    if has(b.get('rows')):
        h += sum(row_heights(b.get('cols'), b['rows'], b['widths'], pt, pt)) + 0.12
    bl = lines(b.get('bullets'))
    if bl:
        h += sum(text_h(t, W - 0.35, 10.5) for t in bl) + 0.08 * len(bl) + 0.1
    return h + 0.18


def basis_block(b, short=18):
    """기준점 표 한 개 → stack_blocks 덩어리. 칸 6개 이하에 값이 다 짧으면 폭을 똑같이 나누고 가운데 맞춤,
    긴 설명 칸이 있거나 칸이 많으면 글자 양대로 폭을 나누고 짧은 칸만 가운데 맞춤."""
    cols, rows = b.get('cols') or [], b.get('rows') or []
    lw = [max(em_width(p) for v in [c] + [r[j] if j < len(r) else '' for r in rows] for p in str(v).split('\n')) for j, c in enumerate(cols)]
    equal = len(cols) <= 6 and all(x <= short for x in lw)
    return {'title': b.get('title'), 'lead': b.get('lead'), 'cols': cols, 'rows': rows, 'bullets': b.get('bullets'),
            'widths': [W / len(cols)] * len(cols) if equal else None, 'center': tuple(j for j, x in enumerate(lw) if x <= short)}


def stack_blocks(D, title, blocks, notes=None):
    """제목 · 설명 · 표 · 글머리표로 된 작은 덩어리를 한 쪽에 차례로 쌓고, 넘치면 다음 쪽으로."""
    blocks = [b for b in blocks if has(b.get('rows'))]
    for b in blocks:
        b['widths'] = b.get('widths') or fit_widths(b.get('cols'), b['rows'], W, b.get('pt', 10.5))
    pages, cur, h = [], [], 0.0
    for b in blocks:
        bh = block_h(b)
        if cur and h + bh > Y1 - Y0:
            pages.append(cur); cur, h = [], 0.0
        cur.append(b); h += bh
    if cur:
        pages.append(cur)
    for i, pg in enumerate(pages):
        if len(pg) == 1 and block_h(pg[0]) > Y1 - Y0:       # 한 덩어리가 한 쪽보다 크면 표 쪽 나눔으로
            b = pg[0]
            D.table_pages(b.get('title') or title, b.get('cols'), b['rows'], widths=b['widths'], pt=b.get('pt', 10.5), notes=notes,
                          before=lead_box(b.get('lead'), 11), after=bullet_box(b.get('bullets'), 10.5), num=tuple(b.get('num') or ()), center=tuple(b.get('center') or ()))
            continue
        s = D.body(title if len(pages) == 1 else f'{title} ({i + 1}/{len(pages)})', notes)
        y = Y0
        for b in pg:
            pt = b.get('pt', 10.5)
            if has(b.get('title')):
                add_text(s, X0, y, W, 0.32, [[(b['title'], {'bold': True, 'color': DARK})]], pt=11.5, margin=0.02)
                y += 0.36
            if has(b.get('lead')):
                hh = text_h(b['lead'], W - 0.3, 11) + 0.26
                add_text(s, X0, y, W, hh, [b['lead']], pt=11, color=DARK, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)
                y += hh + 0.12
            y += add_table(s, X0, y, b['widths'], b.get('cols'), b['rows'], pt=pt, num=tuple(b.get('num') or ()), center=tuple(b.get('center') or ())) + 0.12
            bl = lines(b.get('bullets'))
            if bl:
                hh = sum(text_h(t, W - 0.35, 10.5) for t in bl) + 0.08 * len(bl) + 0.1
                add_text(s, X0, y, W, hh, bl, pt=10.5, bullets=True, space_after=2)
                y += hh
            y += 0.18


# ── 이미지 ──
def img_bytes(src, base_dir):
    if not src:
        return None
    if src.startswith('data:image/'):
        return base64.b64decode(src.split(',', 1)[1])
    p = src if os.path.isabs(src) else os.path.join(base_dir, src)
    return open(p, 'rb').read() if os.path.exists(p) else None


def add_pic(slide, data, x, y, w, h, crop=False):
    """crop=False: 상자 안에 비율 유지로 넣고 가운데 정렬 / crop=True: 상자를 꽉 채우고 넘치는 부분은 잘라 냄"""
    im = Image.open(io.BytesIO(data))
    iw, ih = im.size
    if crop:
        pic = slide.shapes.add_picture(io.BytesIO(data), I(x), I(y), I(w), I(h))
        r_box, r_img = w / h, iw / ih
        if r_img > r_box:
            c = (1 - r_box / r_img) / 2; pic.crop_left = pic.crop_right = c
        else:
            c = (1 - r_img / r_box) / 2; pic.crop_top = pic.crop_bottom = c
        return pic
    r = min(w / iw, h / ih)
    pw, ph = iw * r, ih * r
    return slide.shapes.add_picture(io.BytesIO(data), I(x + (w - pw) / 2), I(y + (h - ph) / 2), I(pw), I(ph))


def photo_grid(slide, items, base_dir, x, y, w, h, cols=2, cap_pt=10):
    rows = max(1, math.ceil(len(items) / cols))
    gap, cap_h = 0.18, 0.32
    cw = (w - gap * (cols - 1)) / cols
    ch = (h - gap * (rows - 1)) / rows - cap_h
    for k, it in enumerate(items):
        data = img_bytes(it.get('src'), base_dir)
        if not data:
            continue
        cx, cy = x + (k % cols) * (cw + gap), y + (k // cols) * (ch + cap_h + gap)
        add_pic(slide, data, cx, cy, cw, ch, crop=True)
        cap = it.get('caption') or ''
        if it.get('memo'):
            cap = f'{cap} · {it["memo"]}' if cap else it['memo']
        if cap:
            add_text(slide, cx, cy + ch + 0.02, cw, cap_h, [cap], pt=cap_pt, color=MUTED, margin=0.02)


# ── 지도 캡처 ──
CREDITS = {}    # 지도 캡처마다 배경 그림 출처 (예: '지도 © 국토교통부 브이월드') — 발표자 노트에 적는다


def capture_maps(html_path, out_dir):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('[안내] playwright가 없어 지도를 캡처하지 못했어요 — pip install playwright && python3 -m playwright install chromium', file=sys.stderr)
        return {}
    import pathlib
    shots, blank = {}, []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1180, 'height': 900}, device_scale_factor=1.6)
        # 보고서 화면은 토스 스타일이지만 슬라이드 지도는 승인된 예전 카드 모양으로 찍는다 (template.html의 html.deck-capture 규칙).
        # 카드 자리는 처음 그릴 때 정해지므로 <html>이 생기자마자(보고서 스크립트보다 먼저) 붙인다.
        pg.add_init_script("new MutationObserver((m, o) => { const h = document.documentElement; if (h) { h.classList.add('deck-capture'); o.disconnect(); } }).observe(document, {childList: true});")
        if os.environ.get('MAP_OFFLINE'):        # 시험용: 인터넷이 막힌 실행 환경 흉내 (지도 타일 · 구글을 받지 못한다)
            pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        pg.goto(pathlib.Path(html_path).resolve().as_uri())
        pg.wait_for_timeout(1500)
        pg.add_style_tag(content='.map-warn{display:none!important}')   # 보고서용 안내 띠(근사 좌표 등)는 발표 캡처에서 뺀다 — 발표자 노트에 적음
        targets = [('location', '#s-location .stack'), ('rent', '#stack-market-rent'), ('jeonse', '#stack-market-jeonse'),
                   ('sale', '#stack-market-sale'), ('auction', '#stack-market-auction'), ('comp', '#stack-market-comp')]
        for key, sel in targets:
            el = pg.query_selector(sel)
            if not el:
                continue
            el.scroll_into_view_if_needed()
            pg.wait_for_timeout(2600)            # 지도 타일이 다 올라올 때까지
            if not el.evaluate("e => !!e.querySelector('.bgimg') || e.querySelectorAll('.vtile img.leaflet-tile-loaded').length > 2"):
                blank.append(key)                # 파일에 지도 그림이 없고, 이 실행 환경에서는 브이월드 타일도 못 받았다
            png = el.screenshot()
            CREDITS[key] = el.evaluate("e => ((e.closest('.mapbox') || e).querySelector('.map-copy') || {}).textContent || ''")
            im = Image.open(io.BytesIO(png)).convert('RGB')
            buf = io.BytesIO(); im.save(buf, 'JPEG', quality=86)
            shots[key] = buf.getvalue()
        b.close()
    if blank:
        print(f'[안내] 슬라이드 지도 {len(blank)}장은 지도 배경 없이 들어갔어요 — 보고서를 브라우저로 열어 [저장]을 누른 파일(지도 그림이 파일에 들어가요)로 '
              f'다시 만들면 지도가 나와요', file=sys.stderr)
    return shots


# ── 수익률 (보고서 계산식과 같음) ──
def calc_cases(S):
    T = S['meta'].get('type', '')
    commercial = T in ('근린상가', '지식산업센터')
    DEF = dict(ltv=0.8, rate=0.05, acqRate=0.04 if (commercial or T in ('오피스텔', '근린주택')) else 0.01, eduRatio=0.1, ruralRate=0.002,
               bond=1000000, legal=1000000, demolition=0, etcCost=0, deposit=0, rent=0, sale=0, taxRate=0.09)
    DEF.update((S.get('calc') or {}).get('defaults') or {})
    units = S.get('units') or []
    appr = sum(u.get('auction', {}).get('appraisal') or 0 for u in units) if units else (S.get('auction') or {}).get('appraisal') or 0
    out = []
    for c0 in (S.get('calc') or {}).get('cases') or []:
        c = dict(DEF); c.update(c0)
        n = lambda k: float(c.get(k) or 0)
        r = {}
        r['loan'] = n('bid') * n('ltv'); r['invest'] = n('bid') - r['loan']; r['bidRate'] = n('bid') / appr if appr else float('nan')
        r['acqTax'] = n('bid') * n('acqRate'); r['eduTax'] = r['acqTax'] * n('eduRatio'); r['ruralTax'] = n('bid') * n('ruralRate')
        r['acqTotal'] = r['acqTax'] + r['eduTax'] + r['ruralTax'] + n('bond') + n('legal'); r['etcTotal'] = n('demolition') + n('etcCost')
        r['monthInt'] = r['loan'] * n('rate') / 12; r['balance'] = r['invest'] + r['acqTotal'] + r['etcTotal']
        r['totalBuy'] = n('bid') + r['acqTotal'] + r['etcTotal']; r['realInvest'] = r['totalBuy'] - r['loan'] - n('deposit')
        r['grossYield'] = n('rent') * 12 / (n('bid') - n('deposit')) if n('bid') - n('deposit') > 0 else float('nan')
        r['netYield'] = (n('rent') - r['monthInt']) * 12 / r['realInvest'] if r['realInvest'] > 0 else float('nan')
        r['gain'] = n('sale') - r['totalBuy'] if n('sale') else float('nan')
        r['gainRate'] = r['gain'] / r['realInvest'] if r['realInvest'] > 0 and math.isfinite(r['gain']) else float('nan')
        r['after'] = (r['gain'] * (1 - n('taxRate')) if r['gain'] > 0 else r['gain']) if math.isfinite(r['gain']) else float('nan')
        r['afterRate'] = r['after'] / r['realInvest'] if r['realInvest'] > 0 and math.isfinite(r['after']) else float('nan')
        out.append((c, r))
    return out


# ── 데이터 읽기 ──
def load(path):
    if path.lower().endswith('.json'):
        return json.load(open(path, encoding='utf-8')), os.path.dirname(os.path.abspath(path)), None
    html = open(path, encoding='utf-8').read()
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        sys.exit('report-data 블록을 찾지 못했어요. 이 스킬로 만든 보고서 HTML인지 확인하세요.')
    return json.loads(m.group(1).replace('<\\/', '</')), os.path.dirname(os.path.abspath(path)), path


BROKER_Q = {
    '주거': [('expectSale', '예상 매매가'), ('expectRent', '예상 전세 · 월세'), ('investorYield', '투자자들이 찾는 수익률'), ('ownerFloor', '실거주자 매매가 마지노선'),
             ('investorFloor', '투자자 기준 마지노선'), ('pros', '건물의 장점'), ('cons', '건물의 단점'), ('bestLine', '가장 좋은 라인'), ('rank', '주변 비교 · 선호도'),
             ('rankWhy', '선호도 이유'), ('buyerDemand', '매수 수요'), ('tenantDemand', '임차 수요'), ('rentTrend', '임대료 추세'), ('opinion', '투자 의견'), ('etc', '기타')],
    '상업': [('expectDeposit', '예상 보증금'), ('expectRent', '예상 임대료'), ('expectSale', '예상 매매가'), ('mgmtFee', '평당 관리비'), ('tradeYield', '거래 수익률'),
             ('pros', '건물의 장점'), ('cons', '건물의 단점'), ('floorBiz', '층별 입주 업종'), ('bestLine', '가장 좋은 라인'), ('rank', '선호도 순위'), ('rankWhy', '선호도 이유'),
             ('opinion', '투자 의견'), ('priceBasis', '가격과 근거'), ('etc', '기타')],
}


def unmark(s):
    """카드 형광펜 표시(==노랑== ++초록++ ^^하늘^^ !!주황!!)를 뺀 글자 — !!는 짝이 맞을 때만 (보고서 template.html의 plain과 같다)"""
    return re.sub(r'==|\+\+|\^\^', '', re.sub(r'!!(?=\S)(.+?)(?<=\S)!!', r'\1', str(s or '')))


def first_clause(s):
    s = str(s or '').strip()
    return s.split(' · ')[0] if s else ''


def build(S, base_dir, html_path, out, template, with_maps=True):
    M, A, B = S.get('meta', {}), S.get('auction', {}), S.get('building', {})
    field = M.get('kind') != '물건추천'
    T = M.get('type', '')
    commercial = T in ('근린상가', '지식산업센터')
    D = Deck(template)
    maps = capture_maps(html_path, base_dir) if (with_maps and html_path) else {}
    MK, R, SS, AP = S.get('market') or {}, S.get('rights') or {}, S.get('saleStatus') or {}, S.get('appraisal') or {}
    photos = [p for p in (S.get('photos') or []) if p.get('src')] if field else []
    ap_photos = [i for i in (AP.get('images') or []) if i.get('group') != 'doc' and i.get('src')]
    ap_docs = [i for i in (AP.get('images') or []) if i.get('group') == 'doc' and i.get('src')]
    fetched = f' ({M["fetchedAt"]} 조회)' if M.get('fetchedAt') else ''
    site = M.get('auctionSite') or '옥션원'
    avail = Y1 - Y0

    # ── 표지 · 목차 ──
    s = D.slide(L_COVER, '레벨업 스터디')
    for ph in s.placeholders:            # "임장 발표 · 물건"은 제목 둘째 줄 (발표 양식과 같음)
        if ph.placeholder_format.type in (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE):
            p = ph.text_frame.add_paragraph()
            r = p.add_run()
            r.text = ('임장 발표' if field else '물건추천') + (f' · {M["pinLabel"]}' if M.get('pinLabel') else '')
            r.font.size = Pt(22)
    date = M.get('fieldDate') if field and M.get('fieldDate') else M.get('date', '')
    date = re.sub(r'(\d{4})\.(\d{1,2})\.(\d{1,2})', lambda m: f'{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}', date or '')
    who = [x.strip() for x in str(M.get('author', '')).split(',') if x.strip()]
    paras = [[(date, {'pt': 20})]] + [[(', '.join(who[i:i + 2]), {'pt': 20})] for i in range(0, len(who), 2)]
    add_text(s, 6.28, 4.27, 4.3, 1.2, paras, color=WHITE, font='휴먼엑스포', space_after=1, margin=0.02, name='표지 정보')
    if field:
        D.slide(L_TOC)
    D.slide(L_SECTION, '물건 설명')

    # ── 물건 개요 ──
    s = D.body('물건 개요', notes=f'출처: {site} 텍스트(스터디원 붙여넣기).')
    ratio = f' ({round(A["minPrice"] / A["appraisal"] * 100)}%)' if A.get('appraisal') and A.get('minPrice') else ''
    claim = A.get('claimAmount')
    kv = [('사건번호', A.get('caseNo')), ('법원', A.get('court')), ('소재지', A.get('address')), ('물건종별', A.get('category')),
          ('감정가', won(A['appraisal']) + '원' if A.get('appraisal') else ''), ('최저가', won(A['minPrice']) + '원' + ratio if A.get('minPrice') else ''),
          ('매각기일', A.get('saleDate')), ('면적', ' · '.join(x for x in [f'건물 {A["buildingArea"]}' if A.get('buildingArea') else '', f'대지권 {A["landArea"]}' if A.get('landArea') else ''] if x)),
          ('채권자', A.get('creditor')), ('청구금액', won(claim) + '원' if isinstance(claim, (int, float)) else str(claim or ''))]
    kv = [[k, v] for k, v in kv if has(v)]
    left_w = 5.65
    h = add_table(s, X0, Y0, [1.2, left_w - 1.2], None, kv, pt=10.5, first_col_fill=LIGHT)
    rounds = A.get('rounds') or []
    if rounds:
        add_table(s, X0, Y0 + h + 0.15, [0.8, 1.6, 2.15, 1.1], ['회차', '매각기일', '최저매각가격', '결과'],
                  [[r.get('round', ''), r.get('date', ''), won(r.get('price')), r.get('result', '')] for r in rounds], pt=10, num=(2,), center=(0, 3),
                  row_fill=lambda r: YEL_BG if '진행' in r[3] else None)
    rx = X0 + left_w + 0.25
    rw = X1 - rx
    pic = (photos[2] if len(photos) > 2 else (photos[0] if photos else None)) or (ap_photos[0] if ap_photos else None)
    if pic and img_bytes(pic.get('src'), base_dir):
        add_pic(s, img_bytes(pic['src'], base_dir), rx, Y0, rw, 3.25, crop=True)
        add_text(s, rx, Y0 + 3.27, rw, 0.3, [pic.get('caption', '')], pt=10, color=MUTED, margin=0.02)
    if has(A.get('summary')):
        add_text(s, rx, Y0 + 3.75, rw, 1.55, [A['summary']], pt=13, color=DARK, bold=True, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
                 anchor=MSO_ANCHOR.MIDDLE, margin=0.15)

    # ── 입지 ──
    LOC = S.get('location') or {}
    st = LOC.get('stations') or []
    approx = not (LOC.get('map') or {}).get('confirmed')
    s = D.body('물건 분석 · 입지', notes='역 거리: 레벨업 MCP' + fetched + (' · 본건 좌표는 근사값' if approx else '') + (' · ' + CREDITS['location'] if CREDITS.get('location') else ''))
    y = Y0
    if maps.get('location'):
        im = Image.open(io.BytesIO(maps['location']))
        mh = min(3.7, W * im.height / im.width)
        add_pic(s, maps['location'], X0, y, W, mh)
        y += mh + 0.2
    half = (W - 0.3) / 2
    if st:
        add_table(s, X0, y, [half * 0.6, half * 0.4], ['역 · 노선', '거리'], [[f'{x.get("name", "")} ({x.get("line", "")})', x.get('distance', '')] for x in st], pt=10.5)
    pts = lines(LOC.get('points'))
    if pts:
        add_text(s, X0 + half + 0.3 if st else X0, y, half if st else W, Y1 - y, pts, pt=12.5, bullets=True)

    # ── 해당지역 ──
    RG = S.get('region') or {}
    if has(RG.get('issues')) or has(RG.get('notes')) or has(RG.get('reason')):
        s = D.body('해당지역 조사', notes=f'정비사업: {site} 인근개발정보 · 중개사 의견')
        doc = ap_docs[0] if ap_docs else None
        tw = 5.7 if doc else W
        y = Y0
        if has(RG.get('reason')):
            hh = text_h(RG['reason'], tw - 0.3, 13) + 0.3
            add_text(s, X0, y, tw, hh, [RG['reason']], pt=13, color=DARK, bold=True, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)
            y += hh + 0.15
        if has(RG.get('issues')):
            y += add_table(s, X0, y, [1.7, tw - 1.7], ['호재 · 이슈', '내용'], [[i.get('title', ''), i.get('desc', '')] for i in RG['issues']], pt=10.5) + 0.2
        if has(RG.get('notes')):
            add_text(s, X0, y, tw, Y1 - y, lines(RG['notes']), pt=11, bullets=True, space_after=3)
        if doc:
            add_pic(s, img_bytes(doc['src'], base_dir), X0 + tw + 0.25, Y0, W - tw - 0.25, avail - 0.35)
            add_text(s, X0 + tw + 0.25, Y1 - 0.32, W - tw - 0.25, 0.3, [f'감정평가서 {doc.get("caption", "")}'], pt=10, color=MUTED, margin=0.02, align=PP_ALIGN.CENTER)

    # ── 건물 노후도 (빌라 · 근린주택 — building_age.py가 그린 그림) ──
    AG = RG.get('age') if isinstance(RG.get('age'), dict) else None
    if AG and RG.get('ageMap') is not False and AG.get('src') and has(AG.get('bands')):
        tot = AG.get('total') or sum(b.get('n', 0) for b in AG['bands']) or 1
        n_of = lambda pre: sum(b.get('n', 0) for b in AG['bands'] if str(b.get('name', '')).startswith(pre))
        head = f"반경 약 500m 건물 {tot:,}동 중 30년 이상 {n_of('30년') / tot * 100:.0f}% · 20년 이상 {(n_of('30년') + n_of('20~30')) / tot * 100:.0f}%"
        if AG.get('self'):
            head += f" · 본건 {AG['self']}"
        s = D.body('해당지역 – 건물 노후도', notes=(AG.get('basis') or '') + ' 굵은 테두리 · 검은 고리가 본건. 지도 © 국토교통부 브이월드')
        add_text(s, X0, Y0, W, 0.42, [head], pt=13, color=DARK, bold=True, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.1, anchor=MSO_ANCHOR.MIDDLE)
        add_pic(s, img_bytes(AG['src'], base_dir), X0, Y0 + 0.55, W, Y1 - Y0 - 1.05)
        x = X0
        for b in AG['bands']:
            c = str(b.get('color', '#999999')).lstrip('#')
            sq = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, I(x), I(Y1 - 0.33), I(0.16), I(0.16))
            sq.fill.solid(); sq.fill.fore_color.rgb = RGBColor.from_string(c.upper()); sq.line.fill.background()
            label = f"{b.get('name', '')} {b.get('n', 0) / tot * 100:.0f}%"
            lw = min(3.6, 0.15 + em_width(label) * 10.5 / 72)
            add_text(s, x + 0.2, Y1 - 0.42, lw, 0.32, [label], pt=10.5, color=INK, margin=0.02)
            x += 0.2 + lw + 0.1

    # ── 주변 정비구역 (모든 유형 — redev_zones.py가 브이월드 지구단위계획에서 찾아 그린 그림) ──
    ZN = RG.get('zones') if isinstance(RG.get('zones'), dict) else None
    if ZN and RG.get('zoneMap') is not False and ZN.get('src') and has(ZN.get('list')):
        km = f"{(ZN.get('radius') or 2000) / 1000:g}km"
        keep = lambda z: str(z.get('kind', '')).startswith('존치')
        dist = lambda d: '구역 안' if d <= 0 else (f'{max(10, int(d / 10 + 0.5) * 10)}m' if int(d / 10 + 0.5) < 100 else f'{d / 1000:.1f}km')
        act = [z for z in ZN['list'] if not keep(z)]
        n_all = max(ZN.get('total') or 0, len(act))
        if not act:
            head = f'브이월드 자료에서는 반경 {km} 안 정비 관련 구역을 찾지 못했어요 (없다는 뜻은 아니에요)'
        elif (act[0].get('dist') or 0) <= 0:
            head = f"본건 위치가 {act[0].get('name', '')} 안이에요 · 반경 {km} 안 정비 관련 구역 {n_all}곳"
        else:
            head = f"반경 {km} 안 정비 관련 구역 {n_all}곳 · 가장 가까운 곳 {act[0].get('name', '')} {dist(act[0].get('dist', 0))}"
        s = D.body('해당지역 – 정비구역', notes=(ZN.get('basis') or '') + ' 빨간 점이 본건, 회색은 존치관리구역. 지도 © 국토교통부 브이월드')
        add_text(s, X0, Y0, W, 0.42, [head], pt=13, color=DARK, bold=True, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.1, anchor=MSO_ANCHOR.MIDDLE)
        tw = 3.45
        pw = W - tw - 0.2
        ph = min(Y1 - Y0 - 1.0, pw * (ZN.get('h') or 640) / (ZN.get('w') or 988))
        add_pic(s, img_bytes(ZN['src'], base_dir), X0, Y0 + 0.55, pw, ph)
        add_text(s, X0, Y0 + 0.62 + ph, pw, 0.4, ['빨간 점 = 본건 · 보라 = 정비 관련 구역 · 회색 = 존치관리구역(정비 제외). '
                                              '이 자료에 없는 구역도 있어요 — 구역 안인지는 토지이용계획, 진행 단계는 구청에서 확인'], pt=10, color=MUTED, margin=0.02)
        rows = [[str(z.get('no', '')), z.get('name', ''), dist(z.get('dist', 0))] for z in ZN['list'][:12]]
        add_table(s, X0 + pw + 0.2, Y0 + 0.55, [0.42, tw - 1.2, 0.78], ['번호', '구역', '본건에서'], rows, pt=9.5, num=(2,), center=(0,))
        if len(ZN['list']) > 12:
            add_text(s, X0 + pw + 0.2, Y1 - 0.32, tw, 0.3, ['가까운 12곳만 표시 — 나머지는 보고서 참고'], pt=9.5, color=MUTED, margin=0.02)

    # ── 물건 현황 (건축물대장 + 매각물건현황) ──
    bk = [('건물명', B.get('name')), ('용도', ' · '.join(x for x in [B.get('mainUse'), B.get('etcUse')] if x)), ('용도지역', B.get('zoning')), ('사용승인', B.get('useAprDay')),
          ('층수 · 구조', ' · '.join(x for x in [B.get('floorsText'), B.get('structure')] if x)), ('세대', B.get('units')), ('주차', B.get('parking')), ('승강기', B.get('elevator')),
          ('대지 · 연면적', ' · '.join(x for x in [B.get('landArea'), B.get('totalArea')] if x)), ('건폐 · 용적률', ' · '.join(x for x in [B.get('bcRat'), B.get('vlRat')] if x))]
    bk = [(k, v) for k, v in bk if has(v)]
    half = math.ceil(len(bk) / 2)
    brow = [[bk[i][0], bk[i][1]] + (list(bk[i + half]) if i + half < len(bk) else ['', '']) for i in range(half)]
    bw = [1.15, W / 2 - 1.15, 1.15, W / 2 - 1.15]
    items = SS.get('items') or []
    irows = [[i.get('kind', ''), i.get('desc', ''), i.get('area', ''), won(i['price']) if isinstance(i.get('price'), (int, float)) else str(i.get('price') or ''), i.get('note', '')] for i in items]
    iw = [0.6, 5.0, 1.55, 1.45, W - 8.6]
    extra = []
    op = B.get('officialPrice')
    if op:
        extra.append(f'공시가격 {eok(op)} ({B.get("officialPriceYear", "")}년) → 전세 보증보험 상한(공시가 × 126%) {eok(round(op * 1.26))}')
    for x in S.get('extraSections') or []:
        if x.get('src') == 'mcp' and has(x.get('kv')):
            extra += [f'{k}: {v}' for k, v in x['kv']]
    note = SS.get('note')
    hb = sum(row_heights(None, brow, bw, 10.5, 10.5)) if brow else 0
    hi = sum(row_heights(['구분', '내용', '면적', '감정가', '비고'], irows, iw, 10, 10)) if irows else 0
    he = sum(text_h(e, W - 0.4, 11) for e in extra) + 0.15 if extra else 0
    hn = text_h(note, W - 0.3, 11) + 0.3 if has(note) else 0
    pos = lines(SS.get('position'))
    split = hb + hi + he + hn + 0.6 > avail
    s = D.body('물건 현황 · 건축물대장' if split else '물건 현황', notes='건축물대장: 레벨업 MCP' + fetched + f' · 매각물건현황: {site}')
    y = Y0 + (add_table(s, X0, Y0, bw, None, brow, pt=10.5, first_col_fill=LIGHT) + 0.18 if brow else 0)
    if extra:
        add_text(s, X0, y, W, he, extra, pt=11, bullets=True)
        y += he + 0.1
    if split:
        s = D.body('물건 현황 · 매각물건현황', notes=f'출처: {site} 매각물건현황')
        y = Y0
    if irows:
        y += add_table(s, X0, y, iw, ['구분', '내용', '면적', '감정가', '비고'], irows, pt=10, num=(3,), center=(0,)) + 0.15
    if split and pos:
        hp = sum(text_h(p, W - 0.4, 10.5) for p in pos) + 0.1 * len(pos)
        if y + hp + hn < Y1:
            add_text(s, X0, y, W, hp, pos, pt=10.5, bullets=True, color=INK, space_after=2)
            y += hp + 0.1
    if has(note):
        add_text(s, X0, y, W, hn, [note], pt=11, color=RED, fill=RED_BG, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)

    # ── 권리 분석 ──
    tn, rg, chk = R.get('tenants') or [], R.get('registry') or [], lines(R.get('checks'))
    head = ' · '.join(x for x in [f'말소기준권리 {R["baseRight"]}' if R.get('baseRight') else '', f'배당요구종기 {R["claimDeadline"]}' if R.get('claimDeadline') else '',
                                  f'인수 금액 {R["assumeAmount"]}' if R.get('assumeAmount') else ''] if x)
    tw_ = [1.25, 1.2, 2.15, 1.8, 0.75, W - 7.15]
    trows = [[t.get('name', ''), t.get('part', ''), f'{t.get("moveIn", "")} · {t.get("fixed", "")} · {t.get("claim", "")}', t.get('deposit', ''), t.get('opposing', ''), t.get('note', '')] for t in tn]
    rw_ = [0.75, 1.0, 1.6, 2.4, 1.45, W - 8.05, 0.85]
    rrows = [[r.get('no', ''), r.get('date', ''), r.get('kind', ''), r.get('holder', ''), won(r['amount']) if isinstance(r.get('amount'), (int, float)) else str(r.get('amount') or ''), r.get('note', ''), r.get('status', '')] for r in rg]
    ht = sum(row_heights(['임차인'] * 6, trows, tw_, 9.5, 9.5)) if trows else 0
    hr = sum(row_heights(['순위'] * 7, rrows, rw_, 9.5, 9.5)) if rrows else 0
    hc = (sum(text_h(c, W - 0.4, 10.5) for c in chk) + 0.45) if chk else 0
    tnote = lines(R.get('tenantNote'))
    hn2 = (sum(text_h(c, W - 0.4, 10) for c in tnote) + 0.15) if tnote else 0
    one = 0.4 + ht + hr + hc + 0.5 <= avail
    s = D.body('권리 분석' if one else '권리 분석 · 임차인', notes=f'출처: {site} 임차인현황 · 등기부현황. 대항력 판단은 경매 사이트 표기를 그대로 옮긴 것')
    y = Y0
    if head:
        add_text(s, X0, y, W, 0.34, [head], pt=11.5, bold=True, color=DARK, margin=0.02)
        y += 0.42
    if trows:
        y += add_table(s, X0, y, tw_, ['임차인', '점유', '전입 · 확정 · 배당요구', '보증금', '대항력', '비고'], trows, pt=9.5, center=(4,),
                       row_fill=lambda r: RED_BG if '있음' in r[4] else None) + 0.15
    if not one and tnote and y + hn2 < Y1:
        add_text(s, X0, y, W, hn2, tnote, pt=10, bullets=True, color=MUTED, space_after=2)
    if not one:
        s = D.body('권리 분석 · 등기부 · 확인할 것', notes=f'출처: {site} 등기부현황')
        y = Y0
    if rrows:
        y += add_table(s, X0, y, rw_, ['순위', '접수', '권리', '권리자', '금액', '비고', '소멸'], rrows, pt=9.5, num=(4,), center=(6,),
                       row_fill=lambda r: YEL_BG if '말소기준' in r[5] else (RED_BG if '인수' in r[6] else None)) + 0.2
    if chk:
        add_text(s, X0, y, W, min(hc, Y1 - y), [[('확인할 것', {'bold': True, 'color': DARK})]] + chk, pt=10.5, space_after=2)
        for p in list(s.shapes[-1].text_frame.paragraphs)[1:]:
            set_bullet(p)

    # ── 감정평가서 ──
    if ap_photos:
        s = D.body('감정평가서 사진', notes=f'{AP.get("firm", "")} · 가격시점 {AP.get("date", "")} — 감정 당시 사진이라 지금과 다를 수 있어요')
        meta = ' · '.join(x for x in [AP.get('firm'), f'가격시점 {AP["date"]}' if AP.get('date') else ''] if x)
        add_text(s, X0, Y0 - 0.05, W, 0.32, [meta + ' — 감정 당시 사진이라 지금과 다를 수 있어요'], pt=10.5, color=MUTED, margin=0.02)
        photo_grid(s, ap_photos[:6], base_dir, X0, Y0 + 0.32, W, avail - 0.32, cols=3)
    ab = [{'title': x.get('title'), 'lead': x.get('lead'), 'cols': x['table'].get('cols'), 'rows': x['table'].get('rows'), 'num': x['table'].get('num')}
          for x in S.get('extraSections') or [] if x.get('src') == 'appraisal' and has(x.get('table'))]
    if ab:
        stack_blocks(D, '감정평가서 근거', ab, notes='출처: 감정평가서')

    # ── 현장 사진 · 관리 ──
    for i in range(0, len(photos), 4):
        part = photos[i:i + 4]
        s = D.body('현장 사진' + (f' ({i // 4 + 1}/{math.ceil(len(photos) / 4)})' if len(photos) > 4 else ''), notes='단톡방 사진 · 촬영 시각')
        photo_grid(s, part, base_dir, X0, Y0, W, avail, cols=2 if len(part) > 1 else 1)
    MG = (S.get('mgmt') or {}).get('answers') or {}
    if field and any(has(v) for v in MG.values()):
        lab = [('occupy', '점유 · 임대차'), ('unpaid', '미납 관리비'), ('fee', '관리비 수준'), ('vacancy', '공실 · 임대 분위기'), ('parking', '주차'), ('rules', '관리 규약'), ('etc', '기타')]
        rows = [[l, MG[k]] for k, l in lab if has(MG.get(k))]
        door = next((p for p in photos if re.search(r'안내문|현관|우편함', p.get('caption', ''))), None)
        tw = 6.1 if door else W
        if door and sum(row_heights(None, rows, [1.45, tw - 1.45], 11, 11)) <= avail:
            s = D.body('점유 · 관리 확인', notes='현관 안내문 · 관리실 조사')
            add_table(s, X0, Y0, [1.45, tw - 1.45], None, rows, pt=11, first_col_fill=LIGHT)
            add_pic(s, img_bytes(door['src'], base_dir), X0 + tw + 0.25, Y0, W - tw - 0.25, avail - 0.6)
            add_text(s, X0 + tw + 0.25, Y1 - 0.55, W - tw - 0.25, 0.55, [door.get('caption', '')], pt=9.5, color=MUTED, margin=0.02)
        else:
            D.table_pages('점유 · 관리 확인', None, rows, widths=[1.6, W - 1.6], pt=11, first_col_fill=LIGHT, notes='현관 안내문 · 관리실 조사')

    # ── 시세 · 낙찰 분석 ──
    heads = [('rent', '시세 분석 – 임대' if commercial else '시세 분석 – 월세', 'headline'), ('jeonse', '시세 분석 – 전세', 'headlineJeonse'), ('sale', '시세 분석 – 매매', 'headlineSale'),
             ('auction', '시세 분석 – 경매 낙찰', 'headlineAuction')]
    by = {}
    for m in (MK.get('map') or {}).get('markers') or []:
        by.setdefault(m.get('kind') if m.get('kind') in ('rent', 'jeonse', 'sale', 'auction') else 'rent', []).append(m)
    for k, t, hk in heads:
        if not by.get(k):
            continue
        note = ((f'{site} 매각 결과 (스터디원 붙여넣기)' if k == 'auction' else '국토부 실거래 (레벨업 MCP)' + fetched)
                + ' · 핀 위치는 도로명 주소로 계산한 근사 위치일 수 있음')
        if maps.get(k):
            s = D.body(t, notes=note + (' · ' + CREDITS[k] if CREDITS.get(k) else ''))
            add_pic(s, maps[k], X0, Y0, W, avail)
        else:
            rows = [[m.get('label', '') + (f' ({m["sub"]})' if m.get('sub') else ''), unmark(m.get('key', '')),
                     '\n'.join(unmark(x) for x in (m.get('lines') or [])) or m.get('note', '')] for m in by[k]]
            hl = (MK.get('map') or {}).get(hk)
            D.table_pages(t, ['위치 (건물)', '가격', '내용'], rows, widths=[2.2, 1.8, W - 4.0], pt=10.5, notes=note,
                          before=lead_box(unmark(hl)) if has(hl) else None)
    stats = MK.get('stats') or []
    if stats or has(MK.get('summary')):
        s = D.body('시세 요약', notes='숫자 출처는 칸마다 표시')
        n = max(1, len(stats))
        gw = (W - 0.2 * (n - 1)) / n
        for i, st_ in enumerate(stats):
            add_text(s, X0 + i * (gw + 0.2), Y0, gw, 1.45, [[(st_.get('value', ''), {'pt': 21, 'bold': True, 'color': DARK})], [(st_.get('label', ''), {'pt': 10, 'color': MUTED})]],
                     fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, margin=0.1)
        y = Y0 + 1.65
        if has(MK.get('summary')):
            hh = text_h(MK['summary'], W, 13) + 0.1
            add_text(s, X0, y, W, hh, [MK['summary']], pt=13, bold=True, color=DARK, margin=0.04)
            y += hh + 0.15
        for t_ in (MK.get('tables') or []):
            if t_.get('mapDup') or not has(t_.get('rows')):
                continue
            ws = fit_widths(t_['cols'], t_['rows'], W, 10)
            hh = sum(row_heights(t_['cols'], t_['rows'], ws, 10, 10))
            if y + hh + 0.35 > Y1:
                break
            add_text(s, X0, y, W, 0.3, [[(t_.get('title', ''), {'bold': True, 'color': DARK})]] + ([[(t_['note'], {'pt': 9, 'color': MUTED})]] if has(t_.get('note')) else []), pt=11, margin=0.02, space_after=0)
            y += 0.55 if has(t_.get('note')) else 0.32
            y += add_table(s, X0, y, ws, t_['cols'], t_['rows'], pt=10, num=tuple(t_.get('num') or ())) + 0.2
    AU = MK.get('auctions') or {}
    src_note = '출처: ' + (AU.get('source') or '작성자 조사 (경매 사이트)')
    if has(AU.get('summary')):
        sm = AU['summary']
        D.table_pages(AU.get('title') or '인근 낙찰사례', sm.get('cols'), sm.get('rows'), pt=10.5, before=lead_box(AU.get('lead'), 10.5), after=bullet_box(AU.get('bullets'), 10.5),
                      notes=src_note, widths=fit_widths(sm.get('cols'), sm.get('rows'), W, 10.5))
    C = AU.get('cases') or {}
    if has(C.get('rows')):
        gk, sk = C.get('grayKey'), C.get('selfKey')
        D.table_pages(C.get('title') or '인근 낙찰사례 목록', C.get('cols'), C.get('rows'), pt=9, head_pt=9, num=tuple(C.get('num') or ()),
                      row_fill=lambda r: YEL_BG if (sk and sk in ' '.join(r)) else (GRAY_BG if (gk and gk in ' '.join(r)) else None),
                      notes=src_note + (' · 회색 = HUG 자기낙찰' if gk else '') + (f' · 노란색 = {sk}' if sk else ''),
                      after=bullet_box([C['note']], 9.5, MUTED) if has(C.get('note')) else None)
    bas = AU.get('basis') if isinstance(AU.get('basis'), list) else ([AU['basis']] if AU.get('basis') else [])
    groups = []                          # slide 제목이 같은 표끼리 한 쪽에 (제목이 없으면 '낙찰 기준점 · 본건 적용')
    for b in bas:
        if not b.get('cols'):
            continue
        t = b.get('slide') or '낙찰 기준점 · 본건 적용'
        if not groups or groups[-1][0] != t:
            groups.append((t, []))
        groups[-1][1].append(basis_block(b))
    for t, bs in groups:
        stack_blocks(D, t, bs, notes=src_note)

    # ── 부동산 조사 ──
    BR = S.get('brokers') or []
    if field and BR:
        D.slide(L_SECTION, '부동산 조사내용')
        rows = []
        for b in BR:
            br, a = b.get('brief') or {}, b.get('answers') or {}
            rows.append([b.get('name', ''), br.get('sale') or first_clause(a.get('expectSale')) or '-', br.get('rent') or first_clause(a.get('expectRent')) or '-',
                         br.get('comment') or first_clause(a.get('opinion') or a.get('etc')) or '-'])
        D.table_pages('방문 부동산 의견 종합', ['부동산', '예상 매매가', '예상 전세 · 월세', '핵심 코멘트'], rows, widths=[2.0, 1.9, 2.4, W - 6.3], pt=10.5,
                      first_col_fill=LIGHT, notes='중개사 조사 요약', after=bullet_box(S.get('brokerNotes'), 10.5))
        FC = MK.get('field') or []
        if FC:
            D.table_pages('중개사 · 현장 사례', ['종류', '물건', '가격', '출처', '메모'],
                          [[f.get('type', ''), f.get('place', '') + (f' ({f["spec"]})' if has(f.get('spec')) and f.get('spec') != '-' and f['spec'] not in f.get('place', '') else ''), f.get('price', ''), f.get('source', ''), f.get('memo', '')] for f in FC],
                          widths=[0.6, 2.4, 1.9, 1.7, W - 6.6], pt=9.5, center=(0,), notes='중개사가 말한 거래 · 매물 · 직접 중개 사례')
        Q = BROKER_Q['상업' if commercial else '주거']
        for i, b in enumerate(BR, 1):
            a = b.get('answers') or {}
            info = ' · '.join(x for x in [b.get('phone'), b.get('addr'), b.get('attitude'), b.get('field')] if has(x))
            paras = ([info] if info else []) + ([b['note']] if has(b.get('note')) else [])
            rows = [[l, a[k]] for k, l in Q if has(a.get(k))]
            skipped = sum(1 for k, _ in Q if not has(a.get(k)))
            before = None
            if paras:
                hh = sum(text_h(p, W - 0.3, 10) for p in paras) + 0.24
                before = ((lambda sl, y, paras=paras, hh=hh: add_text(sl, X0, y, W, hh, paras, pt=10, color=DARK, fill=LIGHT, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.1, space_after=1)), hh + 0.12)
            D.table_pages(f'부동산 조사 {i}. {b.get("name", "")}', ['항목', '답변'], rows or [['-', '답변 없음']], widths=[1.55, W - 1.55], pt=10, first_col_fill=LIGHT,
                          before=before, notes=(f'답변 없는 질문 {skipped}개는 뺐어요. ' if skipped else '') + '괄호 속 시각은 녹취 근거.')

    # ── 결론 ──
    D.slide(L_SECTION, '결론')
    cases = calc_cases(S)
    if cases:
        F = [('낙찰가', lambda c, r: won(c.get('bid'))), ('감정가 대비', lambda c, r: pct(r['bidRate'])), ('대출 (비율)', lambda c, r: f'{won(r["loan"])} ({pct(c.get("ltv"), 0)})'),
             ('투자금', lambda c, r: won(r['invest'])), ('취득 비용', lambda c, r: won(r['acqTotal'])), ('기타 비용', lambda c, r: won(r['etcTotal'])),
             ('보증금', lambda c, r: won(c.get('deposit'))), ('월세', lambda c, r: won(c.get('rent'))), ('한 달 이자', lambda c, r: won(r['monthInt'])),
             ('잔금', lambda c, r: won(r['balance'])), ('총 매입가', lambda c, r: won(r['totalBuy'])), ('실투자금', lambda c, r: won(r['realInvest'])),
             ('예상 매도가', lambda c, r: won(c.get('sale'))), ('세전 차익', lambda c, r: won(r['gain']) if math.isfinite(r['gain']) else '-'),
             ('세전 수익률', lambda c, r: pct(r['gainRate'])), ('세후 차익', lambda c, r: won(r['after']) if math.isfinite(r['after']) else '-'), ('세후 수익률', lambda c, r: pct(r['afterRate']))]
        anyv = lambda k: any(float(c.get(k) or 0) for c, _ in cases)
        drop = set()
        if not anyv('rent'):
            drop |= {'월세'}
        if not anyv('deposit'):
            drop |= {'보증금'}
        if not anyv('sale'):
            drop |= {'예상 매도가', '세전 차익', '세전 수익률', '세후 차익', '세후 수익률'}
        rows = [[f[0]] + [f[1](c, r) for c, r in cases] for f in F if f[0] not in drop]
        cw = (W - 1.7) / len(cases)
        cn = lines((S.get('calc') or {}).get('notes'))
        D.table_pages('수익률 시뮬레이션', ['항목'] + [c.get('label') or f'Case {i + 1}' for i, (c, _) in enumerate(cases)], rows, widths=[1.7] + [cw] * len(cases),
                      pt=10.5, num=tuple(range(1, len(cases) + 1)), first_col_fill=LIGHT, notes='\n'.join(['계산식은 보고서 · 스터디 엑셀과 같음'] + cn),
                      row_fill=lambda r: YEL_BG if r[0] in ('실투자금', '세전 수익률', '세후 수익률') else None, after=bullet_box(cn, 9.5, MUTED))
    CO = S.get('conclusion') or {}
    s = D.slide(L_CONCL, '물건 결론', notes='결론은 작성자 의견')
    y = Y0
    for lab, en, items, col in [('장점', 'PROS', lines(CO.get('pros')), TEAL), ('단점', 'CONS', lines(CO.get('cons')), MUTED), ('리스크', 'RISK', lines(CO.get('risks')), RED)]:
        add_text(s, X0, y, W, 1.05, [''], fill=WHITE, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE)
        add_text(s, X0 + 0.15, y + 0.12, 1.3, 0.8, [[(lab, {'pt': 18, 'bold': True, 'color': col})], [(en, {'pt': 10, 'color': MUTED})]], anchor=MSO_ANCHOR.MIDDLE, margin=0.02)
        its = items[:5] or ['(작성자 입력)']
        cwid = (W - 1.75) / len(its)
        for j, it in enumerate(its):
            add_text(s, X0 + 1.6 + j * cwid, y + 0.1, cwid - 0.1, 0.85, [it], pt=11.5, color=INK if items else MUTED, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER,
                     fill=LIGHT if items else None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.06)
        y += 1.2
    for j, (lab, key) in enumerate([('결론 I', 'c1'), ('결론 II', 'c2')]):
        add_text(s, X0 + j * (W / 2 + 0.05), 5.0, W / 2 - 0.05, 1.85,
                 [[(lab, {'pt': 14, 'bold': True, 'color': DARK})], [(CO.get(key) or '(작성자 입력)', {'pt': 13, 'color': INK if CO.get(key) else MUTED})]],
                 fill=WHITE, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, margin=0.18, anchor=MSO_ANCHOR.MIDDLE)
    D.prs.save(out)
    return len(D.prs.slides._sldIdLst), sorted(maps)


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    src, out = a[0], a[1]
    tpl = a[a.index('--template') + 1] if '--template' in a else DEFAULT_TEMPLATE
    if not os.path.exists(tpl):
        sys.exit(f'양식 파일이 없어요: {tpl}')
    S, base, html = load(src)
    n, maps = build(S, base, html, out, tpl, with_maps='--no-maps' not in a)
    sys.stdout.reconfigure(encoding='utf-8')
    print(f'완료: {out} · 슬라이드 {n}장 · 지도 캡처 {", ".join(maps) if maps else "없음"}')


if __name__ == '__main__':
    main()
