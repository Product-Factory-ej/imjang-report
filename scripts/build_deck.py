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
  두 스크립트의 장 구성을 바꿀 때는 같이 바꾼다.
- 슬라이드 아티팩트를 만들 수 없는 환경(Codex 등)에서는 build_slides.py로 .pptx를 만든다 (references/slides.md).

필요: pillow · 지도 캡처는 playwright (없으면 지도 자리에 사례 표)
"""
import argparse, datetime, hashlib, html as _html, io, json, math, os, re, sys

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from slide_data import (BROKER_Q, COMMENT_COLS, COMMENT_FOOT, COMMENT_NOTE, COMMENT_Q, COMMENT_TITLE, CREDITS, calc_cases, capture_maps, em_width, eok,  # noqa: E402
                        first_clause, has, img_bytes, lines, load, load_comment, pct, unmark, won)

# ── 화면 (Slides 아티팩트 규격: 1920×1080, 여백 128px, 아래 쪽번호 줄이 있으면 본문은 y 920까지, 글자 24px 이상) ──
CW, CH, PAD, FOOT_PAD = 1920, 1080, 128, 160
BW = CW - 2 * PAD                                   # 본문 폭 1664
GAP, COLGAP = 24, 32                                # 조각 사이 · 좌우 칸 사이
T_TITLE, T_LEAD, T_BODY, T_TBL = 48, 30, 26, 24     # 글자 크기 — 이 넷과 표지 88px만 쓴다
BODY_TOP = PAD + math.ceil(T_TITLE * 1.15) + GAP    # 제목 아래 본문이 시작하는 y
BODY_H = (CH - FOOT_PAD) - BODY_TOP - 10            # 본문 높이 (조금 남긴다)
FONT_HREF = 'https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap'
URL_OK = re.compile(r'/?_blob/[A-Za-z0-9_\-]+')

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


# ── 글자 ──
def esc(s):
    s = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(s if s is not None else ''))
    return _html.escape(s, quote=False).replace('\r\n', '\n').replace('\n', '<br>')


def attr(s):
    return _html.escape(re.sub(r'\s+', ' ', str(s or '')).strip(), quote=True)


def n_lines(text, width_px, px, bold=False):
    """줄 수 어림 — Slides는 빈칸에서만 줄을 바꾸고 칸보다 긴 낱말만 글자에서 끊는다고 보고 넉넉히 센다."""
    cap = max(1.0, width_px / px)
    k = 1.05 if bold else 1.0
    total = 0
    for para in str(text if text is not None else '').split('\n'):
        rows, cur = 1, 0.0
        for word in para.split(' '):
            w = em_width(word) * k
            add = w if cur == 0 else w + 0.3
            if cur + add <= cap:
                cur += add
            elif w <= cap:
                rows += 1
                cur = w
            else:
                if cur > 0:
                    rows += 1
                rows += int(w // cap)
                cur = w % cap
        total += rows
    return total


# ── 조각 (높이를 아는 HTML 한 덩어리) ──
class Blk:
    """나눌 수 없는 조각. keep=True면 다음 조각과 같은 쪽에 둔다(작은 제목 · 설명 상자)."""

    def __init__(self, html, h, keep=False):
        self.html, self.h, self.keep = html, h, keep


class Break(Blk):
    """여기서 다음 쪽으로 넘긴다."""

    def __init__(self):
        super().__init__('', 0)


class Rows:
    """줄 단위로 여러 쪽에 나눠 담을 수 있는 조각 (표 · 글머리표)."""
    head_h, part_h, min_rows = 0, (), 1

    def render(self, a=0, b=None):
        raise NotImplementedError

    def h(self, a=0, b=None):
        return self.head_h + sum(self.part_h[a:b])

    @property
    def html(self):
        return self.render()


def fit_frac(cols, rows, width, px):
    """칸 폭을 글자 양에 비례해 나눈다. 칸마다 가장 긴 낱말(9자까지)은 한 줄에 들어가게 한다."""
    n = len(rows[0])
    need, floor = [], []
    for j in range(n):
        vals = ([cols[j]] if cols else []) + [r[j] for r in rows]
        parts = [p for v in vals for p in str(v).split('\n')]
        need.append(min(max(em_width(p) for p in parts), 30) + 1.5)
        floor.append(min(max(em_width(w) for p in parts for w in p.split(' ')) * 1.06, 9) + 1.5)
    total = width / px
    ws = [total * x / sum(need) for x in need]
    if sum(floor) < total:
        for _ in range(6):
            lack = sum(max(0.0, f - w) for f, w in zip(floor, ws))
            spare = sum(max(0.0, w - f) for f, w in zip(floor, ws))
            if lack < 0.01 or spare <= 0:
                break
            k = min(1.0, lack / spare)
            ws = [f if w < f else w - (w - f) * k for f, w in zip(floor, ws)]
    s = sum(ws)
    return [w / s for w in ws]


class Table(Rows):
    """Slides 표: 첫 줄(th)만 굵고, 줄 배경색 · 칸 글자색 · 정렬 · 폭만 쓸 수 있다. cols=None이면 머리줄 없는 표."""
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
        colw = [width * f for f in self.frac]
        inner = lambda w: max(px, w - 1.2 * px - 4)
        rh = lambda r, bold=False: max(n_lines(c, inner(w), px, bold) for c, w in zip(r, colw)) * px * 1.22 + 0.7 * px + 2
        self.head_h = (rh(self.cols, True) if self.cols else 0) + 2
        self.part_h = [rh(r) for r in self.rows]

    def _cell(self, tag, j, text, first):
        cls = ' '.join(x for x, on in (('r', j in self.num), ('c', j in self.center), ('k', j in self.key and tag == 'td')) if on)
        st = f' style="width:{self.frac[j] * 100:.1f}%"' if first else ''
        return f'<{tag}' + (f' class="{cls}"' if cls else '') + st + f'>{esc(text)}</{tag}>'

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


class Bullets(Rows):
    def __init__(self, items, width=BW, small=False):
        self.items = lines(items)
        self.px = T_TBL if small else T_BODY
        self.cls = 'bl sm' if small else 'bl'
        self.part_h = [n_lines(t, width - 48, self.px) * self.px * 1.4 + 8 for t in self.items]

    def render(self, a=0, b=None):
        return f'<ul class="{self.cls}">' + ''.join(f'<li>{esc(t)}</li>' for t in self.items[a:b]) + '</ul>'


def box(text, width=BW, cls='lead', keep=False):
    """색 상자 문장 (lead 30px · warn 26px · info 24px)"""
    px, lh, pad_x, pad_y = {'lead': (T_LEAD, 1.35, 56, 40), 'warn': (T_BODY, 1.4, 56, 36), 'info': (T_TBL, 1.35, 48, 32)}[cls]
    return Blk(f'<p class="{cls}">{esc(text)}</p>', n_lines(text, width - pad_x, px, True) * px * lh + pad_y, keep)


def h3(text):
    return Blk(f'<h3>{esc(text)}</h3>', n_lines(text, BW, T_LEAD, True) * T_LEAD * 1.2, True)


def cap(text, width=BW, cls='cap', keep=False):
    px, lh = (T_BODY, 1.3) if cls == 'key' else (T_TBL, 1.25)
    return Blk(f'<p class="{cls}">{esc(text)}</p>', n_lines(text, width, px, cls == 'key') * px * lh, keep)


def col(blocks, width=None, gap=20):
    """세로 칸 한 개 → (html, 높이). width가 없으면 남은 폭을 채운다."""
    parts = [b.html if hasattr(b, 'html') else b[0] for b in blocks]
    hs = [(b.h() if isinstance(b, Rows) else b.h) if hasattr(b, 'html') else b[1] for b in blocks]
    st = f' style="width:{int(width)}px"' if width else ''
    cls = 'col' if width else 'col f'
    return f'<div class="{cls}"{st}>\n' + '\n'.join(parts) + '\n</div>', sum(hs) + gap * max(0, len(hs) - 1)


def row(*cols_html):
    return '<div class="row">\n' + '\n'.join(cols_html) + '\n</div>'


def paginate(blocks, budget=BODY_H):
    """조각을 위에서부터 채우고, 넘치면 다음 쪽으로. 표 · 글머리표는 줄 단위로 나눈다(표 머리줄은 쪽마다 반복)."""
    pages, cur, used = [], [], 0.0

    def close():
        nonlocal cur, used
        if cur:
            pages.append(cur)
        cur, used = [], 0.0

    def min_h(b):
        return b.head_h + sum(b.part_h[:b.min_rows]) if isinstance(b, Rows) else b.h

    for i, b in enumerate(blocks):
        gap = GAP if cur else 0
        if isinstance(b, Break):
            close()
        elif isinstance(b, Rows):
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
            need, j = b.h, i
            while not isinstance(blocks[j], Rows) and blocks[j].keep and j + 1 < len(blocks):
                j += 1
                need += GAP + min_h(blocks[j])
            if cur and used + gap + need > budget:
                close()
                gap = 0
            cur.append(b.html)
            used += gap + b.h
    close()
    return pages


# ── 그림 ──
class Pic:
    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h


def fit_box(pic, max_w, max_h):
    r = min(max_w / pic.w, max_h / pic.h)
    return max(1, int(pic.w * r)), max(1, int(pic.h * r))


class Assets:
    """덱에 들어갈 그림. 파일은 <work>/upload/ 에 쓰고, 올린 주소는 <work>/urls.json 에서 읽는다."""

    def __init__(self, work):
        self.dir = os.path.join(work, 'upload')
        self.urls_path = os.path.join(work, 'urls.json')
        os.makedirs(self.dir, exist_ok=True)
        self.urls, self.bad, self.items = {}, [], {}
        if os.path.exists(self.urls_path):
            try:
                with open(self.urls_path, encoding='utf-8') as f:
                    raw = json.load(f)
            except (ValueError, OSError) as e:
                sys.exit(f'urls.json을 읽지 못했어요: {e}')
            if not isinstance(raw, dict):
                sys.exit('urls.json은 {"파일이름": "/_blob/…"} 꼴이어야 해요')
            for k, v in raw.items():
                if isinstance(v, str) and URL_OK.fullmatch(v.strip()):
                    self.urls[os.path.basename(str(k))] = '/' + v.strip().lstrip('/')
                else:
                    self.bad.append(str(k))

    def add(self, role, data, max_px=1800):
        if not data:
            return None
        name = f'{role}_{hashlib.sha1(data).hexdigest()[:10]}.jpg'
        if name not in self.items:
            try:
                im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
                if im.mode in ('RGBA', 'LA', 'P'):
                    im = im.convert('RGBA')
                    bg = Image.new('RGB', im.size, '#FFFFFF')
                    bg.paste(im, mask=im.split()[-1])
                    im = bg
                im = im.convert('RGB')
            except Exception:                        # 못 여는 그림은 뺀다
                return None
            if max(im.size) > max_px:
                im.thumbnail((max_px, max_px), Image.LANCZOS)
            path = os.path.join(self.dir, name)
            if not os.path.exists(path):
                im.save(path, 'JPEG', quality=86)
            self.items[name] = Pic(name, im.width, im.height)
        return self.items[name]

    def tag(self, pic, w, h, alt, fit='cover', cls='pic'):
        url = self.urls.get(pic.name)
        return ('<img' + (f' src="{url}"' if url else '') + f' alt="{attr(alt)}"' + (f' class="{cls}"' if cls else '')
                + f' style="width:{int(w)}px;height:{int(h)}px;object-fit:{fit}">')

    def prune(self):
        """이번에 쓰지 않은 예전 그림 파일은 지운다 (올릴 목록이 헷갈리지 않게)."""
        for f in os.listdir(self.dir):
            if f not in self.items and re.fullmatch(r'[a-z\-]+_[0-9a-f]{10}\.jpg', f):
                os.remove(os.path.join(self.dir, f))


# ── 덱 ──
class Deck:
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
        sid = self.uid(sid)
        note = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(notes or '')).strip()[:3900]
        dark = cls in ('cover', 'div')
        html = (f'<section id="{sid}" class="{cls}">\n' + (f'<h2>{esc(title)}</h2>\n' if title else '') + body.strip('\n') + '\n'
                + f'<p class="foot{" dfoot" if dark else ""}">{esc(self.foot)}</p>\n'
                + (f'<aside>{_html.escape(note, quote=False)}</aside>\n' if note else '') + '</section>\n')
        self.slides.append((sid, html))
        return sid

    def flow(self, sid, title, blocks, notes=''):
        blocks = [b for b in blocks if b is not None]
        pages = paginate(blocks)
        for i, pg in enumerate(pages):
            self.add(sid if i == 0 else f'{sid}-{i + 1}', title if len(pages) == 1 else f'{title} ({i + 1}/{len(pages)})', '\n'.join(pg), notes)
        return len(pages)


def photo_chunks(pics):
    """사진을 한 장에 한 줄로 — 세로 사진이 많으면 4장, 가로 사진이 많으면 3장씩."""
    out, i = [], 0
    while i < len(pics):
        four = pics[i:i + 4]
        tall = sum(1 for p, _ in four if p.h > p.w * 1.1) * 2 > len(four)
        n = 4 if tall else 3
        if len(pics) - i == 4 and not tall:      # 가로 4장은 2 + 2
            n = 2
        out.append(pics[i:i + n])
        i += n
    return out


def photo_row(AS, part, avail_h, lead_alt):
    """사진 한 줄 (html). part = [(Pic, 설명)]"""
    n = len(part)
    cw = (BW - GAP * (n - 1)) // n
    caps = [c for _, c in part if has(c)]
    cap_n = min(3, max([n_lines(c, cw, T_TBL) for c in caps] or [0]))
    cap_h = cap_n * T_TBL * 1.25 + (8 if cap_n else 0)
    tall = sum(1 for p, _ in part if p.h > p.w * 1.1) * 2 > n
    ih = int(min(avail_h - cap_h, cw * (1.42 if tall else 0.76)))
    cells = []
    for p, c in part:
        if n == 1:
            w, h = fit_box(p, cw, ih)
            tag = AS.tag(p, w, h, c or lead_alt, fit='contain')
        else:
            tag = AS.tag(p, cw, ih, c or lead_alt)
        cells.append(f'<div class="ph" style="width:{cw}px">\n{tag}\n' + (f'<p class="cap">{esc(c)}</p>\n' if has(c) else '') + '</div>')
    return '<div class="prow">\n' + '\n'.join(cells) + '\n</div>'


def dist_txt(d):
    return '구역 안' if d <= 0 else (f'{max(10, int(d / 10 + 0.5) * 10)}m' if int(d / 10 + 0.5) < 100 else f'{d / 1000:.1f}km')


def build(S, base_dir, html_path, work, with_maps=True, comment=None):
    """comment = load_comment()가 돌려준 AI 코멘트 — 있으면 맨 끝에 발표자용 검토 메모 장을 붙인다."""
    M, A, B = S.get('meta') or {}, S.get('auction') or {}, S.get('building') or {}
    field = M.get('kind') != '물건추천'
    T = M.get('type', '')
    commercial = T in ('근린상가', '지식산업센터')
    AS = Assets(work)
    maps = capture_maps(html_path, base_dir) if (with_maps and html_path) else {}
    MK, R, SS, AP = S.get('market') or {}, S.get('rights') or {}, S.get('saleStatus') or {}, S.get('appraisal') or {}
    BR = (S.get('brokers') or []) if field else []
    photos = [p for p in (S.get('photos') or []) if p.get('src')] if field else []
    ap_photos = [i for i in (AP.get('images') or []) if i.get('group') != 'doc' and i.get('src')]
    ap_docs = [i for i in (AP.get('images') or []) if i.get('group') == 'doc' and i.get('src')]
    fetched = f' ({M["fetchedAt"]} 조회)' if M.get('fetchedAt') else ''
    site = M.get('auctionSite') or '옥션원'
    D = Deck(f'Copyrightⓒ {datetime.date.today().year}. (주)원인베스트 All rights reserved.')
    sections = {}
    pic_of = lambda item, role: AS.add(role, img_bytes(item.get('src'), base_dir)) if item else None

    # ── 표지 · 목차 ──
    kind = '임장 발표' if field else '물건추천'
    deck_title = kind + (f' · {M["pinLabel"]}' if M.get('pinLabel') else '')
    date = M.get('fieldDate') if field and M.get('fieldDate') else M.get('date', '')
    date = re.sub(r'(\d{4})\.(\d{1,2})\.(\d{1,2})', lambda m: f'{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}', date or '')
    who = ', '.join(x.strip() for x in str(M.get('author', '')).split(',') if x.strip())
    sub = ' · '.join(str(x) for x in [A.get('caseNo'), A.get('address')] if has(x))
    body = '<p class="eyebrow">레벨업 스터디</p>\n' + f'<h1 class="big">{esc(deck_title)}</h1>\n'
    if sub:
        body += f'<p class="sub">{esc(sub)}</p>\n'
    if date or who:
        body += f'<p class="who">{esc(" · ".join(x for x in [date, who] if x))}</p>\n'
    D.add('cover', None, body, notes='보고서에서 만든 발표 자료예요. 글 · 표는 화면에서 바로 고칠 수 있어요.', cls='cover')
    names = [('물건 설명', '개요 · 입지 · 해당지역 · 현황 · 권리 · 시세')] + ([('부동산 조사내용', '중개사 의견 · 현장 사례')] if BR else []) + [('결론', '수익률 · 물건 결론')]
    no_of = {n: i + 1 for i, (n, _) in enumerate(names)}
    if field:
        rows_ = ''.join(f'<div class="trow"><p class="tno">{i + 1:02d}</p><div class="col f"><p class="tt">{esc(n)}</p><p class="cap">{esc(d)}</p></div></div>\n'
                        for i, (n, d) in enumerate(names))
        D.add('toc', '목차', rows_)

    def divider(sid, name, desc):
        D.add(sid, None, f'<p class="eyebrow">{no_of[name]:02d}</p>\n<h1 class="big">{esc(name)}</h1>\n<p class="sub">{esc(desc)}</p>', cls='div')
        sections[sid] = {'description': f'{name} — {desc}', 'start': sid}

    sections['intro'] = {'description': f'{deck_title} — 표지' + (' · 목차' if field else ''), 'start': 'cover'}
    divider('sec-property', *names[0])

    # ── 물건 개요 ──
    ratio = f' ({round(A["minPrice"] / A["appraisal"] * 100)}%)' if A.get('appraisal') and A.get('minPrice') else ''
    claim = A.get('claimAmount')
    kv = [('사건번호', A.get('caseNo')), ('법원', A.get('court')), ('소재지', A.get('address')), ('물건종별', A.get('category')),
          ('감정가', won(A['appraisal']) + '원' if A.get('appraisal') else ''), ('최저가', won(A['minPrice']) + '원' + ratio if A.get('minPrice') else ''),
          ('매각기일', A.get('saleDate')), ('면적', ' · '.join(x for x in [f'건물 {A["buildingArea"]}' if A.get('buildingArea') else '', f'대지권 {A["landArea"]}' if A.get('landArea') else ''] if x)),
          ('채권자', A.get('creditor')), ('청구금액', won(claim) + '원' if isinstance(claim, (int, float)) else str(claim or ''))]
    kv = [[k, v] for k, v in kv if has(v)]
    rounds = [[r.get('round', ''), r.get('date', ''), won(r.get('price')), r.get('result', '')] for r in (A.get('rounds') or [])]
    rd_tbl = lambda w: Table(['회차', '매각기일', '최저매각가격', '결과'], rounds, width=w, widths=[.14, .28, .34, .24], num=(2,), center=(0, 3),
                             row_cls=lambda r: 'y' if '진행' in r[3] else None)
    note = f'출처: {site} 텍스트(스터디원 붙여넣기).'
    pic_item = (photos[2] if len(photos) > 2 else (photos[0] if photos else None)) or (ap_photos[0] if ap_photos else None)
    pic = pic_of(pic_item, 'photo')
    if pic or has(A.get('summary')):
        LW = 960
        RW = BW - LW - COLGAP
        right, sum_h = [], 0
        if has(A.get('summary')):
            sm = box(A['summary'], RW)
            sum_h = sm.h + 20
        if pic:
            cp = pic_item.get('caption') or ''
            cap_h = 38 if cp else 0
            ph = int(max(220, min(RW * 0.72, BODY_H - cap_h - sum_h - 8)))
            right.append((AS.tag(pic, RW, ph, cp or '물건 사진'), ph))
            if cp:
                right.append(cap(cp, RW))
        if has(A.get('summary')):
            right.append(sm)
        left = [Table(None, kv, width=LW, widths=[.2, .8], key=(0,))] if kv else []
        rest = None
        if rounds:
            t = rd_tbl(LW)
            if (left[0].h() if left else 0) + 20 + t.h() <= BODY_H:
                left.append(t)
            else:
                rest = rd_tbl(BW)
        D.add('overview', '물건 개요', row(col(left, LW)[0], col(right)[0]), note)
        if rest:
            D.flow('overview-rounds', '물건 개요 · 매각 일정', [rest], note)
    elif kv or rounds:
        D.flow('overview', '물건 개요', [Table(None, kv, widths=[.2, .8], key=(0,)) if kv else None, rd_tbl(BW) if rounds else None], note)

    # ── 입지 ──
    LOC = S.get('location') or {}
    st = [[f'{x.get("name", "")} ({x.get("line", "")})', x.get('distance', '')] for x in (LOC.get('stations') or [])]
    pts = lines(LOC.get('points'))
    approx = not (LOC.get('map') or {}).get('confirmed')
    lmap = AS.add('map-location', maps.get('location'))
    note = '역 거리: 레벨업 MCP' + fetched + (' · 본건 좌표는 근사값' if approx else '') + (' · ' + CREDITS['location'] if CREDITS.get('location') else '')
    st_tbl = lambda w: Table(['역 · 노선', '거리'], st, width=w, widths=[.64, .36])
    if lmap:
        w, h = fit_box(lmap, 1000, BODY_H)
        left = [(AS.tag(lmap, w, h, '본건 위치 지도', fit='contain'), h)]
        RW = BW - w - COLGAP
        right = []
        if st and h + 20 + st_tbl(w).h() <= BODY_H:
            left.append(st_tbl(w))
        elif st:
            right.append(st_tbl(RW))
        later = None
        if pts:
            bl = Bullets(pts, RW)
            if sum(x.h() for x in right) + (20 if right else 0) + bl.h() <= BODY_H:
                right.append(bl)
            else:
                later = Bullets(pts)
        D.add('location', '물건 분석 · 입지', row(col(left, w)[0], col(right)[0]) if right else col(left, w)[0], note)
        if later:
            D.flow('location-points', '물건 분석 · 입지 요점', [later], note)
    elif st or pts:
        D.flow('location', '물건 분석 · 입지', [st_tbl(BW) if st else None, Bullets(pts) if pts else None], note)

    # ── 해당지역 ──
    RG = S.get('region') or {}
    if has(RG.get('issues')) or has(RG.get('notes')) or has(RG.get('reason')):
        note = f'정비사업: {site} 인근개발정보 · 중개사 의견'

        def region_blocks(w):
            return [box(RG['reason'], w) if has(RG.get('reason')) else None,
                    Table(['호재 · 이슈', '내용'], [[i.get('title', ''), i.get('desc', '')] for i in RG['issues']], width=w, widths=[.24, .76]) if has(RG.get('issues')) else None,
                    Bullets(RG['notes'], w) if has(RG.get('notes')) else None]

        doc = pic_of(ap_docs[0], 'doc') if ap_docs else None
        done = False
        if doc:
            LW = 1040
            RW = BW - LW - COLGAP
            bl = [b for b in region_blocks(LW) if b is not None]
            left_html, left_h = col(bl, LW)
            if left_h <= BODY_H:
                w, h = fit_box(doc, RW, BODY_H - 42)
                dcap = f'감정평가서 {ap_docs[0].get("caption", "")}'.strip()
                D.add('region', '해당지역 조사', row(left_html, col([(AS.tag(doc, w, h, dcap, fit='contain'), h), cap(dcap, RW)])[0]), note)
                done = True
        if not done:
            D.flow('region', '해당지역 조사', region_blocks(BW), note)
            if doc:
                dcap = f'감정평가서 {ap_docs[0].get("caption", "")}'.strip()
                w, h = fit_box(doc, BW, BODY_H - 42)
                D.add('region-doc', '해당지역 조사 · 감정평가서 자료', AS.tag(doc, w, h, dcap, fit='contain') + f'\n<p class="cap">{esc(dcap)}</p>', note)

    # ── 건물 노후도 (빌라 · 근린주택 — 보고서 빌드가 그린 그림) ──
    AG = RG.get('age') if isinstance(RG.get('age'), dict) else None
    if AG and RG.get('ageMap') is not False and AG.get('src') and has(AG.get('bands')):
        ap_ = AS.add('age', img_bytes(AG['src'], base_dir))
        if ap_:
            tot = AG.get('total') or sum(b.get('n', 0) for b in AG['bands']) or 1
            n_of = lambda pre: sum(b.get('n', 0) for b in AG['bands'] if str(b.get('name', '')).startswith(pre))
            head = f"반경 약 500m 건물 {tot:,}동 중 30년 이상 {n_of('30년') / tot * 100:.0f}% · 20년 이상 {(n_of('30년') + n_of('20~30')) / tot * 100:.0f}%"
            if AG.get('self'):
                head += f" · 본건 {AG['self']}"
            w, h = fit_box(ap_, 1040, BODY_H)
            RW = BW - w - COLGAP
            right = [box(head, RW)]
            for b in AG['bands']:
                c = str(b.get('color', '#999999'))
                c = c if re.fullmatch(r'#[0-9a-fA-F]{6}', c) else '#999999'
                right.append((f'<div class="lg"><div class="sw" style="background:{c}"></div><p class="lt">{esc(b.get("name", ""))} {b.get("n", 0) / tot * 100:.0f}%</p></div>', 34))
            right.append(cap('굵은 테두리 · 검은 고리가 본건', RW))
            D.add('age', '해당지역 – 건물 노후도', row((AS.tag(ap_, w, h, '건물 노후도 지도', fit='contain')), col(right)[0]),
                  (AG.get('basis') or '') + ' 굵은 테두리 · 검은 고리가 본건. 지도 © 국토교통부 브이월드')

    # ── 주변 정비구역 (모든 유형 — 보고서 빌드가 브이월드 자료로 그린 그림) ──
    ZN = RG.get('zones') if isinstance(RG.get('zones'), dict) else None
    if ZN and RG.get('zoneMap') is not False and ZN.get('src') and has(ZN.get('list')):
        zp = AS.add('zones', img_bytes(ZN['src'], base_dir))
        if zp:
            km = f"{(ZN.get('radius') or 2000) / 1000:g}km"
            keep = lambda z: str(z.get('kind', '')).startswith('존치')
            act = [z for z in ZN['list'] if not keep(z)]
            n_all = max(ZN.get('total') or 0, len(act))
            if not act:
                head = f'브이월드 자료에서는 반경 {km} 안 정비 관련 구역을 찾지 못했어요 (없다는 뜻은 아니에요)'
            elif (act[0].get('dist') or 0) <= 0:
                head = f"본건 위치가 {act[0].get('name', '')} 안이에요 · 반경 {km} 안 정비 관련 구역 {n_all}곳"
            else:
                head = f"반경 {km} 안 정비 관련 구역 {n_all}곳 · 가장 가까운 곳 {act[0].get('name', '')} {dist_txt(act[0].get('dist', 0))}"
            hd = box(head)
            rem = BODY_H - hd.h - GAP
            w, h = fit_box(zp, 1000, rem)
            TW = BW - w - COLGAP
            zrows = [[str(z.get('no', '')), z.get('name', ''), dist_txt(z.get('dist', 0))] for z in ZN['list']]
            legend = '빨간 점 = 본건 · 보라 = 정비 관련 구역 · 회색 = 존치관리구역(정비 제외)'
            k = len(zrows)
            while k > 1:
                more = f' · 가까운 {k}곳만 표시' if k < len(zrows) else ''
                cp = cap(legend + more, TW)
                if Table(['번호', '구역', '본건에서'], zrows[:k], width=TW, widths=[.14, .6, .26], num=(2,), center=(0,)).h() + 20 + cp.h <= rem:
                    break
                k -= 1
            more = f' · 가까운 {k}곳만 표시' if k < len(zrows) else ''
            right = [Table(['번호', '구역', '본건에서'], zrows[:k], width=TW, widths=[.14, .6, .26], num=(2,), center=(0,)), cap(legend + more, TW)]
            D.add('zones', '해당지역 – 정비구역', hd.html + '\n' + row(AS.tag(zp, w, h, '주변 정비구역 지도', fit='contain'), col(right)[0]),
                  (ZN.get('basis') or '이 자료에 없는 구역도 있어요 — 구역 안인지는 토지이용계획, 진행 단계는 구청에서 확인.') + ' 빨간 점이 본건, 회색은 존치관리구역. 지도 © 국토교통부 브이월드')

    # ── 물건 현황 (건축물대장 + 매각물건현황) ──
    bk = [('건물명', B.get('name')), ('용도', ' · '.join(x for x in [B.get('mainUse'), B.get('etcUse')] if x)), ('용도지역', B.get('zoning')), ('사용승인', B.get('useAprDay')),
          ('층수 · 구조', ' · '.join(x for x in [B.get('floorsText'), B.get('structure')] if x)), ('세대', B.get('units')), ('주차', B.get('parking')), ('승강기', B.get('elevator')),
          ('대지 · 연면적', ' · '.join(x for x in [B.get('landArea'), B.get('totalArea')] if x)), ('건폐 · 용적률', ' · '.join(x for x in [B.get('bcRat'), B.get('vlRat')] if x))]
    bk = [(k, v) for k, v in bk if has(v)]
    half = math.ceil(len(bk) / 2)
    brow = [[bk[i][0], bk[i][1]] + (list(bk[i + half]) if i + half < len(bk) else ['', '']) for i in range(half)]
    irows = [[i.get('kind', ''), i.get('desc', ''), i.get('area', ''), won(i['price']) if isinstance(i.get('price'), (int, float)) else str(i.get('price') or ''), i.get('note', '')]
             for i in (SS.get('items') or [])]
    extra = []
    op = B.get('officialPrice')
    if op:
        extra.append(f'공시가격 {eok(op)} ({B.get("officialPriceYear", "")}년) → 전세 보증보험 상한(공시가 × 126%) {eok(round(op * 1.26))}')
    for x in S.get('extraSections') or []:
        if x.get('src') == 'mcp' and has(x.get('kv')):
            extra += [f'{k}: {v}' for k, v in x['kv']]
    blocks = [Table(None, brow, widths=[.14, .36, .14, .36], key=(0, 2)) if brow else None,
              Bullets(extra) if extra else None,
              Table(['구분', '내용', '면적', '감정가', '비고'], irows, num=(3,), center=(0,)) if irows else None,
              Bullets(SS.get('position'), small=True) if has(SS.get('position')) else None,
              box(SS['note'], cls='warn') if has(SS.get('note')) else None]
    if any(b is not None for b in blocks):
        D.flow('status', '물건 현황', blocks, '건축물대장: 레벨업 MCP' + fetched + f' · 매각물건현황: {site}')

    # ── 권리 분석 ──
    tn, rg, chk = R.get('tenants') or [], R.get('registry') or [], lines(R.get('checks'))
    head = ' · '.join(x for x in [f'말소기준권리 {R["baseRight"]}' if R.get('baseRight') else '', f'배당요구종기 {R["claimDeadline"]}' if R.get('claimDeadline') else '',
                                  f'인수 금액 {R["assumeAmount"]}' if R.get('assumeAmount') else ''] if x)
    trows = [[t.get('name', ''), t.get('part', ''), f'{t.get("moveIn", "")} · {t.get("fixed", "")} · {t.get("claim", "")}', t.get('deposit', ''), t.get('opposing', ''), t.get('note', '')] for t in tn]
    rrows = [[r.get('no', ''), r.get('date', ''), r.get('kind', ''), r.get('holder', ''), won(r['amount']) if isinstance(r.get('amount'), (int, float)) else str(r.get('amount') or ''), r.get('note', ''), r.get('status', '')] for r in rg]
    blocks = [cap(head, cls='key', keep=True) if head else None,
              Table(['임차인', '점유', '전입 · 확정 · 배당요구', '보증금', '대항력', '비고'], trows, center=(4,), row_cls=lambda r: 'rd' if '있음' in r[4] else None) if trows else None,
              Bullets(R.get('tenantNote'), small=True) if has(R.get('tenantNote')) else None,
              Table(['순위', '접수', '권리', '권리자', '금액', '비고', '소멸'], rrows, num=(4,), center=(0, 6),
                    row_cls=lambda r: 'y' if '말소기준' in r[5] else ('rd' if '인수' in r[6] else None)) if rrows else None,
              h3('확인할 것') if chk else None, Bullets(chk) if chk else None]
    if any(b is not None for b in blocks):
        D.flow('rights', '권리 분석', blocks, f'출처: {site} 임차인현황 · 등기부현황. 대항력 판단은 경매 사이트 표기를 그대로 옮긴 것. 노란 줄 = 말소기준권리, 붉은 줄 = 대항력 있음 · 인수')

    # ── 감정평가서 ──
    def photo_slides(sid, title, items, role, notes, lead_text=None):
        pics = [(p, ' · '.join(x for x in [it.get('caption'), it.get('memo')] if has(x))) for it in items for p in [pic_of(it, role)] if p]
        chunks = photo_chunks(pics)
        for i, part in enumerate(chunks):
            lead_b = cap(lead_text) if lead_text else None
            avail = BODY_H - (lead_b.h + GAP if lead_b else 0)
            D.add(sid if i == 0 else f'{sid}-{i + 1}', title + (f' ({i + 1}/{len(chunks)})' if len(chunks) > 1 else ''),
                  (lead_b.html + '\n' if lead_b else '') + photo_row(AS, part, avail, title), notes)

    if ap_photos:
        meta = ' · '.join(x for x in [AP.get('firm'), f'가격시점 {AP["date"]}' if AP.get('date') else ''] if x)
        photo_slides('appraisal-photos', '감정평가서 사진', ap_photos[:8], 'apr',
                     f'{AP.get("firm", "")} · 가격시점 {AP.get("date", "")} — 감정 당시 사진이라 지금과 다를 수 있어요',
                     (meta + ' — ' if meta else '') + '감정 당시 사진이라 지금과 다를 수 있어요')
    ab = []
    for x in S.get('extraSections') or []:
        if x.get('src') == 'appraisal' and has(x.get('table')) and has(x['table'].get('rows')):
            ab += [h3(x['title']) if has(x.get('title')) else None, box(x['lead'], cls='info', keep=True) if has(x.get('lead')) else None,
                   Table(x['table'].get('cols'), x['table']['rows'], num=tuple(x['table'].get('num') or ()))]
    if ab:
        D.flow('appraisal-basis', '감정평가서 근거', ab, '출처: 감정평가서')

    # ── 현장 사진 · 관리 ──
    if photos:
        photo_slides('photos', '현장 사진', photos, 'photo', '단톡방 사진 · 촬영 시각')
    MG = (S.get('mgmt') or {}).get('answers') or {}
    if field and any(has(v) for v in MG.values()):
        lab = [('occupy', '점유 · 임대차'), ('unpaid', '미납 관리비'), ('fee', '관리비 수준'), ('vacancy', '공실 · 임대 분위기'), ('parking', '주차'), ('rules', '관리 규약'), ('etc', '기타')]
        mrows = [[l, MG[k]] for k, l in lab if has(MG.get(k))]
        door_item = next((p for p in photos if re.search(r'안내문|현관|우편함', p.get('caption', ''))), None)
        door = pic_of(door_item, 'photo')
        LW = 1080
        t = Table(None, mrows, width=LW, widths=[.22, .78], key=(0,))
        if door and t.h() <= BODY_H:
            RW = BW - LW - COLGAP
            dc = door_item.get('caption', '')
            ch_ = cap(dc, RW) if dc else None
            w, h = fit_box(door, RW, BODY_H - (ch_.h + 20 if ch_ else 0))
            D.add('mgmt', '점유 · 관리 확인', row(col([t], LW)[0], col([(AS.tag(door, w, h, dc or '현관 안내문', fit='contain'), h)] + ([ch_] if ch_ else []))[0]), '현관 안내문 · 관리실 조사')
        else:
            D.flow('mgmt', '점유 · 관리 확인', [Table(None, mrows, widths=[.18, .82], key=(0,))], '현관 안내문 · 관리실 조사')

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
        hl = unmark((MK.get('map') or {}).get(hk))
        name = lambda m: m.get('label', '') + (f' ({m["sub"]})' if m.get('sub') else '')
        mp = AS.add(f'map-{k}', maps.get(k))
        if mp:
            w, h = fit_box(mp, 1120, BODY_H)
            RW = BW - w - COLGAP
            right = [box(hl, RW)] if has(hl) else []
            used = sum(b.h for b in right) + (20 if right else 0)
            prow = [[name(m), unmark(m.get('key', '')) or first_clause(m.get('note'))] for m in by[k]]
            n = len(prow)
            while n > 0:
                more = cap(f'외 {len(prow) - n}곳은 지도 참고', RW) if n < len(prow) else None
                if used + Table(['위치 (건물)', '가격'], prow[:n], width=RW, widths=[.5, .5]).h() + (20 + more.h if more else 0) <= BODY_H:
                    break
                n -= 1
            if n:
                right.append(Table(['위치 (건물)', '가격'], prow[:n], width=RW, widths=[.5, .5]))
                if n < len(prow):
                    right.append(cap(f'외 {len(prow) - n}곳은 지도 참고', RW))
            D.add(f'market-{k}', t, row(AS.tag(mp, w, h, t + ' 지도', fit='contain'), col(right)[0]) if right else AS.tag(mp, w, h, t + ' 지도', fit='contain'),
                  note + (' · ' + CREDITS[k] if CREDITS.get(k) else ''))
        else:
            mrows = [[name(m), unmark(m.get('key', '')), '\n'.join(unmark(x) for x in (m.get('lines') or [])) or m.get('note', '')] for m in by[k]]
            if any(has(r[1]) for r in mrows):
                tb = Table(['위치 (건물)', '가격', '내용'], mrows, widths=[.24, .2, .56])
            else:
                tb = Table(['위치 (건물)', '내용'], [[r[0], r[2]] for r in mrows], widths=[.3, .7])
            D.flow(f'market-{k}', t, [box(hl) if has(hl) else None, tb], note)
    stats = [s_ for s_ in (MK.get('stats') or []) if has(s_.get('value')) or has(s_.get('label'))]
    tables = [t_ for t_ in (MK.get('tables') or []) if not t_.get('mapDup') and has(t_.get('rows'))]
    if stats or has(MK.get('summary')) or tables:
        blocks = []
        one_line = lambda per: all(n_lines(s_.get('value', ''), (BW - GAP * (per - 1)) / per - 56, 48, True) == 1 for s_ in stats)
        per = next((p_ for p_ in (len(stats), math.ceil(len(stats) / 2)) if 1 <= p_ <= 4 and one_line(p_)), min(len(stats), 2) or 1)
        for i in range(0, len(stats), per or 1):
            part = stats[i:i + per]
            tw = (BW - GAP * (len(part) - 1)) / len(part) - 56
            hh = max(n_lines(s_.get('value', ''), tw, 48, True) * 48 * 1.2 + 8 + n_lines(s_.get('label', ''), tw, T_TBL) * T_TBL * 1.25 for s_ in part) + 48
            blocks.append(Blk('<div class="tiles">\n' + '\n'.join(f'<div class="tile"><p class="num">{esc(s_.get("value", ""))}</p><p class="cap">{esc(s_.get("label", ""))}</p></div>'
                                                                  for s_ in part) + '\n</div>', hh))
        if has(MK.get('summary')):
            blocks.append(box(MK['summary']))
        for t_ in tables:
            blocks += [h3(t_['title']) if has(t_.get('title')) else None, cap(t_['note'], keep=True) if has(t_.get('note')) else None,
                       Table(t_.get('cols'), t_['rows'], num=tuple(t_.get('num') or ()))]
        D.flow('market', '시세 요약', blocks, '숫자 출처는 칸마다 표시')
    AU = MK.get('auctions') or {}
    src_note = '출처: ' + (AU.get('source') or '작성자 조사 (경매 사이트)')
    if has(AU.get('summary')) and has(AU['summary'].get('rows')):
        sm_ = AU['summary']
        D.flow('auctions', AU.get('title') or '인근 낙찰사례', [box(AU['lead'], cls='info', keep=True) if has(AU.get('lead')) else None, Table(sm_.get('cols'), sm_['rows']),
                                                              Bullets(AU['bullets']) if has(AU.get('bullets')) else None], src_note)
    C = AU.get('cases') or {}
    if has(C.get('rows')):
        gk, sk = C.get('grayKey'), C.get('selfKey')
        D.flow('auction-cases', C.get('title') or '인근 낙찰사례 목록',
               [Table(C.get('cols'), C['rows'], num=tuple(C.get('num') or ()), row_cls=lambda r: 'y' if (sk and sk in ' '.join(r)) else ('g' if (gk and gk in ' '.join(r)) else None)),
                Bullets([C['note']], small=True) if has(C.get('note')) else None],
               src_note + (' · 회색 = HUG 자기낙찰' if gk else '') + (f' · 노란색 = {sk}' if sk else ''))
    bas = AU.get('basis') if isinstance(AU.get('basis'), list) else ([AU['basis']] if AU.get('basis') else [])
    groups = []                          # slide 제목이 같은 표끼리 한 묶음 (제목이 없으면 '낙찰 기준점 · 본건 적용')
    for b in bas:
        if not b.get('cols') or not has(b.get('rows')):
            continue
        t = b.get('slide') or '낙찰 기준점 · 본건 적용'
        if not groups or groups[-1][0] != t:
            groups.append((t, []))
        short = [j for j, c in enumerate(b['cols']) if max(em_width(p) for v in [c] + [r[j] if j < len(r) else '' for r in b['rows']] for p in str(v).split('\n')) <= 18]
        groups[-1][1].extend([h3(b['title']) if has(b.get('title')) else None, box(b['lead'], cls='info', keep=True) if has(b.get('lead')) else None,
                              Table(b['cols'], b['rows'], center=tuple(short)), Bullets(b['bullets']) if has(b.get('bullets')) else None])
    for gi, (t, bs) in enumerate(groups):
        D.flow(f'auction-basis-{gi + 1}', t, bs, src_note)

    # ── 부동산 조사 ──
    if BR:
        divider('sec-brokers', *names[1])
        rows_ = []
        for b in BR:
            br, a = b.get('brief') or {}, b.get('answers') or {}
            rows_.append([b.get('name', ''), br.get('sale') or first_clause(a.get('expectSale')) or '-', br.get('rent') or first_clause(a.get('expectRent')) or '-',
                          br.get('comment') or first_clause(a.get('opinion') or a.get('etc')) or '-'])
        D.flow('brokers', '방문 부동산 의견 종합', [Table(['부동산', '예상 매매가', '예상 전세 · 월세', '핵심 코멘트'], rows_, widths=[.2, .19, .24, .37], key=(0,)),
                                             Bullets(S['brokerNotes']) if has(S.get('brokerNotes')) else None], '중개사 조사 요약')
        FC = MK.get('field') or []
        if FC:
            D.flow('field-cases', '중개사 · 현장 사례',
                   [Table(['종류', '물건', '가격', '출처', '메모'],
                          [[f.get('type', ''), f.get('place', '') + (f' ({f["spec"]})' if has(f.get('spec')) and f.get('spec') != '-' and f['spec'] not in f.get('place', '') else ''),
                            f.get('price', ''), f.get('source', ''), f.get('memo', '')] for f in FC], center=(0,))], '중개사가 말한 거래 · 매물 · 직접 중개 사례')
        Q = BROKER_Q['상업' if commercial else '주거']
        for i, b in enumerate(BR, 1):
            a = b.get('answers') or {}
            info = ' · '.join(str(x) for x in [b.get('phone'), b.get('addr'), b.get('attitude'), b.get('field')] if has(x))
            paras = ([info] if info else []) + ([b['note']] if has(b.get('note')) else [])
            qrows = [[l, a[k]] for k, l in Q if has(a.get(k))]
            skipped = sum(1 for k, _ in Q if not has(a.get(k)))
            D.flow(f'broker-{i}', f'부동산 조사 {i}. {b.get("name", "")}',
                   [box('\n'.join(paras), cls='info', keep=True) if paras else None, Table(['항목', '답변'], qrows or [['-', '답변 없음']], widths=[.2, .8], key=(0,))],
                   (f'답변 없는 질문 {skipped}개는 뺐어요. ' if skipped else '') + '괄호 속 시각은 녹취 근거.')

    # ── 결론 ──
    divider('sec-conclusion', *names[-1])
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
        crows = [[f[0]] + [f[1](c, r) for c, r in cases] for f in F if f[0] not in drop]
        ccols = ['항목'] + [c.get('label') or f'Case {i + 1}' for i, (c, _) in enumerate(cases)]
        cn = lines((S.get('calc') or {}).get('notes'))
        hi = lambda r: 'y' if r[0] in ('실투자금', '세전 수익률', '세후 수익률') else None
        nc = len(cases)
        cnote = '\n'.join(['계산식은 보고서 · 스터디 엑셀과 같음. 노란 줄 = 실투자금 · 수익률'] + cn)
        full = Table(ccols, crows, widths=[.22] + [.78 / nc] * nc, num=tuple(range(1, nc + 1)), key=(0,), row_cls=hi)
        notes_b = Bullets(cn, small=True) if cn else None
        HW = (BW - COLGAP) // 2
        k = next((i for i, r in enumerate(crows) if r[0] == '예상 매도가'), math.ceil(len(crows) / 2))   # 매입 쪽 | 매도 · 수익률 쪽
        mk = lambda rs, w, kw: Table(ccols, rs, width=w, widths=[kw] + [(1 - kw) / nc] * nc, num=tuple(range(1, nc + 1)), key=(0,), row_cls=hi)
        if full.h() + (GAP + notes_b.h() if notes_b else 0) <= BODY_H:
            D.flow('calc', '수익률 시뮬레이션', [full, notes_b], cnote)
        elif nc <= 2 and max(mk(crows[:k], HW, .3).h(), mk(crows[k:], HW, .3).h()) <= BODY_H:      # 좌우 두 표로 한 장에
            right = [mk(crows[k:], HW, .3)]
            nb = Bullets(cn, HW, small=True) if cn else None
            if nb and right[0].h() + 20 + nb.h() <= BODY_H:
                right.append(nb)
                nb = None
            D.add('calc', '수익률 시뮬레이션', row(col([mk(crows[:k], HW, .3)], HW)[0], col(right, HW)[0]), cnote)
            if nb:
                D.flow('calc-notes', '수익률 시뮬레이션 · 가정', [notes_b], cnote)
        elif 0 < k < len(crows) and mk(crows[:k], BW, .22).h() <= BODY_H:
            D.flow('calc', '수익률 시뮬레이션', [mk(crows[:k], BW, .22), Break(), mk(crows[k:], BW, .22), notes_b], cnote)
        else:
            D.flow('calc', '수익률 시뮬레이션', [full, notes_b], cnote)
    CO = S.get('conclusion') or {}
    CWID = (BW - GAP * 2) // 3 - 68
    cards, ch_max = [], 0
    for lab, en, items in [('장점', 'PROS', lines(CO.get('pros'))), ('단점', 'CONS', lines(CO.get('cons'))), ('리스크', 'RISK', lines(CO.get('risks')))]:
        bl = Bullets(items, CWID + 48) if items else None
        inner = bl.html if bl else '<p class="cap">(작성자 입력)</p>'
        cards.append(f'<div class="card">\n<p class="tag">{en}</p>\n<h3>{lab}</h3>\n{inner}\n</div>')
        ch_max = max(ch_max, 29 + 36 + 28 + (bl.h() if bl else 30) + 60)
    HALF = (BW - GAP) // 2 - 68
    says, sh_max = [], 0
    for lab, key in [('결론 I', 'c1'), ('결론 II', 'c2')]:
        txt = CO.get(key)
        says.append(f'<div class="card">\n<p class="tag">{lab}</p>\n<p class="say{"" if has(txt) else " mut"}">{esc(txt if has(txt) else "(작성자 입력)")}</p>\n</div>')
        sh_max = max(sh_max, 29 + 14 + n_lines(txt if has(txt) else '(작성자 입력)', HALF, T_LEAD, True) * T_LEAD * 1.4 + 60)
    cards_html = '<div class="prow">\n' + '\n'.join(cards) + '\n</div>'
    says_html = '<div class="prow">\n' + '\n'.join(says) + '\n</div>'
    if ch_max + GAP + sh_max <= BODY_H:
        D.add('conclusion', '물건 결론', cards_html + '\n' + says_html, '결론은 작성자 의견')
    else:
        D.add('conclusion-points', '물건 결론 · 장단점', cards_html, '결론은 작성자 의견')
        D.add('conclusion', '물건 결론', says_html, '결론은 작성자 의견')

    # ── AI 코멘트 (발표자가 마무리 전에 볼 검토 메모 — 맨 끝, 지워도 되는 장) ──
    if comment:
        cb = [box(comment['summary'], keep=True) if comment['summary'] else None,
              Table(COMMENT_COLS, comment['rows'], widths=[.09, .19, .36, .36], key=(0,)) if comment['rows'] else None]
        if comment['questions']:
            cb += [h3(COMMENT_Q), Bullets(comment['questions'])]
        cb.append(cap(COMMENT_FOOT))
        qn = ''.join(f'\n- {q}' for q in comment['questions'])
        D.flow('ai-comment', COMMENT_TITLE, cb, COMMENT_NOTE + (f'\n\n{COMMENT_Q}{qn}' if qn else ''))
        sections['ai-comment'] = {'description': 'AI 코멘트 — 발표자가 마무리 전에 볼 검토 메모 (반영한 뒤 지워도 되는 장)', 'start': 'ai-comment'}
    return D, AS, sections, deck_title, sorted(maps)


def write(D, AS, sections, title, out_root, work):
    proj = os.path.join(out_root, 'project')
    sdir = os.path.join(proj, 'slides')
    os.makedirs(sdir, exist_ok=True)
    def put(path, text):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)

    order = [sid for sid, _ in D.slides]
    removed = sorted(f[:-5] for f in os.listdir(sdir) if f.endswith('.html') and f[:-5] not in order)
    for sid in removed:
        os.remove(os.path.join(sdir, sid + '.html'))
    for sid, html in D.slides:
        put(os.path.join(sdir, sid + '.html'), html)
    put(os.path.join(proj, 'deck.css'), DECK_CSS)
    ipath = os.path.join(proj, 'deck.json')
    idx = {}
    if os.path.exists(ipath):               # 다시 만들 때: 만든 시각 등 이미 있던 값은 그대로 둔다
        try:
            with open(ipath, encoding='utf-8') as f:
                old = json.load(f)
            idx = old if isinstance(old, dict) else {}
        except ValueError:
            idx = {}
    idx.setdefault('createdOnFiles', {'v': 1, 'at': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    idx.setdefault('designSystems', [])
    idx.update({'v': 5, 'lists': 'css', 'format': {'v': 1, 'shared': ['project/deck.css']}, 'title': title, 'cover': 'cover', 'order': order,
                'sections': sections, 'faces': {'noto-sans-kr': {'family': 'Noto Sans KR', 'href': FONT_HREF}}})
    put(ipath, json.dumps(idx, ensure_ascii=False, indent=1) + '\n')
    AS.prune()
    todo = sorted(n for n in AS.items if n not in AS.urls)
    put(os.path.join(work, 'manifest.json'), json.dumps({'title': title, 'slides': order, 'removed': removed,
                                                         'images': [{'file': n, 'url': AS.urls.get(n)} for n in sorted(AS.items)]}, ensure_ascii=False, indent=1) + '\n')
    return order, removed, todo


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
    D, AS, sections, title, maps = build(S, base, html, work, with_maps=not a.no_maps, comment=comment)
    order, removed, todo = write(D, AS, sections, title, out_root, work)
    n_img = len(AS.items)
    print(f'완료: {out_root} · 슬라이드 {len(order)}장 · 지도 캡처 {", ".join(maps) if maps else "없음"}')
    print(f'덱 제목: {title}')
    if comment:
        print(f'AI 코멘트: 맨 끝 {sum(1 for s in order if s.startswith("ai-comment"))}장 · 항목 {len(comment["rows"])}개 · 예상 질문 {len(comment["questions"])}개')
    else:
        print('AI 코멘트: 없음 (--comment 파일을 주면 맨 끝에 발표자용 검토 메모 장이 붙어요)')
    if removed:
        print(f'없어진 장 {len(removed)}개 (덱에서도 지워야 해요): ' + ', '.join(removed))
    if AS.bad:
        print(f'[경고] urls.json의 주소 {len(AS.bad)}개는 /_blob/… 꼴이 아니라 쓰지 않았어요: ' + ', '.join(AS.bad[:5]), file=sys.stderr)
    if not n_img:
        print('그림: 없음')
    elif todo:
        print(f'그림 {n_img}장: 주소 있음 {n_img - len(todo)}장 · 올릴 것 {len(todo)}장 — 아래 파일을 덱에 올리고, 받은 주소를 {AS.urls_path} 에 '
              '{"파일이름": "/_blob/…"} 로 적은 뒤 같은 명령을 다시 실행')
        for n in todo:
            print('  ' + os.path.join(AS.dir, n))
    else:
        print(f'그림 {n_img}장: 모두 주소가 들어갔어요')


if __name__ == '__main__':
    main()
