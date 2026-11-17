"""지도 배경 그림(브이월드 · 네이버) 테스트 — 지어낸 자료와 가짜 지도 서버(tests/fake_map_server.py)만 쓴다.

실행: python -m unittest discover -s tests -p "test_basemap.py" -v
playwright · Pillow가 없으면 브라우저가 필요한 시험은 건너뛴다.
"""
import base64, json, os, re, shutil, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import basemap  # noqa: E402
import map_config  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    from fake_map_server import FakeMapServer
    HAVE = True
except ImportError:
    HAVE = False

VW, NID, NSEC, VDEF = 'VW-SECRET-ENV-7781', 'NV-ID-SECRET-4410', 'NV-PW-SECRET-9902', 'VW-SECRET-DEFAULT-5523'
SECRETS = (VW, NID, NSEC, VDEF)
LAT, LNG = 37.551234, 126.971234
FAKE = {
    'meta': {'kind': '물건추천', 'type': '빌라', 'title': '가짜동 가짜빌라 101호', 'author': '테스트', 'generatedAt': '2000-01-01 00:00'},
    'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000, 'address': '서울 가짜구 가짜동 1-1', 'lat': LAT, 'lng': LNG},
    'location': {'map': {'markers': [{'lat': 37.5531, 'lng': 126.9741, 'label': '가짜역', 'kind': 'station'}]}},
    'region': {'ageMap': False, 'zoneMap': False,   # 노후도 · 정비구역은 각자 테스트에서 (가짜 지도 서버에는 2D 데이터 API가 없다)
               'map': {'markers': [{'lat': 37.5601, 'lng': 126.9801, 'label': '가짜개발', 'kind': 'issue'}]}},
    'market': {'map': {'markers': [{'lat': 37.5521, 'lng': 126.9701, 'label': '가짜 1층', 'kind': 'rent', 'note': '1,000/50'},
                                   {'lat': 37.5501, 'lng': 126.9731, 'label': '가짜 2층', 'kind': 'sale', 'note': '2억'}]}},
    'conclusion': {'c1': ''},
}
KEY_ENV = ('VWORLD_KEY', 'NAVER_MAP_CLIENT_ID', 'NAVER_MAP_CLIENT_SECRET', 'VWORLD_BASE', 'NAVER_MAP_BASE', 'MAP_TIMEOUT')


def report_data(path):
    with open(path, encoding='utf-8') as f:
        html = f.read()
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1).replace('<\\/', '</'))


def bg_of(data):
    return {k: sorted(((data.get(k) or {}).get('map') or {}).get('bg', {})) for k in ('location', 'region', 'market')}


class TestPick(unittest.TestCase):
    def setUp(self):
        self.old = map_config.VWORLD_DEFAULT_KEY

    def tearDown(self):
        map_config.VWORLD_DEFAULT_KEY = self.old

    def test_order(self):
        map_config.VWORLD_DEFAULT_KEY = ''
        both = {'VWORLD_KEY': VW, 'NAVER_MAP_CLIENT_ID': NID, 'NAVER_MAP_CLIENT_SECRET': NSEC}
        self.assertIsNone(basemap.pick(env={}))
        self.assertEqual(basemap.pick(env=both).name, 'vworld')
        self.assertEqual(basemap.pick(env={'NAVER_MAP_CLIENT_ID': NID, 'NAVER_MAP_CLIENT_SECRET': NSEC}).name, 'naver')
        self.assertIsNone(basemap.pick(env={'NAVER_MAP_CLIENT_ID': NID}))                 # 둘 다 있어야
        self.assertEqual(basemap.pick('naver', env=both).name, 'naver')
        self.assertIsNone(basemap.pick('google', env=both))

    def test_default_key(self):
        map_config.VWORLD_DEFAULT_KEY = VDEF
        p = basemap.pick(env={'NAVER_MAP_CLIENT_ID': NID, 'NAVER_MAP_CLIENT_SECRET': NSEC})
        self.assertEqual((p.name, p._s), ('vworld', (VDEF,)))                               # 기본 키 > 네이버
        self.assertEqual(basemap.pick(env={'VWORLD_KEY': VW})._s, (VW,))                     # 환경변수 > 기본 키
        self.assertIsNone(basemap.pick('google', env={}))
        self.assertNotIn(VDEF, repr(p) + str(p))

    def test_mask(self):
        p = basemap.Provider('naver', [NID, NSEC])
        self.assertEqual(p.mask(f'a {NID} b {NSEC}'), 'a *** b ***')

    def test_same(self):
        g = {'src': 'data:image/png;base64,xx', 'center': [LAT, LNG], 'zoom': 16, 'type': 'm', 'w': 988, 'h': 440}
        p = {'center': [LAT, LNG], 'zoom': 16, 'type': 'm', 'w': 988, 'h': 440}
        self.assertTrue(basemap.same(g, p))
        self.assertFalse(basemap.same(g, dict(p, zoom=17)))
        self.assertFalse(basemap.same(g, dict(p, type='k')))
        self.assertFalse(basemap.same(g, dict(p, center=[LAT + 0.0001, LNG])))
        self.assertFalse(basemap.same(g, dict(p, w=1000)))


