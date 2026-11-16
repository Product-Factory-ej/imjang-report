#!/usr/bin/env python3
"""주변 정비구역 지도 — 본건 반경 2km 안의 재개발 · 재건축 · 재정비촉진 등 구역을 경계 · 번호로 그린 그림 (모든 유형).

build_report.py가 부른다(브이월드 키가 있을 때만). 결과는 S.region.zones:
  {v, src, center:[위도, 경도], zoom, w, h, at, for:[본건 위도, 경도], radius, total, list:[{no, name, kind, dist}], basis}
  찾지 못하면 src 없이 list: [] (보고서에는 "브이월드 자료에서 찾지 못했어요" 한 줄 — 없다는 뜻이 아니다).

- 자료: 브이월드 2D 데이터 API의 지구단위계획(LT_C_UPISUQ161) 중 이름(dgm_nm)에 재개발 · 재건축 · 정비 · 촉진 · 모아 등이
  들어가거나 "장위9구역" · "마포로4구역 제1지구"처럼 번호 붙은 구역 이름인 곳. 정비구역만 모은 레이어가 없어서다 —
  지정된 구역도 이 자료에 없는 곳이 있고(예: 한남3구역), 모아타운 · 신속통합기획 후보지는 대부분 없다.
- 거리는 본건에서 구역 경계까지 직선거리(구역 안이면 0).
- 같은 본건 위치 · 같은 판(VER)으로 이미 만든 결과가 있으면 다시 받지 않는다. 실패해도 예외를 내지 않는다 — 경고 한 줄, 카드 없음.
- 키는 basemap.Provider로만 다루고 출력 · 자료에 쓰지 않는다. region.zoneMap: false면 넣지 않는다.
"""
import base64, datetime, math, re

import basemap
from building_age import centroid, features, inside, probes, same_spot

LAYER = 'LT_C_UPISUQ161'
RADIUS = 2000                                   # m
W, H = 988, 640
ZMIN, ZMAX = 13, 16
MAX_NO = 15                                     # 번호를 붙여 보여 줄 구역 수
VER = 2                                         # 고르는 규칙이 바뀌면 올린다 — 옛 결과(region.zones.v)는 다시 받는다
# 이름에 정비 관련 말이 있거나, "장위9구역" · "마포로4구역 제1지구" · "서소문구역 제11,12지구"처럼 번호 붙은 구역 이름
KEYS = re.compile(r'재개발|재건축|재정비|정비구역|정비사업|정비형|모아타운|모아주택|주거환경|가로주택|소규모주택|도시환경'
                  r'|\d\s?구역|구역\s*제\s*\d')
SKIP = re.compile(r'공원정비|공원조성|택지|특별계획')   # 예: 용산공원정비구역 · 택지개발지구 — 주택 정비가 아님
PURPLE, GRAY = (112, 72, 232), (134, 142, 150)
BASIS = ('브이월드 지구단위계획(도시계획) 자료에서 이름으로 고른 정비 관련 구역이에요. 지정된 구역도 이 자료에 없는 곳이 있고, '
         '모아타운 · 신속통합기획 후보지는 대부분 빠져 있어요 — 본건이 구역 안인지는 토지이용계획(토지이음)에서, '
         '진행 단계는 구청 · 정비사업 정보몽땅에서 꼭 확인하세요. 거리는 본건 위치에서 구역 경계까지 직선거리예요.')


def wanted(data):
    return (data.get('region') or {}).get('zoneMap') is not False


def kind_of(name):
    if '존치' in name:
        return '존치관리(정비 제외)'
    if '촉진' in name:
        return '재정비촉진'
    if '재건축' in name:
        return '재건축'
    if '모아' in name:
        return '모아타운'
    if '가로주택' in name or '소규모' in name:
        return '소규모정비'
    if '재개발' in name or '도시환경' in name or '도시정비' in name:
        return '재개발'
    if '주거환경' in name:
        return '주거환경개선'
    return '정비구역'


def dist_txt(d):
    if d <= 0:
        return '구역 안'
    m = max(10, int(d / 10 + 0.5) * 10)           # 보고서 화면(JS Math.round)과 같은 반올림
    return f'{m}m' if m < 1000 else f'{d / 1000:.1f}km'


def meters(lat0):
    """(경도, 위도) → 본건 기준 (동쪽 m, 북쪽 m)"""
    kx = 111320 * math.cos(math.radians(lat0))
    return lambda lng0: (lambda p: ((p[0] - lng0) * kx, (p[1] - lat0) * 110540))


def polys_of(g):
    """GeoJSON Polygon · MultiPolygon → [(바깥 고리, [구멍 고리들])]. 점이 모자란 고리는 버린다."""
    c = (g or {}).get('coordinates') or []
    t = (g or {}).get('type')
    ok = lambda r: isinstance(r, list) and len(r) >= 3
    return [(p[0], [h for h in p[1:] if ok(h)]) for p in ([c] if t == 'Polygon' else (c if t == 'MultiPolygon' else [])) if p and ok(p[0])]


