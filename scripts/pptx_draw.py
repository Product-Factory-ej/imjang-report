#!/usr/bin/env python3
"""발표 슬라이드(.pptx)에 그리기 — 글 상자 · 표 · 그림 · 쪽 나누기. 치수는 모두 인치.

보고서 내용은 모른다. 장에 무엇을 넣을지는 pptx_sections.py가 정하고, 여기는 파워포인트 도형으로 그리고 넘치면 다음 쪽으로 넘긴다.
양식은 assets/slides_template.pptx (레벨업 스터디 발표 양식: 표지 · 목차 · 본문 · 섹션 · 결론).
"""
import io, math

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt
from lxml import etree

from slide_content import column_text_widths, photo_caption
from slide_data import em_width, has, img_bytes, lines

EMU = 914400                                        # 1인치
FONT = '맑은 고딕'
TEAL, DARK, LIGHT = RGBColor(0x07, 0xAD, 0xB5), RGBColor(0x1A, 0x6E, 0x7A), RGBColor(0xE6, 0xF2, 0xF3)
INK, MUTED, LINE = RGBColor(0x22, 0x22, 0x22), RGBColor(0x5F, 0x6B, 0x78), RGBColor(0xC9, 0xD6, 0xD8)
RED, RED_BG, GRAY_BG, YEL_BG, WHITE = RGBColor(0xB4, 0x23, 0x18), RGBColor(0xFD, 0xEC, 0xEC), RGBColor(0xEE, 0xF1, 0xF4), RGBColor(0xFF, 0xF4, 0xD1), RGBColor(0xFF, 0xFF, 0xFF)
X0, X1, Y0, Y1 = 0.45, 10.38, 1.12, 6.98            # 본문 영역 (인치) — 위 제목, 아래 저작권 줄 사이
W = X1 - X0
AVAIL = Y1 - Y0                                     # 본문 높이
L_COVER, L_TOC, L_BODY, L_SECTION, L_CONCL = 0, 1, 2, 4, 5      # 양식의 레이아웃 번호
TITLE_PLACEHOLDERS = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE)
NO_STYLE_TABLE = '{2D5ABB26-0587-4C30-8999-92F81FD0307C}'       # 표 스타일 없음 · 눈금 없음 — 색은 칸마다 직접
ROUNDED = MSO_SHAPE.ROUNDED_RECTANGLE


def emu(inches):
    return Emu(int(round(inches * EMU)))


def n_lines(text, width_in, pt):
    room = max(1.0, width_in * 72 / pt)
    return sum(max(1, math.ceil(em_width(p) * 1.05 / room)) for p in str(text).split('\n'))


def text_h(text, width_in, pt, spacing=1.22):
    """글이 차지할 높이 어림 (인치)"""
    return n_lines(text, width_in, pt) * pt * spacing / 72


# ── 도형 · 글자 ──
def style_run(run, pt, bold=False, color=INK, font=FONT, italic=False):
    f = run.font
    f.size, f.bold, f.italic = Pt(pt), bold, italic
    f.color.rgb = color
    f.name = font
    rPr = run._r.get_or_add_rPr()
    latin = rPr.find(qn('a:latin'))
    ea = rPr.find(qn('a:ea'))                        # 한글 글꼴은 따로 적어야 먹는다
    if ea is None:
        ea = etree.Element(qn('a:ea'))
        latin.addnext(ea)
    ea.set('typeface', font)


def set_bullet(paragraph):
    pPr = paragraph._p.get_or_add_pPr()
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
        for text, o in runs:
            r = p.add_run()
            r.text = text
            style_run(r, o.get('pt', pt), o.get('bold', bold), o.get('color', color), font=o.get('font', font))
        if bullets:
            set_bullet(p)


def add_text(slide, x, y, w, h, paras, pt=12, color=INK, bold=False, bullets=False, align=PP_ALIGN.LEFT,
             anchor=MSO_ANCHOR.TOP, fill=None, line=None, shape=None, margin=0.06, name=None, font=FONT, space_after=4):
    """글 상자 (shape을 주면 그 도형 안에). fill · line = 배경색 · 테두리색"""
    if shape:
        sh = slide.shapes.add_shape(shape, emu(x), emu(y), emu(w), emu(h))
        sh.shadow.inherit = False
        if fill is not None:
            sh.fill.solid()
            sh.fill.fore_color.rgb = fill
        else:
            sh.fill.background()
        if line is not None:
            sh.line.color.rgb = line
            sh.line.width = Pt(0.75)
        else:
            sh.line.fill.background()
        if shape == ROUNDED:
            sh.adjustments[0] = 0.08
    else:
        sh = slide.shapes.add_textbox(emu(x), emu(y), emu(w), emu(h))
        if fill is not None:
            sh.fill.solid()
            sh.fill.fore_color.rgb = fill
    if name:
        sh.name = name
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = emu(margin)
    tf.margin_top = tf.margin_bottom = emu(margin * 0.7)
    tf.vertical_anchor = anchor
    tf.auto_size = None
    fill_paras(tf, paras, pt, color, bold, bullets, align, space_after, font)
    return sh


