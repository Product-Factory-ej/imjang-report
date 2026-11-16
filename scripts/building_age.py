#!/usr/bin/env python3
"""건물 노후도 지도 — 본건 반경 약 500m의 건물을 사용승인 연수별 색으로 칠한 그림 (빌라 · 근린주택 보고서).

build_report.py가 부른다(브이월드 키가 있을 때만). 결과는 S.region.age:
  {src, center:[위도, 경도], zoom, w, h, at, for:[본건 위도, 경도], total, bands:[{name, color, n}], self, basis}

- 건물 모양은 브이월드 도로명주소건물(LT_C_SPBD — 최신), 사용승인일은 GIS건물통합정보(LT_C_BLDGINFO).
  GIS건물통합정보는 2016년 말에서 멈춰 있어, 지금 건물과 겹치는 옛 기록이 없거나 층수가 크게 다르면
  "신축(2017년 이후 추정)"으로 칠한다. 본건은 보고서의 건축물대장 사용승인일(building.useAprDay)이 있으면 그 값.
- 같은 본건 위치로 이미 만든 그림이 있으면 다시 받지 않는다. 실패해도 예외를 내지 않는다 — 경고 한 줄, 그림 없음.
- 키는 basemap.Provider로만 다루고 출력 · 자료에 쓰지 않는다.
"""
import base64, datetime, json, math, os, re, urllib.parse

import basemap

TYPES = ('빌라', '근린주택')
ZOOM, W, H = 16, 988, 640
DLAT = 0.0045                                   # 위아래 약 500m
BANDS = [('30년 이상', '#e03131'), ('20~30년', '#f59f00'), ('10~20년', '#37b24d'),
         ('10년 미만 · 2017년 이후 신축(추정)', '#1c7ed6'), ('정보 없음', '#adb5bd')]
BASIS = ('사용승인일: 국토교통부 GIS건물통합정보(2016년 말까지) · 건물 모양: 도로명주소건물 (브이월드). '
         '옛 기록이 없거나 층수가 크게 다른 건물은 그 뒤에 새로 지은 것으로 보고 "신축(2017년 이후 추정)"으로 칠했어요.')


def wanted(data):
    R = data.get('region') or {}
    if R.get('ageMap') is False:
        return False
    return R.get('ageMap') is True or (data.get('meta') or {}).get('type') in TYPES


def data_url(base=None):
    b = base or os.environ.get('VWORLD_DATA_BASE')
    if not b:
        t = os.environ.get('VWORLD_BASE')
        b = t.split('/req/')[0] + '/req/data' if t else 'https://api.vworld.kr/req/data'
    return b


def features(layer, box, prov):
    """브이월드 2D 데이터 API로 상자 안 건물을 모두 받는다 (1,000개씩 여러 쪽)."""
    out, page = [], 1
    while page <= 20:
        q = dict(service='data', version='2.0', request='GetFeature', key=prov._s[0], format='json', data=layer,
                 size='1000', page=str(page), crs='EPSG:4326', geometry='true', attribute='true', domain='http://localhost',
                 geomFilter='BOX({:.6f},{:.6f},{:.6f},{:.6f})'.format(*box))
        body = basemap.get_retry(data_url() + '?' + urllib.parse.urlencode(q), {}, prov, image=False)
        try:
            r = json.loads(body.decode('utf-8'))['response']
        except Exception:
            raise basemap.MapFail('bad', '자료 형식', prov.mask(body[:300].decode('utf-8', 'replace'))[:120])
        if r.get('status') == 'NOT_FOUND':
            break
        if r.get('status') != 'OK':
            err = r.get('error') or {}
            raise basemap.MapFail('key' if 'KEY' in str(err.get('code', '')).upper() else 'bad', prov.mask(err.get('code', r.get('status')))[:60])
        fs = (((r.get('result') or {}).get('featureCollection') or {}).get('features')) or []
        out += fs
        total = to_int((r.get('record') or {}).get('total'))
        if not fs or (total and len(out) >= total) or (not total and len(fs) < 1000):     # 전체 수를 안 주면 꽉 찬 쪽이 아닐 때까지
            break
        page += 1
    return out


# ── 분류 ──
def rings(g):
    c = (g or {}).get('coordinates') or []
    t = (g or {}).get('type')
    out = [c[0]] if t == 'Polygon' and c else ([p[0] for p in c if p] if t == 'MultiPolygon' else [])
    return [r for r in out if isinstance(r, list) and len(r) >= 3]        # 점이 모자란 고리는 버린다 (빈 고리 한 개가 지도 전체를 막지 않게)


def centroid(r):
    return sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)        # (경도, 위도)