@unittest.skipUnless(HAVE, 'playwright · Pillow 필요')
class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = FakeMapServer(vworld_key=VW, naver_id=NID, naver_secret=NSEC).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, 'data.json')
        with open(self.data, 'w', encoding='utf-8') as f:
            json.dump(FAKE, f, ensure_ascii=False)
        self.srv.mode, self.srv.requests = 'ok', []
        self.outputs = []

    def tearDown(self):
        # 모든 시험에서: 키가 출력 · 오류 · HTML 어디에도 없어야 한다
        for name, text in self.outputs:
            for s in SECRETS:
                self.assertNotIn(s, text, f'{name}에 키가 나왔어요')
        for fn in os.listdir(self.d):
            p = os.path.join(self.d, fn)
            if os.path.isfile(p):
                with open(p, 'rb') as f:
                    b = f.read()
                for s in SECRETS:
                    self.assertNotIn(s.encode(), b, f'{fn}에 키가 들어갔어요')
        shutil.rmtree(self.d, ignore_errors=True)

    def env(self, **kw):
        e = {k: v for k, v in os.environ.items() if k not in KEY_ENV}
        e.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1', VWORLD_BASE=self.srv.vworld_base, NAVER_MAP_BASE=self.srv.naver_base)
        e.update(kw)
        return e

    def report(self, out='a.html', env=None, default='', args=('--no-snapshot',), data=None):
        """build_report.py를 map_config.VWORLD_DEFAULT_KEY를 바꾼 채로 돌린다 (기본 키가 실제 키여도 시험이 실제 서버로 가지 않게)."""
        out = os.path.join(self.d, out)
        code = ('import sys; sys.path.insert(0, %r); import map_config; map_config.VWORLD_DEFAULT_KEY = %r; '
                'import build_report; sys.argv = ["build_report.py"] + %r; build_report.main()') % (SCRIPTS, default, [data or self.data, out] + list(args))
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, env=env or self.env())
        o, e = r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')
        self.outputs += [('stdout', o), ('stderr', e)]
        return r.returncode, o, e, out

    def build_all(self, *args, env=None):
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_all.py')] + list(args), capture_output=True, env=env or self.env(VWORLD_KEY=VW))
        o, e = r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')
        self.outputs += [('build_all stdout', o), ('build_all stderr', e)]
        return r.returncode, o, e

    # ① 키 없음 → 구글 · 종료 코드 0 · 안내 한 줄
    def test_no_key_google(self):
        code, o, e, out = self.report()
        self.assertEqual(code, 0, e)
        self.assertIn('[안내] 지도 키가 없어 지도 그림을 넣지 않았어요', e)
        self.assertEqual(len([l for l in e.splitlines() if '지도' in l]), 1)
        self.assertEqual(bg_of(report_data(out)), {'location': [], 'region': [], 'market': []})
        self.assertEqual(self.srv.requests, [])

    def test_force_google(self):
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW), args=('--no-snapshot', '--map-provider', 'google'))
        self.assertEqual((code, self.srv.requests), (0, []))
        self.assertNotIn('지도', e)

    # ② 정상 → 그림이 들어가고 화면에서 iframe 대신 그림 · 핀과 그림 가운데가 맞음
    def check_browser(self, out):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': 1280, 'height': 900})
            pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            pg.goto('file:///' + out.replace('\\', '/'))
            res = pg.evaluate("""() => ['location', 'region', 'market'].map(k => {
              const st = document.getElementById('map-' + k).parentElement, r = st.getBoundingClientRect(), img = st.querySelector('.bgimg img');
              const self = [...st.querySelectorAll('.pin.self')].map(x => x.getBoundingClientRect())[0];
              const ir = img && img.getBoundingClientRect();
              return {k, iframe: !!st.querySelector('iframe'), img: !!img,
                imgdx: ir ? (ir.left + ir.width / 2) - (r.left + r.width / 2) : null, imgdy: ir ? (ir.top + ir.height / 2) - (r.top + r.height / 2) : null,
                pindx: self ? (self.left + self.width / 2) - (r.left + r.width / 2) : null, pindy: self ? (self.top + self.height / 2) - (r.top + r.height / 2) : null,
                copy: st.closest('.mapbox').querySelector('.map-copy') ? st.closest('.mapbox').querySelector('.map-copy').textContent : ''};
            })""")
            # 편집 모드: 지도 그림이면 [위치 보정]은 숨고, 확대(+)를 누르면 그림 대신 브이월드 타일을 바로 불러온다
            # (이 시험은 인터넷을 막아 두었으므로 타일을 못 받고 곧 구글 지도로 바뀐다)
            pg.click('[data-act=edit]')
            nudge = pg.evaluate("getComputedStyle(document.querySelector('#s-location .nudge')).display")
            pg.click('#s-location [data-act=g-zoom][data-d="1"]')
            first = pg.evaluate("({img: !!document.querySelector('#s-location .bgimg'), live: !!document.querySelector('#s-location .vtile, #s-location iframe.gmap')})")
            pg.wait_for_timeout(700)
            after = pg.evaluate("({iframe: !!document.querySelector('#s-location iframe.gmap'), vtile: !!document.querySelector('#s-location .vtile'), down: window.__vtDown()})")
            b.close()
        self.assertEqual(nudge, 'none')
        self.assertEqual((first['img'], first['live']), (False, True))
        self.assertEqual((after['iframe'], after['vtile'], after['down']), (True, False, True))
        for m in res:
            self.assertTrue(m['img'] and not m['iframe'], m)
            for v in ('imgdx', 'imgdy', 'pindx', 'pindy'):
                self.assertLess(abs(m[v]), 1.01, m)
        return res

    def test_vworld_ok(self):
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW))
        self.assertEqual(code, 0, e)
        self.assertIn('지도 그림: 브이월드 3장 받음', o)
        data = report_data(out)
        self.assertEqual(bg_of(data), {'location': ['location'], 'region': ['region'], 'market': ['market']})
        g = data['location']['map']['bg']['location']
        self.assertEqual((g['by'], g['zoom'], g['type'], g['scale'], g['center']), ('vworld', 16, 'm', 2, [LAT, LNG]))
        self.assertTrue(g['src'].startswith('data:image/'))
        zs = {int(p.split('/')[6]) for p, q, h in self.srv.requests}
        self.assertEqual(zs, {17, 15, 18})          # 확대 16 · 14 · 17 → 한 단계 더 확대한 타일(2배 선명)
        self.assertTrue(all(f'/{VW}/Base/' in p for p, q, h in self.srv.requests))
        res = self.check_browser(out)
        self.assertEqual(res[0]['copy'], '지도 © 국토교통부 브이월드')

    def test_default_key_used(self):
        srv2 = FakeMapServer(vworld_key=VDEF).start()
        try:
            code, o, e, out = self.report(env=self.env(VWORLD_BASE=srv2.vworld_base), default=VDEF)
            self.assertEqual(code, 0, e)
            self.assertIn('브이월드 3장 받음', o)
            self.assertTrue(srv2.requests and all(f'/{VDEF}/' in p for p, q, h in srv2.requests))
        finally:
            srv2.stop()

    # ⑥ 네이버 요청 헤더 · 인자
    def test_naver_ok_params(self):
        code, o, e, out = self.report(env=self.env(NAVER_MAP_CLIENT_ID=NID, NAVER_MAP_CLIENT_SECRET=NSEC))
        self.assertEqual(code, 0, e)
        self.assertIn('지도 그림: 네이버 3장 받음', o)
        self.assertEqual(len(self.srv.requests), 3)
        for path, q, h in self.srv.requests:
            self.assertEqual((h['x-ncp-apigw-api-key-id'], h['x-ncp-apigw-api-key']), (NID, NSEC))
            lng, lat = map(float, q['center'].split(','))
            self.assertAlmostEqual(lng, LNG, 6)            # 경도, 위도 순서
            self.assertAlmostEqual(lat, LAT, 6)
            self.assertLessEqual(int(q['w']), 1024)
            self.assertLessEqual(int(q['h']), 1024)
            self.assertEqual((q['scale'], q['maptype'], q['format']), ('2', 'basic', 'png8'))
            for s in SECRETS:
                self.assertNotIn(s, path + json.dumps(q))      # 키는 주소에 넣지 않는다 (헤더로만)
        self.assertEqual(sorted(q['level'] for p, q, h in self.srv.requests), ['14', '16', '17'])
        data = report_data(out)
        self.assertEqual(data['location']['map']['bg']['location']['scale'], 2)
        res = self.check_browser(out)
        self.assertEqual(res[0]['copy'], '지도 © NAVER')

    # ③ 실패 → 경고 · 종료 코드 0 · 그림 없음
    def fail_case(self, env, want):
        code, o, e, out = self.report(env=env)
        self.assertEqual(code, 0, e)
        self.assertIn(want, e)
        self.assertNotIn('Traceback', e)
        self.assertEqual(bg_of(report_data(out)), {'location': [], 'region': [], 'market': []})
        return e

    def test_vworld_401(self):
        self.srv.mode = '401'
        self.fail_case(self.env(VWORLD_KEY=VW), '[경고] 브이월드 지도 키가 거절됐어요(401')

    def test_vworld_xml_200(self):
        e = self.fail_case(self.env(VWORLD_KEY='VW-SECRET-WRONG-1'), '[경고] 브이월드 지도 키가 거절됐어요(200 · 그림이 아님)')
        self.assertNotIn('VW-SECRET-WRONG-1', e)
        self.assertIn('유효기간', e)
        self.assertEqual(len([l for l in e.splitlines() if l.startswith('[경고]')]), 1)   # 같은 경고는 한 줄만

    def test_naver_401_masked(self):
        self.srv.mode = '401'
        self.fail_case(self.env(NAVER_MAP_CLIENT_ID=NID, NAVER_MAP_CLIENT_SECRET=NSEC), '[경고] 네이버 지도 키가 거절됐어요(401)')

    def test_busy(self):
        self.srv.mode = '429'
        self.fail_case(self.env(NAVER_MAP_CLIENT_ID=NID, NAVER_MAP_CLIENT_SECRET=NSEC), '[경고] 네이버 지도 서버가 바쁘거나 사용량을 넘었어요(429)')

    def test_unreachable(self):
        e = self.fail_case(self.env(VWORLD_KEY=VW, VWORLD_BASE='http://127.0.0.1:9/req/wmts/1.0.0'), '[안내] 이 실행 환경에서는 브이월드에 접속할 수 없어요')
        self.assertIn('브라우저로 열면 브이월드에서 바로 불러오고', e)
        self.assertEqual(len([l for l in e.splitlines() if l.startswith('[안내]')]), 1)   # 같은 안내는 한 줄만
        self.assertEqual([l for l in e.splitlines() if l.startswith('[경고]')], [])       # 늘 있는 일이라 경고가 아니다

    def test_vworld_blocks_this_environment(self):
        # 브이월드가 해외 서버의 접속에 502를 준다(Claude 실행 환경) → 안내 한 줄, 남은 지도 · 노후도 · 정비구역은 요청하지 않는다
        self.srv.mode = '500'
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW), data=self.all_on())
        self.assertEqual(code, 0, e)
        self.assertIn('[안내] 이 실행 환경에서는 브이월드에 접속할 수 없어요(500)', e)
        self.assertEqual(len([l for l in e.splitlines() if l.startswith('[')]), 1, e)
        self.assertLessEqual(len(self.srv.requests), 3 * basemap.WORKERS)
        self.assertEqual([r for r in self.srv.requests if r[0] == '/req/data'], [])
        self.assertEqual(bg_of(report_data(out)), {'location': [], 'region': [], 'market': []})

    def test_timeout(self):
        self.srv.mode, self.srv.slow = 'slow', 2.5
        self.fail_case(self.env(NAVER_MAP_CLIENT_ID=NID, NAVER_MAP_CLIENT_SECRET=NSEC, MAP_TIMEOUT='1'), '[경고] 네이버 지도 서버가 1초 안에 답하지 않았어요')

    def all_on(self):
        """노후도 · 정비구역도 켠 자료 파일"""
        data = json.loads(json.dumps(FAKE))
        del data['region']['ageMap'], data['region']['zoneMap']
        p = os.path.join(self.d, 'all.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        return p

    def test_timeout_stops_early(self):
        # 서버가 답하지 않으면 첫 지도에서 그만둔다 — 지도마다 · 노후도 · 정비구역마다 기다려 빌드가 몇 분씩 멈추지 않게
        self.srv.mode, self.srv.slow = 'slow', 2.5
        t = time.time()
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW, MAP_TIMEOUT='1'), data=self.all_on())
        took = time.time() - t
        self.assertEqual(code, 0, e)
        self.assertEqual(len([l for l in e.splitlines() if l.startswith('[경고]')]), 1, e)     # 경고는 한 줄 (노후도 · 정비구역이 또 내지 않는다)
        self.assertIn('답하지 않았어요', e)
        tiles = [r for r in self.srv.requests if r[0].startswith('/req/wmts/')]
        self.assertLessEqual(len(tiles), 2 * basemap.WORKERS, len(tiles))                      # 일꾼마다 많아야 2번 (한 번 다시 시도)
        self.assertEqual([r for r in self.srv.requests if r[0] == '/req/data'], [])             # 노후도 · 정비구역은 요청조차 하지 않는다
        self.assertLess(took, 25, took)

    # 정비구역 · 노후도: 데이터 API까지 가짜 서버로 끝에서 끝까지
    def test_zones_and_age(self):
        def sq(east, north, size=100):      # 본건에서 동쪽 east m · 북쪽 north m에 왼쪽 아래 꼭짓점이 있는 네모
            x0, y0, x1, y1 = LNG + east * 1.13e-5, LAT + north * 9.05e-6, LNG + (east + size) * 1.13e-5, LAT + (north + size) * 9.05e-6
            return {'type': 'Polygon', 'coordinates': [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
        keep = dict(self.srv.data)
        self.srv.data = {'LT_C_UPISUQ161': [{'geometry': sq(300, 0), 'properties': {'dgm_nm': '가짜9구역'}},
                                            {'geometry': sq(-50, -50), 'properties': {'dgm_nm': '가짜 생활권중심 지구단위계획구역'}},
                                            {'geometry': sq(900, 0), 'properties': {'dgm_nm': '가짜1 재정비촉진구역 지구단위계획구역'}}],
                         'LT_C_SPBD': [{'geometry': sq(-5, -5, 10), 'properties': {'gro_flo_co': '4', 'rd_nm': '가짜로', 'buld_no': '1'}},
                                       {'geometry': sq(30, 0, 10), 'properties': {'gro_flo_co': '3', 'rd_nm': '가짜로', 'buld_no': '3'}}],
                         'LT_C_BLDGINFO': [{'geometry': sq(30, 0, 10), 'properties': {'grnd_flr': '3', 'useapr_day': '19600101'}}]}      # 가짜 자료의 기준 연도는 2000년 → 40년
        try:
            code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW), data=self.all_on())
        finally:
            self.srv.data = keep
        self.assertEqual(code, 0, e)
        self.assertNotIn('[경고]', e)
        self.assertIn('정비구역: 반경 2km 2곳 · 가장 가까운 가짜9구역 300m', o)
        self.assertIn('건물 노후도: 2동 · 30년 이상 50%', o)
        R = report_data(out)['region']
        self.assertEqual([(z['no'], z['name'], z['kind']) for z in R['zones']['list']],
                         [(1, '가짜9구역', '정비구역'), (2, '가짜1 재정비촉진구역 지구단위계획구역', '재정비촉진')])
        self.assertEqual(R['zones']['total'], 2)
        self.assertTrue(R['zones']['src'].startswith('data:image/'))
        self.assertTrue(R['age']['src'].startswith('data:image/'))

    # ⑤ 저장본으로 다시 만들 때: 조건이 같으면 요청 0번, 확대를 바꾸면 그 지도만
    def test_rebuild(self):
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW))
        self.assertEqual(code, 0, e)
        first = report_data(out)
        self.srv.requests = []
        out2 = os.path.join(self.d, 'b.html')
        code, o, e = self.build_all(out, '--out', out2, '--no-snapshot')
        self.assertEqual(code, 0, e)
        self.assertEqual(self.srv.requests, [])
        self.assertIn('지도 그림: 브이월드 0장 받음 · 3장 그대로', o)
        second = report_data(out2)
        for k in ('location', 'region', 'market'):
            self.assertEqual(first[k]['map']['bg'][k]['src'], second[k]['map']['bg'][k]['src'])     # 다시 압축 · 축소 없이 그대로
        # 편집 모드에서 입지 지도 확대를 17로 바꿔 저장했다고 치고
        with open(out2, encoding='utf-8') as f:
            html = f.read()
        second['location']['map']['gzoom'] = 17
        payload = json.dumps(second, ensure_ascii=False).replace('</', '<\\/')
        html = re.sub(r'(<script id="report-data" type="application/json">)(.*?)(</script>)', lambda m: m.group(1) + payload + m.group(3), html, count=1, flags=re.S)
        with open(os.path.join(self.d, 'saved.html'), 'w', encoding='utf-8') as f:
            f.write(html)
        code, o, e = self.build_all(os.path.join(self.d, 'saved.html'), '--out', os.path.join(self.d, 'c.html'), '--no-snapshot')
        self.assertEqual(code, 0, e)
        self.assertIn('1장 받음 · 2장 그대로', o)
        self.assertEqual({int(p.split('/')[6]) for p, q, h in self.srv.requests}, {18})
        third = report_data(os.path.join(self.d, 'c.html'))
        self.assertEqual(third['location']['map']['bg']['location']['zoom'], 17)
        # 키 없이 다시 만들면 있던 그림은 그대로 · 안내 한 줄
        self.srv.requests = []
        code, o, e = self.build_all(os.path.join(self.d, 'c.html'), '--out', os.path.join(self.d, 'd.html'), '--no-snapshot', '--map-provider', 'vworld',
                                    env=self.env(VWORLD_KEY=''))
        self.assertEqual(code, 0, e)
        self.assertEqual(bg_of(report_data(os.path.join(self.d, 'd.html')))['location'], ['location'])

    # 저장본에서 그림을 파일로 풀었다가 다시 넣어도 바이트가 같다
    def test_extract_roundtrip(self):
        code, o, e, out = self.report(env=self.env(VWORLD_KEY=VW))
        import extract_data
        data, n = extract_data.extract(out, os.path.join(self.d, 'img'))
        self.assertEqual(n, 3)
        p = data['location']['map']['bg']['location']['src']
        self.assertTrue(os.path.isfile(p))
        import build_report
        build_report.embed_images(data, self.d)
        orig = report_data(out)['location']['map']['bg']['location']['src']
        self.assertEqual(data['location']['map']['bg']['location']['src'], orig)

    # ⑥' 점검 스크립트 (가짜 서버)
    def check(self, *args, env=None):
        code = ('import sys; sys.path.insert(0, %r); import map_config; map_config.VWORLD_DEFAULT_KEY = ""; '
                'sys.argv = ["check_map_key.py"] + %r; import runpy; runpy.run_path(%r, run_name="__main__")') % (SCRIPTS, list(args), os.path.join(SCRIPTS, 'check_map_key.py'))
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, env=env)
        o = r.stdout.decode('utf-8', 'replace') + r.stderr.decode('utf-8', 'replace')
        self.outputs.append(('check', o))
        return r.returncode, o

    def test_check_script(self):
        nenv = self.env(NAVER_MAP_CLIENT_ID=NID, NAVER_MAP_CLIENT_SECRET=NSEC)
        code, o = self.check('naver', env=nenv)
        self.assertEqual(code, 0, o)
        self.assertIn('확대 단계 일치: 오차', o)
        self.srv.level_offset = 1
        try:
            code, o = self.check('naver', env=nenv)
        finally:
            self.srv.level_offset = 0
        self.assertEqual(code, 2, o)
        self.assertIn('level과 zoom이 1만큼 다름 → scripts/basemap.py의 NAVER_LEVEL_OFFSET을 1로', o)
        code, o = self.check('vworld', env=self.env(VWORLD_KEY=VW))
        self.assertEqual(code, 0, o)
        self.assertIn('성공: 200 · image/png · 256x256', o)
        self.assertIn('성공: 건물 2동 받음', o)                       # 노후도 · 정비구역이 쓰는 데이터 API도 점검한다
        code, o = self.check('vworld', env=self.env(VWORLD_KEY='VW-SECRET-WRONG-2'))
        self.assertEqual(code, 1)
        self.assertNotIn('VW-SECRET-WRONG-2', o)
        self.assertIn('INVALID_KEY /req/wmts/1.0.0/***/Base/', o)          # 서버가 되돌려 준 주소 속 키는 가린다
        self.srv.mode = '401'
        code, o = self.check('naver', env=nenv)
        self.assertEqual(code, 1)
        self.assertIn('"id":"***","key":"***"', o)
        code, o = self.check(env=self.env())
        self.assertEqual(code, 1)
        self.assertIn('지도 키가 없어요', o)


if __name__ == '__main__':
    unittest.main()