def callout(slide, x, y, w, h, text, pt=13, margin=0.12, bold=True):
    """옅은 청록 상자에 든 강조 문장"""
    return add_text(slide, x, y, w, h, [text], pt=pt, color=DARK, bold=bold, fill=LIGHT, shape=ROUNDED, margin=margin, anchor=MSO_ANCHOR.MIDDLE)


def set_cell(cell, text, pt, bold=False, color=INK, fill=None, align=PP_ALIGN.LEFT, border=LINE):
    cell.margin_left = cell.margin_right = emu(0.05)
    cell.margin_top = cell.margin_bottom = emu(0.025)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf = cell.text_frame
    tf.word_wrap = True
    for i, t in enumerate(str(text if text is not None else '').split('\n')):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = t
        style_run(r, pt, bold, color)
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB', 'a:solidFill', 'a:noFill'):
        for e in tcPr.findall(qn(tag)):
            tcPr.remove(e)
    for tag in ('a:lnL', 'a:lnR', 'a:lnT', 'a:lnB'):
        ln = etree.SubElement(tcPr, qn(tag), w='9525', cap='flat', cmpd='sng', algn='ctr')
        etree.SubElement(etree.SubElement(ln, qn('a:solidFill')), qn('a:srgbClr'), val=str(border))
        etree.SubElement(ln, qn('a:prstDash'), val='solid')
    if fill is not None:
        etree.SubElement(etree.SubElement(tcPr, qn('a:solidFill')), qn('a:srgbClr'), val=str(fill))
    else:
        etree.SubElement(tcPr, qn('a:noFill'))


def row_heights(cols, rows, widths, pt, head_pt):
    """줄마다 높이 (머리줄이 있으면 맨 앞)"""
    hs = [max(text_h(c, w - 0.1, head_pt) for c, w in zip(cols, widths)) + 0.07] if cols else []
    for r in rows:
        hs.append(max(text_h(c, w - 0.1, pt) for c, w in zip(r, widths)) + 0.07)
    return hs


def table_height(cols, rows, widths, pt):
    return sum(row_heights(cols, rows, widths, pt, pt))


def add_table(slide, x, y, widths, cols, rows, pt=10.5, head_pt=None, num=(), center=(), row_fill=None, row_color=None,
              head_fill=DARK, first_col_fill=None, name=None):
    """표를 그리고 실제로 쓴 높이(인치)를 돌려준다. num · center = 오른쪽 · 가운데 정렬할 칸 번호, row_fill(줄) → 그 줄의 배경색."""
    head_pt = head_pt or pt
    hs = row_heights(cols, rows, widths, pt, head_pt)
    n = len(rows) + (1 if cols else 0)
    if n == 0:                                       # 줄이 하나도 없으면 그리지 않는다 (파워포인트는 0줄짜리 표를 만들 수 없다)
        return 0
    shp = slide.shapes.add_table(n, len(widths), emu(x), emu(y), emu(sum(widths)), emu(sum(hs)))
    if name:
        shp.name = name
    tbl = shp.table
    tblPr = tbl._tbl.tblPr
    sid = tblPr.find(qn('a:tableStyleId'))
    if sid is None:
        sid = etree.SubElement(tblPr, qn('a:tableStyleId'))
    sid.text = NO_STYLE_TABLE
    tblPr.set('firstRow', '1' if cols else '0')
    tblPr.set('bandRow', '0')
    for i, w in enumerate(widths):
        tbl.columns[i].width = emu(w)
    ri = 0
    if cols:
        for j, c in enumerate(cols):
            set_cell(tbl.cell(0, j), c, head_pt, True, WHITE, head_fill, PP_ALIGN.CENTER, border=head_fill)
        tbl.rows[0].height = emu(hs[0])
        ri = 1
    for k, r in enumerate(rows):
        fill = row_fill(r) if row_fill else None
        color = row_color(r) if row_color else INK
        for j, c in enumerate(r):
            al = PP_ALIGN.RIGHT if j in num else (PP_ALIGN.CENTER if j in center else PP_ALIGN.LEFT)
            f = fill if fill is not None else (first_col_fill if (j == 0 and first_col_fill is not None) else None)
            set_cell(tbl.cell(ri + k, j), c, pt, bold=(j == 0 and first_col_fill is not None), color=color, fill=f, align=al)
        tbl.rows[ri + k].height = emu(hs[ri + k] if cols else hs[k])
    return sum(hs)