def dist_to(polys, lat, lng):
    """본건에서 구역(여러 도형)까지 가장 짧은 거리(m). 구역 안이면 0 — 구역에서 빠진 구멍 안은 구역 밖이다."""
    pt = (lng, lat)
    if any(inside(pt, outer) and not any(inside(pt, h) for h in holes) for outer, holes in polys):
        return 0.0
    m = meters(lat)(lng)
    best = float('inf')
    for outer, holes in polys:
        for r in [outer] + holes:
            pts = [m(p) for p in r]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                dx, dy = x2 - x1, y2 - y1
                L = dx * dx + dy * dy
                t = 0.0 if L == 0 else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / L))
                best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return best


def zones_of(feats, lat, lng):
    """지구단위계획 구역들 → 정비 관련만 이름으로 묶어 가까운 순 [{name, kind, dist, polys, rings(바깥 고리들)}]"""
    by = {}
    for f in feats:
        name = re.sub(r'\s+', ' ', str((f.get('properties') or {}).get('dgm_nm') or '')).strip()
        if not name or not KEYS.search(name) or SKIP.search(name):
            continue
        ps = polys_of(f.get('geometry'))
        if ps:
            by.setdefault(name, []).extend(ps)
    out = [{'name': n, 'kind': kind_of(n), 'dist': dist_to(ps, lat, lng), 'polys': ps, 'rings': [o for o, _ in ps]} for n, ps in by.items()]
    out = [z for z in out if z['dist'] <= RADIUS]
    out.sort(key=lambda z: (is_keep(z), z['dist'], z['name']))      # 존치관리(정비하지 않는 곳)는 뒤로
    return out


def is_keep(z):
    return z['kind'].startswith('존치')


def label_point(rs):
    """번호를 놓을 자리: 가장 큰 고리의 안쪽 점 (무게중심이 밖이면 안쪽으로 당긴 꼭짓점)"""
    r = max(rs, key=len)
    c = centroid(r)
    if inside(c, r):
        return c
    ps = probes(r)
    return ps[1] if len(ps) > 1 else c


