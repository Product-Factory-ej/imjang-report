#!/usr/bin/env python3
"""지도 배경 그림 받기 — 브이월드(WMTS 타일 이어 붙이기) · 네이버(Static Map 한 장).

build_report.py가 부른다. 보고서 화면(JS의 window.__mapPlan)이 지도마다 필요한 화면
{id, key, center:[위도, 경도], zoom, type:'m'|'k', w, h}을 알려 주면, 그 화면을 덮는 그림을 받아
S[key].map.bg[id] = {src, by, center, zoom, type, w, h, scale, at} 로 넣는다.

- 제공자: 환경변수 VWORLD_KEY 또는 map_config.VWORLD_DEFAULT_KEY가 있으면 브이월드(기본), 없고
  NAVER_MAP_CLIENT_ID · NAVER_MAP_CLIENT_SECRET이 있으면 네이버, 다 없으면 그림 없음.
- 그림이 없는 지도는 보고서 화면(template.html)이 브라우저에서 브이월드 타일을 바로 불러온다(안 되면 구글).
  브이월드는 해외 서버의 접속을 받지 않아(502), Claude의 실행 환경에서는 그림을 못 받는 것이 보통이다 — 그때는 [안내] 한 줄.
  --map-provider vworld|naver|google로 강제할 수 있다 (google이면 그림을 받지 않는다).
- 키는 환경변수 · map_config에서만 읽는다. 출력 · 오류 · 자료 어디에도 키를 쓰지 않는다(mask로 가린다).
- 어떤 실패도 예외로 빌드를 멈추지 않는다 — 그 지도만 구글로 남고 경고 한 줄.
- 접속 불가 · 시간 초과 · 키 거절처럼 서비스 전체가 안 되는 문제가 나면(STATE['down']) 남은 요청은 하지 않는다 —
  서버가 답하지 않을 때 지도마다 기다려 빌드가 몇 분씩 멈추지 않게. 건물 노후도 · 정비구역도 이 상태를 본다.
- 시험용: VWORLD_BASE · NAVER_MAP_BASE(가짜 서버 주소), MAP_TIMEOUT(초).
"""
import base64, concurrent.futures, datetime, http.client, io, math, os, socket, urllib.error, urllib.parse, urllib.request

VWORLD_BASE = 'https://api.vworld.kr/req/wmts/1.0.0'
NAVER_BASE = 'https://maps.apigw.ntruss.com/map-static/v2/raster'
NAVER_LEVEL_OFFSET = 0      # 네이버 level = 웹 메르카토르 zoom + 이 값 (실제 키로 check_map_key.py를 돌려 확인)
VWORLD_MAX_Z = 19           # 브이월드 Base · Satellite 최대 확대 단계
NAVER_MAX = 1024            # 네이버 w · h 최대
WORKERS = 6                 # 브이월드 타일 동시 요청 수
NAME = {'vworld': '브이월드', 'naver': '네이버'}
HOST = {'vworld': 'api.vworld.kr', 'naver': 'maps.apigw.ntruss.com'}


def timeout():
    try:
        return float(os.environ.get('MAP_TIMEOUT') or 10)
    except ValueError:
        return 10.0


class MapFail(Exception):
    """kind: key(키 거절) · net(접속 불가) · away(브이월드가 이 환경의 접속을 받지 않음) · busy(429 · 5xx) · timeout · bad(그림 아님 등) · nopil(그림 합치기 불가)"""

    def __init__(self, kind, detail='', body=''):
        super().__init__(kind)
        self.kind, self.detail, self.body = kind, detail, body      # body: 응답 본문 앞부분(키는 가림) — 점검 스크립트만 출력


# 이번 빌드에서 본 서비스 상태 — down: 남은 요청을 그만둘 이유(kind) · ok: 성공한 요청 수 · slow: 끝내 시간 초과한 요청 수
STATE = {'down': None, 'detail': '', 'ok': 0, 'slow': 0}