def fit_widths(cols, rows, total, pt, minw=0.55):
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


def fit_widths_unbroken(cols, rows, total, pt, caps=(12, 10, 8, 6)):
    """fit_widths처럼 글자 양에 비례해 나누되, 짧은 칸(사건번호 · 금액 · 날짜)은 줄이 바뀌지 않는 폭을 먼저 준다.

    파워포인트는 칸이 좁으면 숫자 중간에서도 줄을 바꾼다. 칸마다 가장 긴 줄(cap em까지)이 한 줄에 들어가게 좁은 칸을 넓히고,
    그만큼을 넉넉한 칸에서 덜어 낸다. 다 넣을 수 없으면 cap을 낮춰 다시 해 보고, 그래도 안 되면 fit_widths 그대로.
    """
    base = fit_widths(cols, rows, total, pt, minw=0)
    em_inch = 1.05 * pt / 72                          # n_lines가 쓰는 글자 폭과 같은 어림
    longest = []
    for j in range(len(base)):
        values = ([cols[j]] if cols else []) + [r[j] for r in rows]
        longest.append(max(em_width(p) for v in values for p in str(v).split('\n')))
    for cap in caps:
        floor = [min(x, cap) * em_inch + 0.14 for x in longest]     # 칸 안 여백 0.05 × 2 + 조금
        if sum(floor) < total:
            return widen_narrow_columns(base, floor)
    return fit_widths(cols, rows, total, pt)


def widen_narrow_columns(widths, floor):
    """floor보다 좁은 칸을 floor까지 넓히고, 그만큼을 floor보다 넓은 칸에서 남는 폭에 비례해 덜어 낸다 (합은 그대로)"""
    for _ in range(6):
        lack = sum(max(0.0, f - w) for f, w in zip(floor, widths))
        spare = sum(max(0.0, w - f) for f, w in zip(floor, widths))
        if lack < 0.005 or spare <= 0:
            break
        k = min(1.0, lack / spare)
        widths = [f if w < f else w - (w - f) * k for f, w in zip(floor, widths)]
    return widths


# ── 덱 ──
class PptxDeck:
    """양식 파일에서 시작해 장을 붙여 나간다."""

    def __init__(self, template):
        self.prs = Presentation(template)
        self.layouts = self.prs.slide_layouts

    def __len__(self):
        return len(self.prs.slides._sldIdLst)

    def save(self, path):
        self.prs.save(path)

    def slide(self, layout, title=None, notes=None):
        s = self.prs.slides.add_slide(self.layouts[layout])
        if title is not None:
            for ph in s.placeholders:
                if ph.placeholder_format.type in TITLE_PLACEHOLDERS:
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
                chunks.append((cur, h))
                cur, h = [], 0.0
            cur.append(r)
            h += rh
        chunks.append((cur, h))
        n = len(chunks)
        extra = after and (top + (bh if n == 1 else 0) + head_h + chunks[-1][1] + 0.15 + after[1] > bottom)      # 표 아래 글이 마지막 쪽에 안 들어간다
        total = n + (1 if extra else 0)
        slides = []
        for i, (ch, _) in enumerate(chunks):
            s = self.body(title if total == 1 else f'{title} ({i + 1}/{total})', notes)
            y = top
            if i == 0 and before:
                before[0](s, y)
                y += bh
            used = add_table(s, X0, y, widths, cols, ch, pt=pt, head_pt=head_pt, **kw) if ch else 0
            if i == n - 1 and after and not extra:
                after[0](s, y + used + 0.15)
            slides.append(s)
        if extra:
            s = self.body(f'{title} ({total}/{total})', notes)
            after[0](s, top)
            slides.append(s)
        return slides


def lead_box(text, pt=11.5):
    """표 위 설명 상자 (그리는 함수, 높이)"""
    if not has(text):
        return None
    hh = text_h(text, W - 0.3, pt) + 0.26
    return (lambda sl, y: add_text(sl, X0, y, W, hh, [text], pt=pt, color=DARK, fill=LIGHT, shape=ROUNDED, margin=0.12, anchor=MSO_ANCHOR.MIDDLE), hh + 0.15)


def bullet_box(items, pt=11, color=INK):
    """표 아래 글머리표 (그리는 함수, 높이)"""
    items = lines(items)
    if not items:
        return None
    hh = sum(text_h(t, W - 0.35, pt) for t in items) + 0.08 * len(items) + 0.1
    return (lambda sl, y: add_text(sl, X0, y, W, hh, items, pt=pt, bullets=True, color=color, space_after=3), hh)


