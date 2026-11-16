"""보고서 화면이 브이월드 타일을 바로 불러오는 배경 · [저장] 때 그림 넣기 (가짜 타일 — 실제 서버에 요청하지 않는다).

Claude의 실행 환경(해외 서버)에서는 브이월드에 접속할 수 없어 빌드 때 지도 그림을 못 넣는다.
그래서 그림이 없으면 보고서를 연 브라우저가 타일을 불러오고, [저장]하면 그 브라우저가 그림으로 만들어 파일에 넣는다.
"""
import io, json, math, os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), 'scripts')
try:
    from PIL import Image
    from playwright.sync_api import sync_playwright
    HAVE = True
except ImportError:
    HAVE = False

LAT, LNG = 37.551234, 126.971234
DATA = {
    'meta': {'kind': '물건추천', 'type': '아파트', 'title': '가짜동 가짜아파트 101호', 'author': '테스트', 'generatedAt': '2000-01-01 00:00'},
    'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000, 'address': '서울 가짜구 가짜동 1-1', 'lat': LAT, 'lng': LNG},
    'location': {'map': {'markers': [{'lat': 37.5531, 'lng': 126.9741, 'label': '가짜역', 'kind': 'station'}]}},
    'region': {'ageMap': False, 'zoneMap': False, 'map': {'markers': [{'lat': 37.5601, 'lng': 126.9801, 'label': '가짜개발', 'kind': 'issue'}]}},
    'market': {'map': {'view': 'card', 'markers': [{'lat': 37.5521, 'lng': 126.9701, 'label': '가짜 1층', 'kind': 'rent', 'note': '1,000/50'},
                                                    {'lat': 37.5501, 'lng': 126.9731, 'label': '가짜 2층', 'kind': 'sale', 'note': '2억'}]}},
    'conclusion': {'c1': ''},
}