def is_down():
    return STATE['down']


def reset_state():
    STATE.update(down=None, detail='', ok=0, slow=0)


def trip(e):
    """끝내 실패한 요청 e가 서비스 전체 문제면 남은 요청을 그만두게 한다.
    성공한 요청이 이미 있으면 한두 번의 시간 초과 · 그림 아님은 그 지도만의 문제로 본다."""
    if STATE['down'] or e.kind not in ('net', 'timeout', 'key', 'nopil', 'away'):
        return
    if e.kind == 'timeout':
        STATE['slow'] += 1
        if STATE['ok'] and STATE['slow'] < 3:
            return
    if e.kind == 'key' and STATE['ok']:
        return
    STATE.update(down=e.kind, detail=e.detail)


class Provider:
    """제공자 이름과 비밀값. 비밀값은 repr · str에도 나오지 않는다."""

    def __init__(self, name, secrets):
        self.name, self._s = name, tuple(s for s in secrets if s)

    def __repr__(self):
        return f'<Provider {self.name}>'

    def mask(self, text):
        text = str(text)
        for s in self._s:
            for v in {s, urllib.parse.quote(s, safe=''), urllib.parse.quote(s)}:
                if v:
                    text = text.replace(v, '***')
        return text


def default_vworld_key():
    try:
        import map_config
        return (getattr(map_config, 'VWORLD_DEFAULT_KEY', '') or '').strip()
    except ImportError:
        return ''


def pick(force=None, env=None):
    """쓸 제공자 — 없으면 None. force: vworld · naver · google.
    순서: 환경변수 VWORLD_KEY > map_config.VWORLD_DEFAULT_KEY > 네이버 두 키 > 구글(None)."""
    env = os.environ if env is None else env
    vk = (env.get('VWORLD_KEY') or '').strip() or default_vworld_key()
    ni, ns = (env.get('NAVER_MAP_CLIENT_ID') or '').strip(), (env.get('NAVER_MAP_CLIENT_SECRET') or '').strip()
    if force == 'google':
        return None
    if force in (None, 'vworld') and vk:
        return Provider('vworld', [vk])
    if force in (None, 'naver') and ni and ns:
        return Provider('naver', [ni, ns])
    return None


