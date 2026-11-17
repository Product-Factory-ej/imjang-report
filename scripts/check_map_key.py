#!/usr/bin/env python3
"""지도 키 점검 — 키를 넣은 뒤 한 번 돌려 본다 (요청 1~3번).

사용법:
  python3 check_map_key.py            # 보고서 빌드와 같은 규칙으로 고른 제공자
  python3 check_map_key.py vworld     # 브이월드: 타일 1장 (Referer 없이) + 건물 자료 1건 (노후도 · 정비구역이 쓰는 데이터 API)
  python3 check_map_key.py naver      # 네이버: 그림 1장 + 표시 찍은 그림 1장으로 level · zoom 일치 확인

키는 환경변수(VWORLD_KEY · NAVER_MAP_CLIENT_ID · NAVER_MAP_CLIENT_SECRET) 또는 map_config.py에서만 읽고 출력하지 않는다.
"""
import io, math, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basemap  # noqa: E402

CITY_HALL = (37.5663, 126.9779)     # 서울시청 근처


def kb(b):
    return f'{len(b) / 1024:.1f} KB'


def img_size(b):
    try:
        from PIL import Image
        return '%dx%d' % Image.open(io.BytesIO(b)).size
    except Exception:
        return '크기 모름(Pillow 없음)'


def fail(prov, e):
    away = prov.name == 'vworld' and e.kind in ('away', 'net')      # 키 문제가 아니라 이 실행 환경에서 브이월드에 닿지 않는 경우
    print(('접속 불가: ' if away else '실패: ') + e.kind + (f' · {e.detail}' if e.detail else ''))
    if e.body:
        print(f'응답 본문 앞부분(키는 ***로 가림): {e.body}')
    print(basemap.warn_line(prov, e.kind, e.detail))
    if away:
        print('→ 키가 맞는지는 여기서 알 수 없어요(키 문제가 아니에요). Claude 앱의 실행 환경에서는 정상이고, 설정을 바꿔도 해결되지 않아요.')
    return 1