# ── 작은 덩어리 쌓기 (제목 · 설명 · 표 · 글머리표) ──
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
    text_w = column_text_widths(cols, rows)
    equal = len(cols) <= 6 and all(x <= short for x in text_w)
    return {'title': b.get('title'), 'lead': b.get('lead'), 'cols': cols, 'rows': rows, 'bullets': b.get('bullets'),
            'widths': [W / len(cols)] * len(cols) if equal else None, 'center': tuple(j for j, x in enumerate(text_w) if x <= short)}


def stack_blocks(deck, title, blocks, notes=None):
    """제목 · 설명 · 표 · 글머리표로 된 작은 덩어리를 한 쪽에 차례로 쌓고, 넘치면 다음 쪽으로."""
    blocks = [b for b in blocks if has(b.get('rows'))]
    for b in blocks:
        b['widths'] = b.get('widths') or fit_widths(b.get('cols'), b['rows'], W, b.get('pt', 10.5))
    pages, cur, h = [], [], 0.0
    for b in blocks:
        bh = block_h(b)
        if cur and h + bh > AVAIL:
            pages.append(cur)
            cur, h = [], 0.0
        cur.append(b)
        h += bh
    if cur:
        pages.append(cur)
    for i, pg in enumerate(pages):
        if len(pg) == 1 and block_h(pg[0]) > AVAIL:         # 한 덩어리가 한 쪽보다 크면 표 쪽 나눔으로
            b = pg[0]
            deck.table_pages(b.get('title') or title, b.get('cols'), b['rows'], widths=b['widths'], pt=b.get('pt', 10.5), notes=notes,
                             before=lead_box(b.get('lead'), 11), after=bullet_box(b.get('bullets'), 10.5), num=tuple(b.get('num') or ()), center=tuple(b.get('center') or ()))
            continue
        s = deck.body(title if len(pages) == 1 else f'{title} ({i + 1}/{len(pages)})', notes)
        y = Y0
        for b in pg:
            pt = b.get('pt', 10.5)
            if has(b.get('title')):
                add_text(s, X0, y, W, 0.32, [[(b['title'], {'bold': True, 'color': DARK})]], pt=11.5, margin=0.02)
                y += 0.36
            if has(b.get('lead')):
                hh = text_h(b['lead'], W - 0.3, 11) + 0.26
                add_text(s, X0, y, W, hh, [b['lead']], pt=11, color=DARK, fill=LIGHT, shape=ROUNDED, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)
                y += hh + 0.12
            y += add_table(s, X0, y, b['widths'], b.get('cols'), b['rows'], pt=pt, num=tuple(b.get('num') or ()), center=tuple(b.get('center') or ())) + 0.12
            bl = lines(b.get('bullets'))
            if bl:
                hh = sum(text_h(t, W - 0.35, 10.5) for t in bl) + 0.08 * len(bl) + 0.1
                add_text(s, X0, y, W, hh, bl, pt=10.5, bullets=True, space_after=2)
                y += hh
            y += 0.18


# ── 그림 ──
def image_size(data):
    """그림 바이트 → (가로, 세로) px. 그림이 없거나 못 열면 None"""
    if not data:
        return None
    try:
        return Image.open(io.BytesIO(data)).size
    except Exception:
        return None


def add_pic(slide, data, x, y, w, h, crop=False):
    """crop=False: 상자 안에 비율 유지로 넣고 가운데 정렬 / crop=True: 상자를 꽉 채우고 넘치는 부분은 잘라 냄"""
    im = Image.open(io.BytesIO(data))
    iw, ih = im.size
    if crop:
        pic = slide.shapes.add_picture(io.BytesIO(data), emu(x), emu(y), emu(w), emu(h))
        r_box, r_img = w / h, iw / ih
        if r_img > r_box:
            c = (1 - r_box / r_img) / 2
            pic.crop_left = pic.crop_right = c
        else:
            c = (1 - r_img / r_box) / 2
            pic.crop_top = pic.crop_bottom = c
        return pic
    r = min(w / iw, h / ih)
    pw, ph = iw * r, ih * r
    return slide.shapes.add_picture(io.BytesIO(data), emu(x + (w - pw) / 2), emu(y + (h - ph) / 2), emu(pw), emu(ph))


def photo_grid(slide, items, base_dir, x, y, w, h, cols=2, cap_pt=10):
    """사진 항목들을 바둑판으로 (사진 아래 설명 한 줄)"""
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
        text = photo_caption(it)
        if text:
            add_text(slide, cx, cy + ch + 0.02, cw, cap_h, [text], pt=cap_pt, color=MUTED, margin=0.02)