def world_px(lat, lng, z):
    n = 256 * 2 ** z
    s = math.sin(math.radians(lat))
    return (lng + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def tile_png(x, y):
    """타일마다 다른 색 (x · y 번호를 색에 담는다) → 그림에서 어느 타일이 어디에 놓였는지 잴 수 있다"""
    buf = io.BytesIO()
    Image.new('RGB', (256, 256), ((x * 37) % 256, (y * 53) % 256, 128)).save(buf, 'PNG')
    return buf.getvalue()


@unittest.skipUnless(HAVE, 'playwright · pillow 필요')
class TestLiveTiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        src = os.path.join(cls.d, 'data.json')
        with open(src, 'w', encoding='utf-8') as f:
            json.dump(DATA, f, ensure_ascii=False)
        cls.html = os.path.join(cls.d, 'a.html')
        # 지도 그림 없이 만든 보고서 = Claude 실행 환경에서 만든 보고서
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_report.py'), src, cls.html, '--no-snapshot', '--map-provider', 'google'],
                           capture_output=True, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        assert r.returncode == 0, r.stderr.decode('utf-8', 'replace')
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        shutil.rmtree(cls.d, ignore_errors=True)

    def page(self, width=1280, tiles=True):
        pg = self.browser.new_page(viewport={'width': width, 'height': 900}, accept_downloads=True)
        self.reqs, self.errors = [], []
        pg.on('pageerror', lambda e: self.errors.append(str(e)))

        def route(r):
            u = r.request.url
            m = re.match(r'https://xdworld\.vworld\.kr/2d/(Base|Satellite)/service/(\d+)/(\d+)/(\d+)\.(png|jpeg)$', u)
            if m and tiles:
                self.reqs.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))))
                return r.fulfill(status=200, content_type='image/png', headers={'Access-Control-Allow-Origin': '*'}, body=tile_png(int(m.group(3)), int(m.group(4))))
            if u.startswith('http'):
                if m:
                    self.reqs.append((m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4))))
                return r.abort()
            return r.continue_()
        pg.route('**/*', route)
        pg.goto('file:///' + self.html.replace(os.sep, '/'))
        pg.wait_for_timeout(900)
        return pg

    def test_live_tiles_when_no_picture(self):
        pg = self.page()
        info = pg.evaluate("""() => ({vtile: document.querySelectorAll('.stack .vtile').length, iframe: document.querySelectorAll('.stack iframe.gmap').length,
          loaded: document.querySelectorAll('.stack .vtile img.leaflet-tile-loaded').length, down: window.__vtDown(),
          tabs: [...document.querySelectorAll('#s-location .srctabs .mtab')].map(b => b.textContent + (b.classList.contains('on') ? '*' : '')),
          copy: [...document.querySelectorAll('.map-copy')].map(e => e.textContent),
          pin: (() => { const st = document.querySelector('#s-location .stack'), r = st.getBoundingClientRect(), p = st.querySelector('.pin.self').getBoundingClientRect();
                        return [(p.left + p.width / 2) - (r.left + r.width / 2), (p.top + p.height / 2) - (r.top + r.height / 2)]; })()})""")
        pg.close()
        self.assertEqual(self.errors, [])
        self.assertEqual((info['iframe'], info['down']), (0, False), info)
        self.assertGreaterEqual(info['vtile'], 3, info)                     # 입지 · 지역 · 시세(종류별)
        self.assertGreater(info['loaded'], 6, info)
        self.assertEqual(info['tabs'], ['브이월드*', '구글'])
        self.assertTrue(all('브이월드' in c for c in info['copy']) and info['copy'], info)
        self.assertLess(abs(info['pin'][0]), 1.01)
        self.assertLess(abs(info['pin'][1]), 1.01)
        self.assertEqual({r[1] for r in self.reqs if r[0] == 'Base'} & {16, 14}, {16, 14})      # 입지 16 · 지역 14 확대 단계 그대로

    def test_google_tab_and_back(self):
        pg = self.page()
        pg.click('#s-location [data-act=map-src][data-v=google]')
        a = pg.evaluate("({iframe: !!document.querySelector('#s-location iframe.gmap'), vtile: !!document.querySelector('#s-location .vtile')})")
        pg.click('#s-location [data-act=map-src][data-v=img]')
        b = pg.evaluate("({iframe: !!document.querySelector('#s-location iframe.gmap'), vtile: !!document.querySelector('#s-location .vtile')})")
        pg.close()
        self.assertEqual((a['iframe'], a['vtile']), (True, False))
        self.assertEqual((b['iframe'], b['vtile']), (False, True))

    def test_falls_back_to_google_when_tiles_fail(self):
        pg = self.page(tiles=False)
        pg.wait_for_timeout(600)
        info = pg.evaluate("({vtile: document.querySelectorAll('.stack .vtile').length, iframe: document.querySelectorAll('.stack iframe.gmap').length, down: window.__vtDown()})")
        pg.close()
        self.assertEqual(self.errors, [])
        self.assertEqual((info['vtile'], info['down']), (0, True), info)
        self.assertGreaterEqual(info['iframe'], 3)

    def saved_data(self, pg, name):
        with pg.expect_download(timeout=30000) as dl:
            pg.click('[data-act="save"]')
        path = os.path.join(self.d, name)
        dl.value.save_as(path)
        pg.wait_for_timeout(400)
        with open(path, encoding='utf-8') as f:
            html = f.read()
        return path, json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S).group(1))

    def test_save_puts_pictures_in_the_file(self):
        for width in (1280, 390):          # 휴대폰에서 저장해도 PC · 슬라이드에서 쓸 크기로
            pg = self.page(width)
            path, D = self.saved_data(pg, f'saved_{width}.html')
            used = pg.evaluate("({bgimg: document.querySelectorAll('.stack .bgimg').length, vtile: document.querySelectorAll('.stack .vtile').length, toast: (document.querySelector('.toast') || {}).textContent || ''})")
            pg.close()
            self.assertEqual(self.errors, [])
            bg = {i: g for k in ('location', 'region', 'market') for i, g in ((D[k].get('map') or {}).get('bg') or {}).items()}
            self.assertEqual(sorted(bg), ['location', 'market', 'market-rent', 'market-sale', 'region'], width)
            for i, g in bg.items():
                self.assertEqual((g['by'], g['w'], g['scale'], g['type']), ('vworld', 988, 2, 'm'), i)
                self.assertEqual(g['h'], 640 if '-' in i else (480 if i == 'region' else 440), i)
                self.assertTrue(g['src'].startswith('data:image/jpeg;base64,'), i)
                self.assertEqual([round(g['center'][0], 6), round(g['center'][1], 6)], [LAT, LNG], i)
            self.assertEqual((bg['location']['zoom'], bg['region']['zoom']), (16, 14))
            self.assertIn('지도 그림 5장을 파일에 넣었어요', used['toast'])
            self.assertEqual(used['vtile'], 0, used)              # 저장한 뒤에는 그림으로 보인다
            # 그림 한가운데는 본건이 들어 있는 타일의 색 (타일을 제자리에 놓았는지)
            g = bg['location']
            import base64
            im = Image.open(io.BytesIO(base64.b64decode(g['src'].split(',', 1)[1]))).convert('RGB')
            self.assertEqual(im.size, (988 * 2, 440 * 2))
            cx, cy = world_px(LAT, LNG, 17)
            for dx, dy in ((0, 0), (-700, -300), (800, 350)):
                x, y = int((cx + dx) // 256), int((cy + dy) // 256)
                if min((cx + dx) % 256, 256 - (cx + dx) % 256, (cy + dy) % 256, 256 - (cy + dy) % 256) < 6:
                    continue                                       # 타일 경계 바로 옆은 재지 않는다
                r_, g_, b_ = im.getpixel((988 + dx, 440 + dy))
                self.assertLess(abs(r_ - (x * 37) % 256) + abs(g_ - (y * 53) % 256), 12, (dx, dy))
        # 저장본으로 다시 만들면 그 그림을 그대로 쓴다 (다시 받지 않는다 — Claude 실행 환경에서는 받을 수도 없다)
        out = os.path.join(self.d, 'again.html')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_all.py'), path, '--out', out, '--no-snapshot', '--map-provider', 'google'],
                           capture_output=True, env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        with open(out, encoding='utf-8') as f:
            D2 = json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>', f.read(), re.S).group(1))
        self.assertEqual(D2['location']['map']['bg']['location']['src'], D['location']['map']['bg']['location']['src'])

    def test_slides_say_when_map_background_is_missing(self):
        # Claude 실행 환경(인터넷 막힘)에서: 그림이 없는 보고서로 슬라이드를 만들면 안내 한 줄, [저장]한 파일로 만들면 안내 없음
        env = dict(os.environ, PYTHONIOENCODING='utf-8', MAP_OFFLINE='1')
        run = lambda src, out: subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_slides.py'), src, os.path.join(self.d, out)], capture_output=True, env=env)
        r = run(self.html, 'nopic.pptx')
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        self.assertIn('[안내] 슬라이드 지도', r.stderr.decode('utf-8', 'replace'))
        self.assertIn('[저장]', r.stderr.decode('utf-8', 'replace'))
        pg = self.page()
        path, D = self.saved_data(pg, 'for_slides.html')
        pg.close()
        r = run(path, 'pic.pptx')
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        self.assertNotIn('[안내] 슬라이드 지도', r.stderr.decode('utf-8', 'replace'))

    def test_save_works_offline(self):
        pg = self.page(tiles=False)
        path, D = self.saved_data(pg, 'offline.html')
        pg.close()
        self.assertEqual(self.errors, [])
        self.assertFalse(any(((D[k].get('map') or {}).get('bg')) for k in ('location', 'region', 'market')))      # 그림은 못 넣어도 저장은 된다


if __name__ == '__main__':
    unittest.main()
