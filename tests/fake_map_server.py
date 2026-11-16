"""가짜 지도 서버 — 브이월드 WMTS 타일 · 네이버 Static Map을 흉내 낸다 (시험 전용, 실제 서버에 요청하지 않는다).

그림에는 경위도 격자가 그려진다: 경도선 = 청록(0,255,255), 위도선 = 자홍(255,0,255), 간격 step(z) = 0.001° × 2^(16−z).
요청받은 center · level(네이버) 또는 z/x/y(브이월드)로 웹 메르카토르 위치를 계산해 그린다 → 핀과 격자가 맞는지 숫자로 잴 수 있다.

쓰는 법:
  srv = FakeMapServer(vworld_key='VW-FAKE', naver_id='NV-ID', naver_secret='NV-SECRET').start()
  env VWORLD_BASE = srv.vworld_base · NAVER_MAP_BASE = srv.naver_base
  srv.mode = 'ok' | '401' | '429' | '500' | 'slow' | 'notimage'   (모든 요청에 적용)
  srv.level_offset = 0  (네이버: 그림을 level − offset 확대 단계로 그린다 — 오프셋 점검 시험용)
  srv.requests → [(path, query dict, headers dict), …]
  srv.data = {'LT_C_SPBD': [GeoJSON feature, …], …}  (브이월드 2D 데이터 API /req/data — 레이어에 자료가 없으면 NOT_FOUND)
"""
import io, json, math, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw

CYAN, MAGENTA = (0, 255, 255), (255, 0, 255)


def world_px(lat, lng, z):
    n = 256 * 2 ** z
    s = math.sin(math.radians(lat))
    return (lng + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def latlng_of(x, y, z):
    n = 256 * 2 ** z
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n)))), x / n * 360 - 180


def step(z):
    return 0.001 * 2 ** (16 - z)


def draw_grid(W, H, left, top, z, label=True, sat=False):
    """화면 왼쪽 위가 세계 픽셀 (left, top)인 W×H 그림 — 확대 단계 z(256px 타일 기준) 좌표로 격자를 그린다."""
    im = Image.new('RGB', (W, H), (60, 70, 60) if sat else (246, 242, 232))
    d = ImageDraw.Draw(im)
    st = step(z)
    lat0, lng0 = latlng_of(left, top + H, z)
    lat1, lng1 = latlng_of(left + W, top, z)
    k = math.floor(lng0 / st)
    while k * st <= lng1:
        x = round(world_px(0, k * st, z)[0] - left)
        if 0 <= x < W:
            d.line([(x, 0), (x, H - 1)], fill=CYAN)
            if label and k % 4 == 0:
                d.text((x + 3, 3), f'{k * st:.4f}', fill=(0, 90, 110))
        k += 1
    k = math.floor(lat0 / st)
    while k * st <= lat1:
        y = round(world_px(k * st, 0, z)[1] - top)
        if 0 <= y < H:
            d.line([(0, y), (W - 1, y)], fill=MAGENTA)
            if label and k % 4 == 0:
                d.text((3, y + 2), f'{k * st:.4f}', fill=(120, 0, 120))
        k += 1
    return im


def png(im):
    b = io.BytesIO()
    im.save(b, 'PNG')
    return b.getvalue()


def jpg(im):
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=92)
    return b.getvalue()