def view_of(lat, lng, zs):
    """본건과 구역들이 모두 들어가는 가운데 · 확대 단계 (바깥 여백 40px)"""
    pts = [(lng, lat)] + [p for z in zs for r in z['rings'] for p in r]
    m = meters(lat)(lng)
    pts = [p for p in pts if math.hypot(*m(p)) <= RADIUS * 1.3] or [(lng, lat)]    # 아주 큰 구역의 먼 끝은 잘라도 된다
    zoom = ZMIN
    for z in range(ZMAX, ZMIN - 1, -1):
        xs = [basemap.world_px(p[1], p[0], z)[0] for p in pts]
        ys = [basemap.world_px(p[1], p[0], z)[1] for p in pts]
        if max(xs) - min(xs) <= W - 80 and max(ys) - min(ys) <= H - 80:
            zoom = z
            break
    xs = [basemap.world_px(p[1], p[0], zoom)[0] for p in pts]
    ys = [basemap.world_px(p[1], p[0], zoom)[1] for p in pts]
    c = basemap.latlng_of((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, zoom)
    return (c[0], c[1]), zoom


def font(px):
    from PIL import ImageFont
    for make in (lambda: ImageFont.load_default(size=px),                  # Pillow 10.1부터
                 lambda: ImageFont.truetype('DejaVuSans-Bold.ttf', px)):   # 그 전 Pillow — 리눅스에 흔한 글꼴
        try:
            return make()
        except Exception:
            pass
    return ImageFont.load_default()              # FreeType 없음 → 작은 기본 글꼴


def text_center(d, xy, text, font_):
    """글자를 xy 가운데에 쓴다 (비트맵 기본 글꼴은 anchor를 못 쓰므로 크기를 재서 맞춘다)."""
    try:
        l, t, r, b = d.textbbox((0, 0), text, font=font_)
    except Exception:
        l, t, r, b = 0, 0, 6 * len(text), 11
    d.text((xy[0] - (l + r) / 2, xy[1] - (t + b) / 2), text, fill=(255, 255, 255, 255), font=font_)


def draw(prov, center, zoom, lat, lng, zs):
    from PIL import Image, ImageDraw
    plan = {'center': list(center), 'zoom': zoom, 'w': W, 'h': H, 'type': 'm'}
    canvas, w, h, scale = basemap.vworld_canvas(plan, prov)
    z = zoom + (1 if scale == 2 else 0)
    canvas = Image.blend(canvas, Image.new('RGB', canvas.size, 'white'), 0.3)
    cx, cy = basemap.world_px(center[0], center[1], z)
    left, top = round(cx - canvas.size[0] / 2), round(cy - canvas.size[1] / 2)
    xy = lambda p: (basemap.world_px(p[1], p[0], z)[0] - left, basemap.world_px(p[1], p[0], z)[1] - top)
    img = canvas.convert('RGBA')
    for zn in reversed(zs):                       # 가까운 구역이 위에 오게. 구역마다 따로 칠해 겹친다 (구멍을 뚫어도 다른 구역은 지워지지 않게)
        col = GRAY if is_keep(zn) else PURPLE
        ov = Image.new('RGBA', img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        for outer, holes in zn['polys']:
            d.polygon([xy(p) for p in outer], fill=col + (70,))
            for hole in holes:
                d.polygon([xy(p) for p in hole], fill=(0, 0, 0, 0))
        img = Image.alpha_composite(img, ov)
    d = ImageDraw.Draw(img)
    for zn in zs:
        col = GRAY if is_keep(zn) else PURPLE
        for outer, holes in zn['polys']:
            for r in [outer] + holes:
                d.line([xy(p) for p in r] + [xy(r[0])], fill=col + (255,), width=2 * scale)
    F, R = font(15 * scale), 12 * scale
    for zn in zs:
        if not zn.get('no'):
            continue
        X, Y = xy(label_point(zn['rings']))
        X, Y = min(max(X, R + 2), img.size[0] - R - 2), min(max(Y, R + 2), img.size[1] - R - 2)
        col = GRAY if is_keep(zn) else PURPLE
        d.ellipse((X - R, Y - R, X + R, Y + R), fill=col + (255,), outline=(255, 255, 255, 255), width=2 * scale)
        text_center(d, (X, Y), str(zn['no']), F)
    X, Y = xy((lng, lat))                         # 본건: 흰 테두리 빨간 점
    R1 = 9 * scale
    d.ellipse((X - R1, Y - R1, X + R1, Y + R1), fill=(224, 49, 49, 255), outline=(255, 255, 255, 255), width=3 * scale)
    return basemap.encode(img.convert('RGB'), 'm'), w, h


def fill(data, prov, today=None):
    """S.region.zones를 채운다. (출력할 한 줄 또는 None, 경고 줄들)을 돌려준다. 예외를 내지 않는다."""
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
    old = R.get('zones')
    if (isinstance(old, dict) and old.get('v') == VER and old.get('radius') == RADIUS and same_spot(old.get('for'), lat, lng)
            and (old.get('src') or not old.get('list'))):       # 같은 위치 · 같은 규칙 · 그림도 그대로 있을 때만 다시 받지 않는다
        return None, []
    today = today or datetime.date.today().isoformat()
    dlat = RADIUS / 110540
    dlng = RADIUS / (111320 * math.cos(math.radians(lat)))
    try:
        zs = zones_of(features(LAYER, (lng - dlng, lat - dlat, lng + dlng, lat + dlat), prov), lat, lng)
        total = sum(1 for z in zs if not is_keep(z))          # 반경 안 정비 관련 구역 수 (존치관리 빼고, 줄이기 전)
        zs = zs[:MAX_NO]
        for i, zn in enumerate(zs):
            zn['no'] = i + 1
        G = {'v': VER, 'at': today, 'for': [lat, lng], 'radius': RADIUS, 'total': total, 'basis': BASIS,
             'list': [{'no': z['no'], 'name': z['name'], 'kind': z['kind'], 'dist': round(z['dist'])} for z in zs]}
        if zs:
            center, zoom = view_of(lat, lng, zs)
            body, w, h = draw(prov, center, zoom, lat, lng, zs)
            G.update(src=f'data:{basemap.mime_of(body)};base64,' + base64.b64encode(body).decode(),
                     center=[center[0], center[1]], zoom=zoom, w=w, h=h)
    except basemap.MapFail as e:
        return None, [basemap.warn_line(prov, e.kind, e.detail).replace('지도 그림을 받지 못했어요', '정비구역 지도를 만들지 못했어요')
                      .replace('그 지도는 구글 지도로 만들었어요', '정비구역 카드는 빼고 만들었어요')]
    except Exception as e:      # 예상 못 한 오류도 빌드를 멈추지 않는다 (키는 가린다)
        return None, [f'[경고] 정비구역 지도를 만들지 못했어요({prov.mask(type(e).__name__ + ": " + str(e))[:120]})']
    R['zones'] = G
    km = f'{RADIUS / 1000:g}km'
    act = [z for z in zs if not is_keep(z)]
    if not act:
        return f'정비구역: 브이월드 자료에서 반경 {km} 안 구역을 찾지 못함 (없다는 뜻은 아님 — 토지이용계획으로 확인)', []
    if act[0]['dist'] <= 0:
        return f'정비구역: 본건 위치가 {act[0]["name"]} 안 · 반경 {km} {total}곳 (토지이용계획으로 확인 필요)', []
    return f'정비구역: 반경 {km} {total}곳 · 가장 가까운 {act[0]["name"]} {dist_txt(round(act[0]["dist"]))}', []     # 보고서에 넣은 값(정수 m)으로 — 화면과 같은 숫자