# ── 좌표 ──
def world_px(lat, lng, z):
    """웹 메르카토르 픽셀 좌표 (256px 타일, 확대 단계 z) — Leaflet · 구글과 같은 식."""
    n = 256 * 2 ** z
    s = math.sin(math.radians(max(-85.05112878, min(85.05112878, lat))))
    return (lng + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def latlng_of(x, y, z):
    n = 256 * 2 ** z
    lng = x / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lat, lng


# ── 요청 ──
def is_image(b):
    return b[:8] == b'\x89PNG\r\n\x1a\n' or b[:3] == b'\xff\xd8\xff' or b[:6] in (b'GIF87a', b'GIF89a')


def mime_of(b):
    return 'image/png' if b[:4] == b'\x89PNG' else ('image/jpeg' if b[:2] == b'\xff\xd8' else 'image/gif')


def get(url, headers, prov, image=True):
    """(바이트)를 돌려준다. 실패하면 MapFail — detail에는 키가 가려진 짧은 이유만."""
    req = urllib.request.Request(url, headers=dict(headers, **{'User-Agent': 'imjang-report'}))
    try:
        with urllib.request.urlopen(req, timeout=timeout()) as r:
            body = r.read()
            code = r.status
    except urllib.error.HTTPError as e:
        try:
            head = e.read(300)
        except Exception:
            head = b''
        txt = prov.mask(head.decode('utf-8', 'replace')).replace('\n', ' ').strip()[:120]
        if e.code in (401, 403):
            raise MapFail('key', f'{e.code}', txt) from None
        if e.code == 429 or e.code >= 500:
            raise MapFail('busy', f'{e.code}', txt) from None
        raise MapFail('bad', f'{e.code}', txt) from None
    except (socket.timeout, TimeoutError):
        raise MapFail('timeout') from None
    except urllib.error.URLError as e:
        r = e.reason
        if isinstance(r, (socket.timeout, TimeoutError)) or 'timed out' in str(r):
            raise MapFail('timeout') from None
        raise MapFail('net', prov.mask(r)[:120]) from None
    except (ConnectionError, OSError, http.client.HTTPException) as e:      # 끊김 · 받다 만 응답도 접속 문제로
        if 'timed out' in str(e):
            raise MapFail('timeout') from None
        raise MapFail('net', prov.mask(type(e).__name__ + ': ' + str(e))[:120]) from None
    if image and not is_image(body):
        txt = prov.mask(body[:200].decode('utf-8', 'replace')).replace('\n', ' ').strip()[:120]
        # 브이월드는 키 오류를 200 + XML/JSON 본문으로 줄 수 있다 → 키 문제로 본다
        raise MapFail('key' if prov.name == 'vworld' else 'bad', f'{code} · 그림이 아님', txt)
    return body


# ── 네이버: 한 장 ──
def naver_url(c, w, h, z, kind, base=None):
    q = urllib.parse.urlencode({'w': w, 'h': h, 'center': f'{c[1]:.7f},{c[0]:.7f}', 'level': z + NAVER_LEVEL_OFFSET,
                                'scale': 2, 'format': 'jpg' if kind == 'k' else 'png8', 'maptype': 'satellite' if kind == 'k' else 'basic', 'lang': 'ko'})
    return (base or os.environ.get('NAVER_MAP_BASE') or NAVER_BASE) + '?' + q


def naver_headers(prov):
    return {'x-ncp-apigw-api-key-id': prov._s[0], 'x-ncp-apigw-api-key': prov._s[1]}


def fetch_naver(p, prov):
    w, h = min(NAVER_MAX, p['w']), min(NAVER_MAX, p['h'])
    body = get(naver_url(p['center'], w, h, p['zoom'], p['type']), naver_headers(prov), prov)
    scale = 2
    try:                    # 받은 그림 크기로 scale 확인 (PIL 없으면 2로 둔다)
        from PIL import Image
        iw = Image.open(io.BytesIO(body)).size[0]
        scale = 2 if iw >= w * 2 - 1 else 1
    except Exception:
        pass
    return body, w, h, scale


# ── 브이월드: 타일 이어 붙이기 ──
def vworld_tile_url(key, z, x, y, kind, base=None):
    layer, ext = ('Satellite', 'jpeg') if kind == 'k' else ('Base', 'png')
    return f'{(base or os.environ.get("VWORLD_BASE") or VWORLD_BASE).rstrip("/")}/{key}/{layer}/{z}/{y}/{x}.{ext}'


def get_retry(url, headers, prov, tries=3, image=True):
    """타일 하나는 가끔 늦거나 끊긴다 — 접속 오류 · 429/5xx는 두 번, 시간 초과는 한 번 더 시도한다(키 거절은 바로 실패).
    서비스 전체 문제가 이미 났으면(STATE['down']) 요청하지 않고 바로 실패한다."""
    for i in range(tries):
        if STATE['down']:
            raise MapFail(STATE['down'], STATE['detail'])
        try:
            body = get(url, headers, prov, image)
            STATE['ok'] += 1
            return body
        except MapFail as e:
            if e.kind not in ('timeout', 'net', 'busy') or i == tries - 1 or (e.kind == 'timeout' and i >= 1):
                if prov.name == 'vworld' and e.kind == 'busy' and not STATE['ok'] and str(e.detail).startswith('5'):
                    e = MapFail('away', e.detail, e.body)       # 첫 요청부터 5xx — 브이월드가 이 환경(해외 서버)의 접속을 받지 않는다
                trip(e)
                e.tripped = True
                raise e from None


def fetch_vworld(p, prov):
    canvas, w, h, scale = vworld_canvas(p, prov)
    return encode(canvas, p['type']), w, h, scale


def vworld_canvas(p, prov):
    """계획 p를 덮는 브이월드 타일을 이어 붙인 Pillow 그림 (canvas, css w, css h, scale). 건물 노후도 지도도 이걸 바탕으로 쓴다."""
    try:
        from PIL import Image
    except ImportError:
        raise MapFail('nopil') from None
    w, h, z = p['w'], p['h'], p['zoom']
    zz = z + 1 if z + 1 <= VWORLD_MAX_Z else z      # 한 단계 더 확대한 타일로 2배 선명한 그림
    scale = 2 ** (zz - z)
    W, H = w * scale, h * scale
    cx, cy = world_px(p['center'][0], p['center'][1], zz)
    left, top = round(cx - W / 2), round(cy - H / 2)
    xs = range(math.floor(left / 256), math.floor((left + W - 1) / 256) + 1)
    ys = range(math.floor(top / 256), math.floor((top + H - 1) / 256) + 1)
    jobs = [(x, y) for y in ys for x in xs]
    key = prov._s[0]
    canvas = Image.new('RGB', (W, H), (232, 237, 240))
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
        futs = {ex.submit(get_retry, vworld_tile_url(key, zz, x, y, p['type']), {}, prov): (x, y) for x, y in jobs}
        try:
            for f in concurrent.futures.as_completed(futs):
                x, y = futs[f]
                t = Image.open(io.BytesIO(f.result())).convert('RGB')      # 하나라도 실패하면 이 지도는 구글로 (부분 그림 금지)
                canvas.paste(t, (x * 256 - left, y * 256 - top))
        except Exception:
            for f in futs:
                f.cancel()
            raise
    return canvas, w, h, scale


def encode(im, kind):
    """위성은 JPEG 85. 일반 지도는 PNG 256색과 JPEG 85 중 작은 것 (글자가 많은 지도는 대개 PNG가 작고 선명)."""
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=85, optimize=True)
    jpg = buf.getvalue()
    if kind == 'k':
        return jpg
    buf = io.BytesIO()
    im.quantize(256, method=2).save(buf, 'PNG', optimize=True)
    png = buf.getvalue()
    return png if len(png) <= len(jpg) else jpg


