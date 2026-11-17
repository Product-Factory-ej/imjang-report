#!/usr/bin/env python3
"""슬라이드 아티팩트의 화면 배치 — 화면 치수 · 글자 줄 수 어림 · 조각(높이를 아는 HTML 덩어리) · 쪽 나누기 · 장 모음.

보고서 내용은 모른다. 장에 무엇을 넣을지는 deck_sections.py가 정하고, 여기는 그것이 화면에 들어가는지 재고 넘치면 나눈다.
Slides 아티팩트 규격: 1920×1080, 여백 128px, 아래 쪽번호 줄이 있으면 본문은 y 920까지, 글자 24px 이상.
"""
import html as _html
import math
import re

from slide_data import em_width, lines

# ── 화면 ──
CW, CH, PAD, FOOT_PAD = 1920, 1080, 128, 160
BW = CW - 2 * PAD                                   # 본문 폭 1664
GAP, COLGAP = 24, 32                                # 조각 사이 · 좌우 칸 사이
T_TITLE, T_LEAD, T_BODY, T_TBL = 48, 30, 26, 24     # 글자 크기 — 이 넷과 표지 88px만 쓴다
BODY_TOP = PAD + math.ceil(T_TITLE * 1.15) + GAP    # 제목 아래 본문이 시작하는 y
BODY_H = (CH - FOOT_PAD) - BODY_TOP - 10            # 본문 높이 (조금 남긴다)
FONT_HREF = 'https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap'

DECK_CSS = """body{font-family:'Noto Sans KR',Arial,sans-serif;color:#1F2A30}
section{counter-increment:page;background:#F7FAFA;padding:128px 128px 160px;display:flex;flex-direction:column;gap:24px}
.b::before{content:"";position:absolute;left:0;top:142px;width:88px;height:24px;background:#07ADB5}
.b::after{content:counter(page);position:absolute;right:128px;bottom:64px;font-size:24px;line-height:1;color:#5F6B78}
h2{font-size:48px;font-weight:700;line-height:1.15;color:#14535D}
h3{font-size:30px;font-weight:700;line-height:1.2;color:#14535D}
.foot{position:absolute;left:128px;bottom:64px;width:1100px;font-size:24px;line-height:1;color:#5F6B78}
.cover{background:#0F4C56;justify-content:center;gap:28px}
.div{background:#0F4C56;justify-content:center;gap:20px}
.big{font-size:88px;font-weight:700;line-height:1.15;color:#FFFFFF}
.eyebrow{font-size:30px;font-weight:500;letter-spacing:4px;line-height:1.2;color:#7FE0E5}
.sub{font-size:30px;line-height:1.35;color:#CFE9EB}
.who{font-size:30px;line-height:1.35;color:#FFFFFF}
.dfoot{color:#9CC9CD}
.row{display:flex;gap:32px}
.col{display:flex;flex-direction:column;gap:20px}
.f{flex:1}
.prow{display:flex;gap:24px}
.ph{display:flex;flex-direction:column;gap:8px}
.pic{border-radius:10px}
.cap{font-size:24px;line-height:1.25;color:#5F6B78}
.lead{font-size:30px;font-weight:500;line-height:1.35;color:#14535D;background:#E3F1F2;border-radius:16px;padding:20px 28px}
.warn{font-size:26px;font-weight:500;line-height:1.4;color:#B42318;background:#FDECEC;border-radius:16px;padding:18px 28px}
.info{font-size:24px;line-height:1.35;color:#14535D;background:#E3F1F2;border-radius:16px;padding:16px 24px}
.key{font-size:26px;font-weight:700;line-height:1.3;color:#14535D}
.bl{font-size:26px;line-height:1.4}
.bl li{margin-bottom:8px}
.sm{font-size:24px;color:#5F6B78}
table{font-size:24px;color:#1F2A30}
.h{background:#1A6E7A}
th{color:#FFFFFF}
.r{text-align:right}
.c{text-align:center}
.k{color:#14535D}
.y{background:#FFF4D1}
.rd{background:#FDECEC}
.g{background:#EEF1F4}
.tiles{display:flex;gap:24px}
.tile{flex:1;display:flex;flex-direction:column;gap:8px;background:#E3F1F2;border-radius:16px;padding:24px 28px}
.num{font-size:48px;font-weight:700;line-height:1.2;color:#14535D}
.lg{display:flex;gap:16px;align-items:center}
.sw{width:32px;height:32px;border-radius:6px}
.lt{font-size:26px;line-height:1.2}
.card{flex:1;display:flex;flex-direction:column;gap:14px;background:#FFFFFF;border:2px solid #D5E3E5;border-radius:16px;padding:28px 32px}
.tag{font-size:24px;font-weight:700;letter-spacing:2px;line-height:1.2;color:#0B7F87}
.say{font-size:30px;font-weight:500;line-height:1.4}
.mut{color:#6B7780}
.trow{display:flex;gap:40px;align-items:center;background:#FFFFFF;border:2px solid #D5E3E5;border-radius:16px;padding:28px 40px}
.tno{font-size:48px;font-weight:700;line-height:1;color:#0B7F87}
.tt{font-size:30px;font-weight:700;line-height:1.2;color:#14535D}
"""
ROW_YELLOW, ROW_RED, ROW_GRAY = 'y', 'rd', 'g'       # 표의 줄 배경색 (DECK_CSS의 .y · .rd · .g)
CONTROL_CHARS = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