def inside(pt, r):
    x, y, ins = pt[0], pt[1], False
    for i in range(len(r)):
        x1, y1 = r[i][0], r[i][1]
        x2, y2 = r[i - 1][0], r[i - 1][1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins


def year_of(s):
    d = re.sub(r'\D', '', str(s or ''))
    return int(d[:4]) if len(d) >= 4 and 1900 < int(d[:4]) <= 2100 else None


def to_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def band_of(age):
    """age: 연수 · -1(신축 추정) · None(정보 없음) → BANDS 번호"""
    if age is None:
        return 4
    if age < 0:
        return 3
    return 0 if age >= 30 else (1 if age >= 20 else (2 if age >= 10 else 3))


def probes(r):
    """건물 안쪽 점들: 무게중심과, 꼭짓점을 무게중심 쪽으로 15% 당긴 점들 (ㄱ · ㄷ자 건물은 무게중심이 건물 밖일 수 있다)."""
    c = centroid(r)
    pts = [c] + [(x + (c[0] - x) * 0.15, y + (c[1] - y) * 0.15) for x, y in (q[:2] for q in r[:-1] or r)]
    return [q for q in pts if q is c or inside(q, r)]


def match(r, grid):
    """지금 건물 모양 r과 겹치는 옛 기록(GIS건물통합정보) — 안쪽 점이 들어가는 옛 건물 중 가장 많이 걸리는 것."""
    hit = {}
    for pt in probes(r):
        for g, gr in grid.get((int(pt[0] * 2000), int(pt[1] * 2000)), []):
            if inside(pt, gr):
                hit[id(g)] = (hit.get(id(g), (0, g))[0] + 1, g)
    if not hit:
        return None
    # 같은 건물이 날짜 있는 기록과 없는 기록으로 겹쳐 있는 경우가 많다 → 날짜 있는 기록을 먼저, 그 안에서 많이 걸린 것
    return max(hit.values(), key=lambda v: (bool(year_of((v[1].get('properties') or {}).get('useapr_day'))), v[0]))[1]


def classify(spbd, info, year):
    """지금 건물(spbd)마다 (모양들, 연수 · -1 · None)을 돌려준다."""
    grid = {}
    for f in info:
        for r in rings(f.get('geometry')):
            xs, ys = [p[0] for p in r], [p[1] for p in r]
            for gx in range(int(min(xs) * 2000), int(max(xs) * 2000) + 1):
                for gy in range(int(min(ys) * 2000), int(max(ys) * 2000) + 1):
                    grid.setdefault((gx, gy), []).append((f, r))
    out = []
    for f in spbd:
        rs = rings(f.get('geometry'))
        if not rs:
            continue
        p = f.get('properties') or {}
        fl = to_int(p.get('gro_flo_co'))
        old = match(rs[0], grid)
        if old is None:
            age = -1                                         # 옛 기록에 없음 → 그 뒤 신축
        else:
            q = old.get('properties') or {}
            y, ofl = year_of(q.get('useapr_day')), to_int(q.get('grnd_flr'))
            tall = max(fl, ofl) >= 10                        # 아파트 · 큰 건물은 동 기록 방식이 달라 층수로 신축을 가리지 않는다
            changed = fl and ofl and abs(fl - ofl) > 1
            if y and (tall or not changed):
                age = year - y
            elif changed:
                age = -1                                     # 층수가 크게 바뀜 → 다시 지음
            else:
                age = None
        out.append((f, rs, age))
    return out


def same_spot(spot, lat, lng):
    """저장된 [위도, 경도]가 지금 본건 위치와 같은가 (값이 이상하면 다르다고 본다)."""
    try:
        return abs(float(spot[0]) - lat) < 1e-7 and abs(float(spot[1]) - lng) < 1e-7
    except (TypeError, ValueError, IndexError, KeyError):
        return False


def find_self(items, data):
    """본건 건물: 도로명주소(○○로 n-m)로 찾고, 없으면 본건 좌표에서 가장 가까운 건물(60m 안)."""
    A = data.get('auction') or {}
    road = str(A.get('roadAddress') or '')
    for rd, no in re.findall(r'([가-힣0-9]+(?:로|길))\s*(\d+(?:-\d+)?)', road):
        for it in items:
            p = it[0].get('properties') or {}
            if p.get('rd_nm') == rd and str(p.get('buld_no')) == no:
                return it
    try:
        lat, lng = float(A['lat']), float(A['lng'])
    except (KeyError, TypeError, ValueError):
        return None
    best, bd = None, 60.0
    for it in items:
        cx, cy = centroid(it[1][0])
        d = math.hypot((cy - lat) * 111000, (cx - lng) * 111000 * math.cos(math.radians(lat)))
        if d < bd:
            best, bd = it, d
    return best


# ── 그림 ──
def draw(prov, center, items, self_item):
    from PIL import Image, ImageDraw
    plan = {'center': list(center), 'zoom': ZOOM, 'w': W, 'h': H, 'type': 'm'}
    canvas, w, h, scale = basemap.vworld_canvas(plan, prov)
    z = ZOOM + (1 if scale == 2 else 0)
    canvas = Image.blend(canvas, Image.new('RGB', canvas.size, 'white'), 0.45)       # 바탕은 옅게
    cx, cy = basemap.world_px(center[0], center[1], z)
    left, top = round(cx - canvas.size[0] / 2), round(cy - canvas.size[1] / 2)
    ov = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    xy = lambda ln, la: (basemap.world_px(la, ln, z)[0] - left, basemap.world_px(la, ln, z)[1] - top)
    for f, rs, age in items:
        col = BANDS[band_of(age)][1]
        rgb = tuple(int(col[i:i + 2], 16) for i in (1, 3, 5))
        for r in rs:
            pts = [xy(p[0], p[1]) for p in r]
            if len(pts) > 2:
                d.polygon(pts, fill=rgb + (200,), outline=(255, 255, 255, 230))
    img = Image.alpha_composite(canvas.convert('RGBA'), ov)
    d = ImageDraw.Draw(img)
    if self_item:
        for r in self_item[1]:
            d.line([xy(p[0], p[1]) for p in r] + [xy(r[0][0], r[0][1])], fill=(25, 31, 40, 255), width=3 * scale)
    X, Y = xy(center[1], center[0])                  # 본건 표시: 흰 테두리 검은 고리 (작은 건물도 보이게)
    R1, R2 = 15 * scale, 9 * scale
    d.ellipse((X - R1, Y - R1, X + R1, Y + R1), outline=(255, 255, 255, 255), width=7 * scale)
    d.ellipse((X - R1, Y - R1, X + R1, Y + R1), outline=(25, 31, 40, 255), width=4 * scale)
    d.ellipse((X - R2 + 5 * scale, Y - R2 + 5 * scale, X + R2 - 5 * scale, Y + R2 - 5 * scale), fill=(25, 31, 40, 255))
    return basemap.encode(img.convert('RGB'), 'm'), w, h


def fill(data, prov, today=None):
    """S.region.age를 채운다. (출력할 한 줄 또는 None, 경고 줄들)을 돌려준다. 예외를 내지 않는다."""
    if not wanted(data) or prov is None or prov.name != 'vworld':
        return None, []
    A = data.get('auction') or {}
    try:
        lat, lng = float(A['lat']), float(A['lng'])
    except (KeyError, TypeError, ValueError):
        return None, []
    R = data.get('region')
    if not isinstance(R, dict):                           # "region": null 같은 자료도 견딘다
        R = data['region'] = {}
    old = R.get('age')
    if isinstance(old, dict) and old.get('src') and same_spot(old.get('for'), lat, lng):
        return None, []
    today = today or datetime.date.today().isoformat()
    year = year_of((data.get('meta') or {}).get('generatedAt')) or int(today[:4])
    dlng = DLAT / math.cos(math.radians(lat))
    box = (lng - dlng, lat - DLAT, lng + dlng, lat + DLAT)
    try:
        spbd = features('LT_C_SPBD', box, prov)
        info = features('LT_C_BLDGINFO', box, prov)
        if not spbd:
            return None, ['[안내] 브이월드에 본건 주변 건물 자료가 없어 건물 노후도 지도를 넣지 않았어요']
        if not info:                                      # 사용승인일 자료가 통째로 없으면 모두 "신축"으로 칠해진다 → 넣지 않는다
            return None, ['[안내] 브이월드에 본건 주변 사용승인일 자료가 없어 건물 노후도 지도를 넣지 않았어요']
        items = classify(spbd, info, year)
        if not items:
            return None, ['[안내] 브이월드 건물 자료에 쓸 수 있는 건물 모양이 없어 건물 노후도 지도를 넣지 않았어요']
        me = find_self(items, data)
        mine = year_of((data.get('building') or {}).get('useAprDay'))
        if me and mine:                                   # 본건은 보고서의 건축물대장 사용승인일로
            items = [(f, rs, year - mine) if f is me[0] else (f, rs, age) for f, rs, age in items]
            me = next(it for it in items if it[0] is me[0])
        center = (lat, lng)
        if me:
            cx, cy = centroid(me[1][0])
            center = (cy, cx)
        body, w, h = draw(prov, center, items, me)
    except basemap.MapFail as e:
        return None, [basemap.warn_line(prov, e.kind, e.detail).replace('지도 그림을 받지 못했어요', '건물 노후도 지도를 만들지 못했어요')
                      .replace('그 지도는 구글 지도로 만들었어요', '건물 노후도 지도는 빼고 만들었어요')]
    except Exception as e:      # 예상 못 한 오류도 빌드를 멈추지 않는다 (키는 가린다)
        return None, [f'[경고] 건물 노후도 지도를 만들지 못했어요({prov.mask(type(e).__name__ + ": " + str(e))[:120]})']
    counts = [0] * len(BANDS)
    for _, _, age in items:
        counts[band_of(age)] += 1
    bands = [{'name': n, 'color': c, 'n': counts[i]} for i, (n, c) in enumerate(BANDS) if counts[i]]
    self_age = None
    if me:
        a = me[2]
        self_age = '정보 없음' if a is None else ('신축(2017년 이후 추정)' if a < 0 else f'{a}년')
    R['age'] = {'src': f'data:{basemap.mime_of(body)};base64,' + base64.b64encode(body).decode(), 'center': [center[0], center[1]],
                'zoom': ZOOM, 'w': w, 'h': h, 'at': today, 'for': [lat, lng], 'total': len(items), 'bands': bands,
                'self': self_age, 'basis': BASIS}
    old30 = counts[0]
    return f'건물 노후도: {len(items)}동 · 30년 이상 {old30 / len(items) * 100:.0f}%', []