# ── 계획 → 그림 ──
def same(g, p):
    """이미 있는 그림 g가 계획 p를 그대로 덮는가 (같은 중심 · 확대 · 종류, 크기는 같거나 크게)."""
    try:
        return (isinstance(g, dict) and isinstance(g.get('src'), str) and g['src']
                and abs(g['center'][0] - p['center'][0]) < 1e-6 and abs(g['center'][1] - p['center'][1]) < 1e-6
                and g['zoom'] == p['zoom'] and g.get('type', 'm') == p['type'] and g['w'] >= p['w'] and g['h'] >= p['h'])
    except (KeyError, TypeError, IndexError):
        return False


LIVE = '그 지도는 보고서를 브라우저로 열면 브이월드에서 바로 불러와요'      # 그림이 없을 때 보고서 화면이 하는 일 (template.html)
AWAY = ('브이월드는 해외 서버(Claude의 실행 환경 등)의 접속을 받지 않아요. 지도는 보고서를 브라우저로 열면 브이월드에서 바로 불러오고, '
        '[저장]을 누르면 파일에 들어가요. 건물 노후도 · 정비구역은 한국 인터넷에서 빌드할 때만 들어가요')


def warn_line(prov, kind, detail):
    n = NAME[prov.name]
    if prov.name == 'vworld' and kind in ('net', 'away'):       # 늘 있는 일이라 경고가 아니라 안내
        return f'[안내] 이 실행 환경에서는 브이월드에 접속할 수 없어요({str(detail)[:60] or "접속 불가"}) — {AWAY}'
    if kind == 'key':
        tip = ('키 유효기간(개발키는 만료일이 있어요) · 인증키의 서비스 URL · 활용 API 설정을 확인하세요' if prov.name == 'vworld'
               else '지침의 키 · 콘솔의 Static Map 사용 설정 · 키 유효기간을 확인하세요')
        return f'[경고] {n} 지도 키가 거절됐어요({detail}) — {tip}'
    if kind == 'net':
        return f'[경고] {n} 지도 서버에 접속하지 못했어요({str(detail)[:60]}) — {LIVE}'
    if kind == 'timeout':
        return f'[경고] {n} 지도 서버가 {timeout():.0f}초 안에 답하지 않았어요 — {LIVE}'
    if kind == 'busy':
        return f'[경고] {n} 지도 서버가 바쁘거나 사용량을 넘었어요({detail}) — {LIVE}'
    if kind == 'nopil':
        return f'[경고] 브이월드 타일을 합치려면 Pillow가 필요해요 (pip install pillow) — {LIVE}'
    return f'[경고] {n} 지도 그림을 받지 못했어요({detail}) — {LIVE}'