# ── 글자 ──
def esc(text):
    """HTML 본문에 넣을 글자 — 줄바꿈은 <br>로"""
    text = CONTROL_CHARS.sub('', str(text if text is not None else ''))
    return _html.escape(text, quote=False).replace('\r\n', '\n').replace('\n', '<br>')


def attr(text):
    """HTML 속성값에 넣을 글자 (한 줄로)"""
    return _html.escape(re.sub(r'\s+', ' ', str(text or '')).strip(), quote=True)


def n_lines(text, width_px, px, bold=False):
    """줄 수 어림 — Slides는 빈칸에서만 줄을 바꾸고 칸보다 긴 낱말만 글자에서 끊는다고 보고 넉넉히 센다."""
    room = max(1.0, width_px / px)                   # 한 줄에 들어가는 글자 수(em)
    widen = 1.05 if bold else 1.0
    total = 0
    for paragraph in str(text if text is not None else '').split('\n'):
        rows, used = 1, 0.0
        for word in paragraph.split(' '):
            w = em_width(word) * widen
            add = w if used == 0 else w + 0.3
            if used + add <= room:
                used += add
            elif w <= room:
                rows += 1
                used = w
            else:                                    # 칸보다 긴 낱말: 글자에서 끊긴다
                if used > 0:
                    rows += 1
                rows += int(w // room)
                used = w % room
        total += rows
    return total


# ── 조각 (높이를 아는 HTML 한 덩어리) ──
class Block:
    """나눌 수 없는 조각. keep=True면 다음 조각과 같은 쪽에 둔다(작은 제목 · 설명 상자)."""

    def __init__(self, html, h, keep=False):
        self.html, self.h, self.keep = html, h, keep

    @property
    def height(self):
        return self.h


class Break(Block):
    """여기서 다음 쪽으로 넘긴다."""

    def __init__(self):
        super().__init__('', 0)


class RowBlock:
    """줄 단위로 여러 쪽에 나눠 담을 수 있는 조각 (표 · 글머리표). head_h = 쪽마다 되풀이되는 머리 높이, part_h = 줄마다 높이."""
    head_h, part_h, min_rows = 0, (), 1

    def render(self, a=0, b=None):
        raise NotImplementedError

    def h(self, a=0, b=None):
        return self.head_h + sum(self.part_h[a:b])

    @property
    def height(self):
        return self.h()

    @property
    def html(self):
        return self.render()


def fit_frac(cols, rows, width, px):
    """칸 폭을 글자 양에 비례해 나눈다. 칸마다 가장 긴 낱말(9자까지)은 한 줄에 들어가게 한다."""
    need, floor = [], []
    for j in range(len(rows[0])):
        values = ([cols[j]] if cols else []) + [r[j] for r in rows]
        parts = [p for v in values for p in str(v).split('\n')]
        need.append(min(max(em_width(p) for p in parts), 30) + 1.5)
        floor.append(min(max(em_width(w) for p in parts for w in p.split(' ')) * 1.06, 9) + 1.5)
    total = width / px
    widths = [total * x / sum(need) for x in need]
    if sum(floor) < total:                           # 좁은 칸을 최소 폭까지 넓히고, 그만큼 넉넉한 칸에서 덜어 낸다
        for _ in range(6):
            lack = sum(max(0.0, f - w) for f, w in zip(floor, widths))
            spare = sum(max(0.0, w - f) for f, w in zip(floor, widths))
            if lack < 0.01 or spare <= 0:
                break
            k = min(1.0, lack / spare)
            widths = [f if w < f else w - (w - f) * k for f, w in zip(floor, widths)]
    s = sum(widths)
    return [w / s for w in widths]


class Table(RowBlock):
    """Slides 표: 첫 줄(th)만 굵고, 줄 배경색 · 칸 글자색 · 정렬 · 폭만 쓸 수 있다. cols=None이면 머리줄 없는 표.

    num · center · key = 오른쪽 정렬 · 가운데 정렬 · 강조색으로 쓸 칸 번호, row_cls(줄) → 그 줄의 배경색 클래스.
    """
    min_rows = 2

    def __init__(self, cols, rows, width=BW, widths=None, num=(), center=(), key=(), row_cls=None, px=T_TBL):
        n = max([len(cols or [])] + [len(r) for r in rows])
        cell = lambda v: '' if v is None else str(v)
        self.cols = [cell(c) for c in cols] + [''] * (n - len(cols)) if cols else None
        self.rows = [[cell(c) for c in r] + [''] * (n - len(r)) for r in rows]
        self.cls = [(row_cls(r) if row_cls else None) for r in self.rows]
        self.num, self.center, self.key = set(num), set(center), set(key)
        if widths:
            s = float(sum(widths))
            self.frac = [w / s for w in widths]
        else:
            self.frac = fit_frac(self.cols, self.rows, width, px)
        col_px = [width * f for f in self.frac]
        inner = lambda w: max(px, w - 1.2 * px - 4)
        row_h = lambda r, bold=False: max(n_lines(c, inner(w), px, bold) for c, w in zip(r, col_px)) * px * 1.22 + 0.7 * px + 2
        self.head_h = (row_h(self.cols, True) if self.cols else 0) + 2
        self.part_h = [row_h(r) for r in self.rows]

    def _cell(self, tag, j, text, first):
        cls = ' '.join(x for x, on in (('r', j in self.num), ('c', j in self.center), ('k', j in self.key and tag == 'td')) if on)
        style = f' style="width:{self.frac[j] * 100:.1f}%"' if first else ''      # 칸 폭은 첫 줄에만 적는다
        return f'<{tag}' + (f' class="{cls}"' if cls else '') + style + f'>{esc(text)}</{tag}>'

    def render(self, a=0, b=None):
        out, first = ['<table>'], True
        if self.cols:
            out.append('<tr class="h">' + ''.join(self._cell('th', j, c, True) for j, c in enumerate(self.cols)) + '</tr>')
            first = False
        for r, rc in zip(self.rows[a:b], self.cls[a:b]):
            out.append('<tr' + (f' class="{rc}"' if rc else '') + '>' + ''.join(self._cell('td', j, c, first) for j, c in enumerate(r)) + '</tr>')
            first = False
        out.append('</table>')
        return '\n'.join(out)


class Bullets(RowBlock):
    def __init__(self, items, width=BW, small=False):
        self.items = lines(items)
        self.px = T_TBL if small else T_BODY
        self.cls = 'bl sm' if small else 'bl'
        self.part_h = [n_lines(t, width - 48, self.px) * self.px * 1.4 + 8 for t in self.items]

    def render(self, a=0, b=None):
        return f'<ul class="{self.cls}">' + ''.join(f'<li>{esc(t)}</li>' for t in self.items[a:b]) + '</ul>'


CALLOUT_STYLE = {'lead': (T_LEAD, 1.35, 56, 40), 'warn': (T_BODY, 1.4, 56, 36), 'info': (T_TBL, 1.35, 48, 32)}   # 글자 크기, 줄 간격, 좌우 · 위아래 안쪽 여백


def callout(text, width=BW, cls='lead', keep=False):
    """색 상자 문장 (lead 30px · warn 26px · info 24px)"""
    px, line_h, pad_x, pad_y = CALLOUT_STYLE[cls]
    return Block(f'<p class="{cls}">{esc(text)}</p>', n_lines(text, width - pad_x, px, True) * px * line_h + pad_y, keep)


def subheading(text):
    return Block(f'<h3>{esc(text)}</h3>', n_lines(text, BW, T_LEAD, True) * T_LEAD * 1.2, True)


def caption(text, width=BW, cls='cap', keep=False):
    """작은 설명 글 (cls='key'면 굵은 강조 문장)"""
    px, line_h = (T_BODY, 1.3) if cls == 'key' else (T_TBL, 1.25)
    return Block(f'<p class="{cls}">{esc(text)}</p>', n_lines(text, width, px, cls == 'key') * px * line_h, keep)


def column(blocks, width=None, gap=20):
    """조각들을 세로로 쌓은 칸 한 개. width가 없으면 남은 폭을 채운다."""
    style = f' style="width:{int(width)}px"' if width else ''
    cls = 'col' if width else 'col f'
    html = f'<div class="{cls}"{style}>\n' + '\n'.join(b.html for b in blocks) + '\n</div>'
    return Block(html, sum(b.height for b in blocks) + gap * max(0, len(blocks) - 1))


def row(*columns_html):
    """칸들을 가로로 나란히"""
    return '<div class="row">\n' + '\n'.join(columns_html) + '\n</div>'


def paginate(blocks, budget=BODY_H):
    """조각을 위에서부터 채우고, 넘치면 다음 쪽으로. 표 · 글머리표는 줄 단위로 나눈다(표 머리줄은 쪽마다 반복). → 쪽마다 html 목록"""
    pages, cur, used = [], [], 0.0

    def close():
        nonlocal cur, used
        if cur:
            pages.append(cur)
        cur, used = [], 0.0

    def min_h(b):
        return b.head_h + sum(b.part_h[:b.min_rows]) if isinstance(b, RowBlock) else b.h

    for i, b in enumerate(blocks):
        gap = GAP if cur else 0
        if isinstance(b, Break):
            close()
        elif isinstance(b, RowBlock):
            a, n = 0, len(b.part_h)
            while a < n:
                gap = GAP if cur else 0
                room = budget - used - gap - b.head_h
                k, hh = 0, 0.0
                while a + k < n and hh + b.part_h[a + k] <= room:
                    hh += b.part_h[a + k]
                    k += 1
                if a + k < n and k < b.min_rows:            # 이 쪽에는 못 넣는다
                    if cur:
                        close()
                        continue
                    k = max(k, 1)                           # 한 줄이 한 쪽보다 커도 넣는다
                    hh = sum(b.part_h[a:a + k])
                elif n - (a + k) == 1 and k > b.min_rows:   # 다음 쪽에 한 줄만 남지 않게 한 줄을 같이 넘긴다
                    k -= 1
                    hh = sum(b.part_h[a:a + k])
                cur.append(b.render(a, a + k))
                used += gap + b.head_h + hh
                a += k
                if a < n:
                    close()
        else:
            need, j = b.h, i                                # keep인 조각은 뒤따르는 조각(의 첫 줄들)과 같이 들어갈 때만 이 쪽에
            while not isinstance(blocks[j], RowBlock) and blocks[j].keep and j + 1 < len(blocks):
                j += 1
                need += GAP + min_h(blocks[j])
            if cur and used + gap + need > budget:
                close()
                gap = 0
            cur.append(b.html)
            used += gap + b.h
    close()
    return pages


# ── 덱 (장 모음) ──
class Deck:
    """만들고 있는 장들. add = 한 장, flow = 조각들을 필요한 만큼 여러 장에."""

    def __init__(self, foot):
        self.foot, self.slides, self.ids = foot, [], set()

    def uid(self, sid):
        sid = re.sub(r'[^A-Za-z0-9_-]', '-', sid)[:56] or 's'
        base, k = sid, 2
        while sid in self.ids:
            sid, k = f'{base}-{k}', k + 1
        self.ids.add(sid)
        return sid

    def add(self, sid, title, body, notes='', cls='b'):
        """cls: 'b' 본문 장 · 'cover' 표지 · 'div' 구분 장"""
        sid = self.uid(sid)
        note = CONTROL_CHARS.sub('', str(notes or '')).strip()[:3900]
        dark = cls in ('cover', 'div')
        html = (f'<section id="{sid}" class="{cls}">\n' + (f'<h2>{esc(title)}</h2>\n' if title else '') + body.strip('\n') + '\n'
                + f'<p class="foot{" dfoot" if dark else ""}">{esc(self.foot)}</p>\n'
                + (f'<aside>{_html.escape(note, quote=False)}</aside>\n' if note else '') + '</section>\n')
        self.slides.append((sid, html))
        return sid

    def flow(self, sid, title, blocks, notes=''):
        """조각들(None은 건너뜀)을 쪽 나눠 담는다 — 여러 장이면 제목에 (1/3) 꼴을 붙인다. → 장 수"""
        pages = paginate([b for b in blocks if b is not None])
        for i, page in enumerate(pages):
            self.add(sid if i == 0 else f'{sid}-{i + 1}', title if len(pages) == 1 else f'{title} ({i + 1}/{len(pages)})', '\n'.join(page), notes)
        return len(pages)