class FakeMapServer:
    def __init__(self, vworld_key='VW-FAKE-KEY', naver_id='NV-FAKE-ID', naver_secret='NV-FAKE-SECRET'):
        self.vworld_key, self.naver_id, self.naver_secret = vworld_key, naver_id, naver_secret
        self.mode = 'ok'
        self.level_offset = 0
        self.slow = 3.0
        self.requests = []
        self.lock = threading.Lock()
        sq = lambda x, y, d=0.0002: {'type': 'Polygon', 'coordinates': [[[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]]]}
        self.data = {'LT_C_SPBD': [{'geometry': sq(126.9779, 37.5663), 'properties': {'gro_flo_co': '3', 'rd_nm': '가짜로', 'buld_no': '1'}},
                                   {'geometry': sq(126.9783, 37.5663), 'properties': {'gro_flo_co': '5', 'rd_nm': '가짜로', 'buld_no': '3'}}]}
        srv = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def handle(self):
                try:
                    super().handle()
                except OSError:
                    pass

            def send(self, code, body, ctype):
                self.send_response(code)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:         # 시간 초과 시험에서 받는 쪽이 먼저 끊은 경우
                    pass

            def do_GET(self):
                u = urllib.parse.urlparse(self.path)
                q = dict(urllib.parse.parse_qsl(u.query))
                with srv.lock:
                    srv.requests.append((u.path, q, {k.lower(): v for k, v in self.headers.items()}))
                m = srv.mode
                if m == 'slow':
                    time.sleep(srv.slow)
                if m in ('401', '429', '500'):      # 오류 본문에 요청 경로 · 헤더를 되돌려 준다 → 키 가리기 시험
                    echo = f'{{"id":"{self.headers.get("x-ncp-apigw-api-key-id", "")}","key":"{self.headers.get("x-ncp-apigw-api-key", "")}","path":"{self.path}"}}'
                    return self.send(int(m), echo.encode(), 'application/json')
                if u.path.startswith('/req/wmts/1.0.0/'):
                    return self.vworld(u.path)
                if u.path == '/req/data':
                    return self.vdata(q)
                if u.path.startswith('/map-static/v2/raster'):
                    return self.naver(q)
                self.send(404, b'not found', 'text/plain')

            def vworld(self, path):
                parts = path.split('/')          # '', req, wmts, 1.0.0, KEY, layer, z, y, x.ext
                key, layer, z, y, x = parts[4], parts[5], int(parts[6]), int(parts[7]), int(parts[8].split('.')[0])
                if key != srv.vworld_key:
                    return self.send(200, f'<?xml version="1.0"?><error>INVALID_KEY {path}</error>'.encode(), 'text/xml')
                if srv.mode == 'notimage':
                    return self.send(200, f'<?xml version="1.0"?><error>LIMIT {path}</error>'.encode(), 'text/xml')
                im = draw_grid(256, 256, x * 256, y * 256, z, label=True, sat=layer == 'Satellite')
                ImageDraw.Draw(im).rectangle([0, 0, 255, 255], outline=(200, 200, 200))
                if layer == 'Satellite':
                    return self.send(200, jpg(im), 'image/jpeg')
                return self.send(200, png(im), 'image/png')

            def vdata(self, q):
                js = lambda o: self.send(200, json.dumps({'response': o}, ensure_ascii=False).encode('utf-8'), 'application/json')
                if q.get('key') != srv.vworld_key:
                    return js({'status': 'ERROR', 'error': {'level': 2, 'code': 'INVALID_KEY', 'text': '등록되지 않은 인증키입니다.'}})
                fs = srv.data.get(q.get('data')) or []
                if not fs:
                    return js({'status': 'NOT_FOUND'})
                js({'status': 'OK', 'record': {'total': str(len(fs)), 'current': str(len(fs))}, 'page': {'total': '1', 'current': '1', 'size': '1000'},
                    'result': {'featureCollection': {'type': 'FeatureCollection', 'features': fs}}})

            def naver(self, q):
                h = {k.lower(): v for k, v in self.headers.items()}
                if h.get('x-ncp-apigw-api-key-id') != srv.naver_id or h.get('x-ncp-apigw-api-key') != srv.naver_secret:
                    return self.send(401, b'{"error":{"errorCode":"200","message":"Authentication Failed"}}', 'application/json')
                if srv.mode == 'notimage':
                    return self.send(200, b'{"error":"x"}', 'application/json')
                w, hh, sc = int(q['w']), int(q['h']), int(q.get('scale', 1))
                lng, lat = map(float, q['center'].split(','))
                z = int(q['level']) - srv.level_offset
                zz = z + (1 if sc == 2 else 0)
                W, H = w * sc, hh * sc
                cx, cy = world_px(lat, lng, zz)
                left, top = cx - W / 2, cy - H / 2
                im = draw_grid(W, H, left, top, zz, sat=q.get('maptype') == 'satellite')
                for mk in [v for k, v in q.items() if k == 'markers']:
                    pos = dict(p.split(':', 1) for p in mk.split('|') if ':' in p).get('pos')
                    if pos:
                        mlng, mlat = map(float, pos.split())
                        px, py = world_px(mlat, mlng, zz)
                        px, py = px - left, py - top
                        ImageDraw.Draw(im).polygon([(px, py), (px - 7 * sc, py - 18 * sc), (px + 7 * sc, py - 18 * sc)], fill=(230, 0, 0))
                if q.get('format') == 'jpg':
                    return self.send(200, jpg(im), 'image/jpeg')
                return self.send(200, png(im), 'image/png')

        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.port = self.httpd.server_address[1]

    @property
    def vworld_base(self):
        return f'http://127.0.0.1:{self.port}/req/wmts/1.0.0'

    @property
    def naver_base(self):
        return f'http://127.0.0.1:{self.port}/map-static/v2/raster'

    def start(self):
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


if __name__ == '__main__':      # 손으로 볼 때: python tests/fake_map_server.py → 주소를 출력하고 계속 돈다
    s = FakeMapServer().start()
    print('VWORLD_BASE =', s.vworld_base)
    print('NAVER_MAP_BASE =', s.naver_base)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.stop()