def fill(data, plan, prov, today=None):
    """계획대로 그림을 받아 data에 넣는다. (받은 수, 그대로 둔 수, 실패 수, 경고 줄들)을 돌려준다. 예외를 내지 않는다."""
    today = today or datetime.date.today().isoformat()
    got = kept = failed = 0
    warns = []
    ids = {}
    for p in plan:
        ids.setdefault(p['key'], set()).add(p['id'])
    for p in plan:
        D = data.get(p['key'])
        if not isinstance(D, dict):                     # "location": null 같은 자료도 견딘다
            D = data[p['key']] = {}
        M = D.get('map')
        if not isinstance(M, dict):
            M = D['map'] = {}
        bg = M.get('bg') if isinstance(M.get('bg'), dict) else {}
        if same(bg.get(p['id']), p):
            kept += 1
            continue
        if STATE['down']:                               # 서비스 전체 문제 — 남은 지도는 요청하지 않는다 (경고는 이미 한 줄)
            failed += 1
            continue
        try:
            body, w, h, scale = (fetch_vworld if prov.name == 'vworld' else fetch_naver)(p, prov)
        except MapFail as e:
            if not getattr(e, 'tripped', False):        # get_retry를 거치지 않은 실패(네이버 · Pillow 없음)
                trip(e)
            failed += 1
            line = warn_line(prov, e.kind, e.detail)
            if line not in warns:
                warns.append(line)
            continue
        except Exception as e:      # 예상 못 한 오류도 빌드를 멈추지 않는다 (키는 가린다)
            failed += 1
            line = f'[경고] {NAME[prov.name]} 지도 그림을 만들지 못했어요({prov.mask(type(e).__name__ + ": " + str(e))[:120]}) — {LIVE}'
            if line not in warns:
                warns.append(line)
            continue
        bg[p['id']] = {'src': f'data:{mime_of(body)};base64,' + base64.b64encode(body).decode(), 'by': prov.name,
                       'center': [p['center'][0], p['center'][1]], 'zoom': p['zoom'], 'type': p['type'],
                       'w': w, 'h': h, 'scale': scale, 'at': today}
        M['bg'] = bg
        got += 1
    # 지금 계획에 없는 지도의 옛 그림은 뺀다 (보고서 용량이 쌓이지 않게) — 새로 받을 수 있을 때만
    for key in ('location', 'region', 'market'):
        M = (data.get(key) or {}).get('map') or {}
        if isinstance(M.get('bg'), dict):
            for i in [i for i in M['bg'] if i not in ids.get(key, set())]:
                del M['bg'][i]
            if not M['bg']:
                del M['bg']
    return got, kept, failed, warns