def check_vworld(prov):
    z = 16
    x, y = basemap.world_px(*CITY_HALL, z)
    tx, ty = int(x // 256), int(y // 256)
    print(f'브이월드 타일 1장 (z{z}/{ty}/{tx}, Referer · domain 없이)')
    try:
        b = basemap.get_retry(basemap.vworld_tile_url(prov._s[0], z, tx, ty, 'm'), {}, prov)     # 빌드와 같은 규칙(다시 시도 · 502는 접속 불가로)
    except basemap.MapFail as e:
        return fail(prov, e)
    print(f'성공: 200 · {basemap.mime_of(b)} · {img_size(b)} · {kb(b)} — 표준 XYZ 타일이라 확대 단계는 Leaflet과 같아요')
    # 건물 노후도 · 정비구역은 타일이 아니라 데이터 API를 쓴다 — 키에 그 API가 빠져 있으면 지도만 되고 두 카드는 안 나온다
    print('브이월드 데이터 API 1건 (건물 노후도 · 정비구역용)')
    try:
        import building_age
        lat, lng = CITY_HALL
        n = len(building_age.features('LT_C_SPBD', (lng - 0.0005, lat - 0.0005, lng + 0.0005, lat + 0.0005), prov))
    except basemap.MapFail as e:
        fail(prov, e)
        print('→ 지도 배경은 되지만 건물 노후도 · 정비구역 카드는 빠져요 (자기 키라면 인증키의 활용 API에 2D 데이터 API가 있는지 확인)')
        return 1
    print(f'성공: 건물 {n}동 받음 — 건물 노후도 · 정비구역 카드도 만들 수 있어요')
    return 0


def blob_tip(a, b):
    """두 그림(표시 없음 a · 있음 b)의 차이 픽셀 덩어리 → (가운데 x, 맨 아래 y) = 표시 끝."""
    from PIL import Image, ImageChops
    A = Image.open(io.BytesIO(a)).convert('RGB')
    B = Image.open(io.BytesIO(b)).convert('RGB')
    if A.size != B.size:
        return None
    d = ImageChops.difference(A, B).convert('L').point(lambda v: 255 if v > 60 else 0)
    box = d.getbbox()
    if not box:
        return None
    return (box[0] + box[2]) / 2, box[3] - 1


def check_naver(prov):
    level, W, H = 16, 512, 512
    c = CITY_HALL
    p = (c[0] + 100 / 110574, c[1] + 150 / (111320 * math.cos(math.radians(c[0]))))   # 북쪽 100m · 동쪽 150m
    base = os.environ.get('NAVER_MAP_BASE') or basemap.NAVER_BASE
    import urllib.parse

    def url(markers=None):
        q = {'w': W, 'h': H, 'center': f'{c[1]:.7f},{c[0]:.7f}', 'level': level, 'scale': 1, 'format': 'png', 'maptype': 'basic', 'lang': 'ko'}
        if markers:
            q['markers'] = markers
        return base + '?' + urllib.parse.urlencode(q)
    print(f'① 네이버 그림 1장 (서울시청 근처, level {level}, {W}x{H})')
    try:
        a = basemap.get(url(), basemap.naver_headers(prov), prov)
    except basemap.MapFail as e:
        return fail(prov, e)
    print(f'   성공: 200 · {basemap.mime_of(a)} · {img_size(a)} · {kb(a)}')
    print('② 중심에서 동쪽 150m · 북쪽 100m에 표시를 찍은 그림')
    try:
        b = basemap.get(url(f'type:d|size:mid|pos:{p[1]:.7f} {p[0]:.7f}'), basemap.naver_headers(prov), prov)
    except basemap.MapFail as e:
        return fail(prov, e)
    try:
        tip = blob_tip(a, b)
    except ImportError:
        print('   Pillow가 없어 표시 위치를 재지 못했어요 (pip install pillow)')
        return 1
    if not tip:
        print('   그림에서 표시를 찾지 못했어요 — 두 그림을 눈으로 비교해 주세요')
        return 1
    res = []
    for k in range(-3, 4):          # level = zoom + k 라고 보면 표시가 있어야 할 자리
        z = level - k
        cx, cy = basemap.world_px(*c, z)
        px, py = basemap.world_px(*p, z)
        ex, ey = W / 2 + px - cx, H / 2 + py - cy
        res.append((math.hypot(tip[0] - ex, tip[1] - ey), k, ex, ey))
    err, k, ex, ey = min(res)
    print(f'   표시 끝 {tip[0]:.0f},{tip[1]:.0f}px · 예상(level=zoom{"+" if k >= 0 else ""}{k}) {ex:.0f},{ey:.0f}px')
    if err > 12:
        print(f'   어느 확대 단계와도 맞지 않아요 (가장 가까운 오차 {err:.0f}px) — 그림을 눈으로 확인해 주세요')
        return 1
    if k == basemap.NAVER_LEVEL_OFFSET:
        print(f'확대 단계 일치: 오차 {err:.1f} px (NAVER_LEVEL_OFFSET = {k} 그대로)')
        return 0
    print(f'level과 zoom이 {k}만큼 다름 → scripts/basemap.py의 NAVER_LEVEL_OFFSET을 {k}로 (지금 {basemap.NAVER_LEVEL_OFFSET}) · 오차 {err:.1f} px')
    return 2


def main():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8')
        except AttributeError:
            pass
    want = sys.argv[1] if len(sys.argv) > 1 else None
    if want not in (None, 'vworld', 'naver'):
        print(__doc__)
        sys.exit(1)
    prov = basemap.pick(want)
    if prov is None:
        print(('브이월드 키(VWORLD_KEY 또는 map_config.py)' if want == 'vworld' else '네이버 키(NAVER_MAP_CLIENT_ID · NAVER_MAP_CLIENT_SECRET)' if want == 'naver'
               else '지도 키') + '가 없어요 — 키를 넣고 새 대화에서 다시 돌려 주세요')
        sys.exit(1)
    try:
        code = check_vworld(prov) if prov.name == 'vworld' else check_naver(prov)
    except Exception as e:          # 키가 들어간 메시지가 나오지 않게
        print('실패: ' + prov.mask(f'{type(e).__name__}: {e}')[:200])
        code = 1
    sys.exit(code)


if __name__ == '__main__':
    main()
