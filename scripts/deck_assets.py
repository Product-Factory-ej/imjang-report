#!/usr/bin/env python3
"""슬라이드 아티팩트에 들어갈 그림 — 올릴 파일 만들기 · 올린 주소 읽기 · <img> 꼬리표 · 사진 줄.

그림(지도 캡처 · 사진)은 장 HTML에 넣지 않고 아티팩트에 따로 올린다. 올릴 파일은 <작업 폴더>/upload/ 에 쓰고,
올리고 받은 주소는 <작업 폴더>/urls.json({"파일이름": "/_blob/…"})에서 읽는다. 주소가 없는 그림은 빈 그림 틀로 들어간다.
"""
import hashlib, io, json, os, re

from PIL import Image, ImageOps

from deck_layout import BW, GAP, T_TBL, attr, esc, n_lines
from slide_data import has

URL_OK = re.compile(r'/?_blob/[A-Za-z0-9_\-]+')
OUR_FILE = re.compile(r'[a-z\-]+_[0-9a-f]{10}\.jpg')      # 이 스크립트가 지은 파일 이름 꼴 (역할_해시.jpg)


class DeckError(Exception):
    """사용자가 고칠 수 있는 문제 — 메시지를 그대로 보여 주고 멈춘다."""


class Pic:
    """올릴 그림 한 장 (파일 이름 · 가로 · 세로 px)"""

    def __init__(self, name, w, h):
        self.name, self.w, self.h = name, w, h

    @property
    def is_tall(self):
        return self.h > self.w * 1.1


def fit_box(pic, max_w, max_h):
    """비율을 지키며 상자 안에 넣었을 때의 (가로, 세로)"""
    r = min(max_w / pic.w, max_h / pic.h)
    return max(1, int(pic.w * r)), max(1, int(pic.h * r))


def read_urls(path):
    """urls.json → ({파일이름: '/_blob/…'}, 꼴이 틀려 쓰지 않은 파일이름들)"""
    if not os.path.exists(path):
        return {}, []
    try:
        with open(path, encoding='utf-8') as f:
            raw = json.load(f)
    except (ValueError, OSError) as e:
        raise DeckError(f'urls.json을 읽지 못했어요: {e}') from None
    if not isinstance(raw, dict):
        raise DeckError('urls.json은 {"파일이름": "/_blob/…"} 꼴이어야 해요')
    urls, bad = {}, []
    for name, url in raw.items():
        if isinstance(url, str) and URL_OK.fullmatch(url.strip()):
            urls[os.path.basename(str(name))] = '/' + url.strip().lstrip('/')
        else:
            bad.append(str(name))
    return urls, bad


def to_jpeg_image(data, max_px):
    """그림 바이트 → 올릴 RGB 그림 (사진 방향 바로잡기 · 투명 배경은 흰색 · 긴 변 max_px까지). 못 여는 그림이면 None"""
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        if im.mode in ('RGBA', 'LA', 'P'):
            im = im.convert('RGBA')
            white = Image.new('RGB', im.size, '#FFFFFF')
            white.paste(im, mask=im.split()[-1])
            im = white
        im = im.convert('RGB')
    except Exception:
        return None
    if max(im.size) > max_px:
        im.thumbnail((max_px, max_px), Image.LANCZOS)
    return im


class Assets:
    """덱에 들어갈 그림 모음. items = 이번에 쓴 그림 {파일이름: Pic}, urls = 올린 주소, bad = 주소 꼴이 틀린 파일이름."""

    def __init__(self, work):
        self.dir = os.path.join(work, 'upload')
        self.urls_path = os.path.join(work, 'urls.json')
        os.makedirs(self.dir, exist_ok=True)
        self.items = {}
        self.urls, self.bad = read_urls(self.urls_path)

    def add(self, role, data, max_px=1800):
        """그림 바이트를 올릴 파일로 만든다 → Pic (그림이 없거나 못 열면 None). 같은 그림은 한 번만 만든다."""
        if not data:
            return None
        name = f'{role}_{hashlib.sha1(data).hexdigest()[:10]}.jpg'
        if name not in self.items:
            im = to_jpeg_image(data, max_px)
            if im is None:
                return None
            path = os.path.join(self.dir, name)
            if not os.path.exists(path):
                im.save(path, 'JPEG', quality=86)
            self.items[name] = Pic(name, im.width, im.height)
        return self.items[name]

    def tag(self, pic, w, h, alt, fit='cover', cls='pic'):
        """<img> — 올린 주소가 아직 없으면 src 없이(빈 그림 틀)"""
        url = self.urls.get(pic.name)
        return ('<img' + (f' src="{url}"' if url else '') + f' alt="{attr(alt)}"' + (f' class="{cls}"' if cls else '')
                + f' style="width:{int(w)}px;height:{int(h)}px;object-fit:{fit}">')

    def prune(self):
        """이번에 쓰지 않은 예전 그림 파일은 지운다 (올릴 목록이 헷갈리지 않게)."""
        for f in os.listdir(self.dir):
            if f not in self.items and OUR_FILE.fullmatch(f):
                os.remove(os.path.join(self.dir, f))

    def pending(self):
        """아직 올린 주소가 없는 그림 파일이름"""
        return sorted(n for n in self.items if n not in self.urls)


# ── 사진 줄 ──
def mostly_tall(pics):
    return sum(1 for p, _ in pics if p.is_tall) * 2 > len(pics)


def photo_chunks(pics):
    """사진 [(Pic, 설명)]을 한 장에 한 줄씩 — 세로 사진이 많으면 4장, 가로 사진이 많으면 3장씩."""
    out, i = [], 0
    while i < len(pics):
        tall = mostly_tall(pics[i:i + 4])
        n = 4 if tall else 3
        if len(pics) - i == 4 and not tall:      # 가로 4장은 2 + 2
            n = 2
        out.append(pics[i:i + n])
        i += n
    return out


def photo_row(assets, part, avail_h, lead_alt):
    """사진 한 줄 (html). part = [(Pic, 설명)], avail_h = 쓸 수 있는 높이, lead_alt = 설명이 없는 사진의 대체 글"""
    n = len(part)
    cell_w = (BW - GAP * (n - 1)) // n
    captions = [c for _, c in part if has(c)]
    cap_lines = min(3, max([n_lines(c, cell_w, T_TBL) for c in captions] or [0]))
    cap_h = cap_lines * T_TBL * 1.25 + (8 if cap_lines else 0)
    img_h = int(min(avail_h - cap_h, cell_w * (1.42 if mostly_tall(part) else 0.76)))
    cells = []
    for pic, text in part:
        if n == 1:
            w, h = fit_box(pic, cell_w, img_h)
            tag = assets.tag(pic, w, h, text or lead_alt, fit='contain')
        else:
            tag = assets.tag(pic, cell_w, img_h, text or lead_alt)
        cells.append(f'<div class="ph" style="width:{cell_w}px">\n{tag}\n' + (f'<p class="cap">{esc(text)}</p>\n' if has(text) else '') + '</div>')
    return '<div class="prow">\n' + '\n'.join(cells) + '\n</div>'
