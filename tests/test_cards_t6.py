"""섹션 번호 · !!주황!! 형광펜 · 경매 낙찰 카드 지도 · 카드 많을 때(dense) · 카드 겹침 경고 · 낙찰 지도 슬라이드 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_cards_t6.py" -v
playwright가 없으면 브라우저가 필요한 시험은 건너뛴다. 지도 배경은 --map-provider google (그림을 받지 않는다 — 지도 서버에 요청하지 않는다).
"""
import copy, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
try:
    import playwright.sync_api  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False
try:
    import pptx  # noqa: F401
    HAVE_PPTX = True
except ImportError:
    HAVE_PPTX = False

LAT, LNG = 37.5, 127.0


def pin(kind, i, n=1, lines=None, dx=0.0):
    """본건 주변에 둥글게 핀을 놓는다 (i번째 / n개)."""
    import math
    a = 2 * math.pi * i / max(n, 1)
    return {'lat': round(LAT + 0.0025 * math.sin(a), 6), 'lng': round(LNG + 0.0035 * math.cos(a) + dx, 6), 'label': f'가짜 {i + 1}', 'kind': kind,
            'key': f'{i + 1}억 · ==5{i}%==', 'lines': lines if lines is not None else [f'99-{i} · !!2026.0{i % 9 + 1}!! · 입찰 1명', '++1층++ 10평 · ^^@1,000만^^'], 'note': f'가짜 사례 {i + 1}'}


def fake(markers=(), auctions=None, kind='물건추천', extra=False):
    d = {
        'meta': {'kind': kind, 'type': '근린상가', 'title': '가짜동 가짜상가 101호', 'author': '테스트', 'pinLabel': '가짜 본건'},
        'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000, 'lat': LAT, 'lng': LNG, 'address': '가짜시 가짜동 1'},
        'location': {'map': {'confirmed': True}},
        'market': {'map': {'view': 'card', 'markers': list(markers), 'headlineAuction': '가짜 낙찰가율 ==50%== (!!2026.07!!)'}},
        'conclusion': {'c1': ''},
    }
    if auctions:
        d['market']['auctions'] = auctions
    if extra:
        d['extraSections'] = [{'title': '가짜 상권', 'src': 'user', 'text': '가짜 내용'}]
    return d


CASES = {'title': '가짜동 낙찰 사례 (옥션원)', 'cols': ['매각일', '사건번호', '소재지 · 층 · 호'], 'rows': [['2026.07.14', '99-1', '가짜 1층 101호']],
         'selfKey': '가짜 1층', 'note': '가짜 노트', 'mapDup': True}
STATS = {'title': '가짜동 매각 통계 (옥션원)', 'cols': ['구분', '매각가율'], 'rows': [['최근 1년 (2건)', '50%']]}


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def build(self, data, name='a.html', snapshot=False):
        dp = os.path.join(self.d, name + '.json')
        with open(dp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
        out = os.path.join(self.d, name)
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        args = [sys.executable, os.path.join(SCRIPTS, 'build_report.py'), dp, out, '--map-provider', 'google'] + ([] if snapshot else ['--no-snapshot'])
        r = subprocess.run(args, capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        return out, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    def page(self, html, js, width=1280, before=None):
        """보고서를 열어 js(함수 식)의 결과를 돌려준다. 인터넷 요청은 막는다. 페이지 오류가 있으면 실패."""
        from playwright.sync_api import sync_playwright
        errs = []
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': width, 'height': 900})
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            pg.goto('file://' + os.path.abspath(html), wait_until='domcontentloaded')
            if before:
                pg.evaluate(before)
            res = pg.evaluate(js)
            b.close()
        self.assertEqual(errs, [], '페이지 스크립트 오류')
        return res


NOS = "() => [...document.querySelectorAll('.part-title')].map(e => e.querySelector('.no').textContent + ' ' + e.parentElement.id)"


@unittest.skipUnless(HAVE, 'playwright 필요')
class TestSectionNumbers(Tmp):
    def test_numbers_are_continuous_when_sections_missing(self):
        # 물건추천 · 건물 자료 · 추가 분석 없음 → 물건 현황(1-4) · 현장 사진(1-6) · 추가 분석(1-7) · 2번 묶음 전체가 없다
        html, _, _ = self.build(fake())
        nos = self.page(html, NOS)
        self.assertEqual(nos, ['1-1 s-overview', '1-2 s-location', '1-3 s-region', '1-4 s-rights', '1-5 s-market', '2-1 s-calc', '2-2 s-concl'])
        # 정적 미리보기도 같은 번호
        snap = self.page(html, "() => { const d = document.createElement('div'); d.innerHTML = window.__staticHTML(); return [...d.querySelectorAll('.part-title .no')].map(e => e.textContent); }")
        self.assertEqual(snap, [n.split()[0] for n in nos])

    def test_renumber_when_sections_appear_in_edit_mode(self):
        html, _, _ = self.build(fake(extra=True))
        nos = self.page(html, NOS, before="() => { document.querySelector('[data-act=edit]').click(); document.querySelector('[data-act=to-field]').click(); }")
        # 임장보고서로 바꾸면 현장 사진 · 부동산 조사 · 관리실 조사가 생겨 번호가 다시 매겨진다
        self.assertEqual(nos, ['1-1 s-overview', '1-2 s-location', '1-3 s-region', '1-4 s-rights', '1-5 s-photos', '1-6 s-extra', '1-7 s-market',
                               '2-1 s-brokers', '2-2 s-mgmt', '3-1 s-calc', '3-2 s-concl'])


@unittest.skipUnless(HAVE, 'playwright 필요')
class TestMarks(Tmp):
    def test_orange_date_mark_only_for_pairs(self):
        lines = ['실거래 !!2026-07!! · 1층', '주의!! 대항력', '!! 띄어 쓴 건 그대로 !!', '두 개 !!2026.01!! ~ !!2026.03!!']
        html, _, _ = self.build(fake([pin('sale', 0, 1, lines)]))
        r = self.page(html, "() => ({marks: [...document.querySelectorAll('#stack-market-sale mark.d')].map(m => m.textContent), lis: [...document.querySelectorAll('#stack-market-sale li')].map(l => l.textContent)})")
        self.assertEqual(r['marks'], ['2026-07', '2026.01', '2026.03'])
        self.assertEqual(r['lis'][0], '실거래 2026-07 · 1층')
        self.assertEqual(r['lis'][1], '주의!! 대항력')             # 짝이 없으면 그대로
        self.assertEqual(r['lis'][2], '!! 띄어 쓴 건 그대로 !!')   # 안쪽 양끝이 빈칸이면 형광펜 아님
        self.assertEqual(r['lis'][3], '두 개 2026.01 ~ 2026.03')

    def test_slides_unmark(self):
        import slide_data
        self.assertEqual(slide_data.unmark('==51%== · !!2026.07!! · ++1층++ · ^^@1,921만^^'), '51% · 2026.07 · 1층 · @1,921만')
        self.assertEqual(slide_data.unmark('주의!! 대항력'), '주의!! 대항력')
        self.assertEqual(slide_data.unmark(None), '')


CARDS = """() => [...document.querySelectorAll('.stack.cardmap')].map(st => ({id: st.id, dense: st.classList.contains('dense'),
  cards: st.querySelectorAll('.mcard').length, auc: st.querySelectorAll('.mcard.auction').length,
  title: st.previousElementSibling ? st.previousElementSibling.textContent : ''}))"""


@unittest.skipUnless(HAVE, 'playwright 필요')
class TestAuctionMap(Tmp):
    def test_auction_card_map_and_hidden_table(self):
        ms = [pin('rent', 0, 2), pin('auction', 0, 3), pin('auction', 1, 3), pin('auction', 2, 3)]
        html, _, _ = self.build(fake(ms, {'title': '인근 낙찰 사례 (옥션원)', 'src': 'auction', 'summary': STATS, 'cases': CASES}))
        maps = self.page(html, CARDS)
        auc = next(m for m in maps if m['id'] == 'stack-market-auction')
        self.assertEqual((auc['cards'], auc['auc'], auc['dense']), (3, 3, False))
        self.assertIn('경매 낙찰 사례', auc['title'])
        r = self.page(html, """() => ({head: (document.querySelector('#stack-market-auction .mhead') || {}).innerHTML || '',
          legend: document.querySelector('#s-market .legend-row').textContent,
          h4: [...document.querySelectorAll('#s-market h4')].map(h => h.textContent),
          hid: [...document.querySelectorAll('#s-market p.muted')].map(p => p.textContent).filter(t => /숨겼/.test(t)),
          col: getComputedStyle(document.querySelector('#stack-market-auction .mcard .no')).backgroundColor})""")
        self.assertIn('<mark class="y">50%</mark>', r['head'])
        self.assertIn('<mark class="d">2026.07</mark>', r['head'])
        self.assertIn('경매 낙찰', r['legend'])
        self.assertIn('가짜동 매각 통계 (옥션원)', r['h4'])          # 통계는 보이고
        self.assertNotIn('가짜동 낙찰 사례 (옥션원)', r['h4'])       # 지도에 나온 사례 표(mapDup)는 카드 보기에서 숨는다
        self.assertEqual(len(r['hid']), 1)
        self.assertEqual(r['col'], 'rgb(79, 70, 200)')                # --auc
        # 번호 보기 · 휴대폰 미리보기에서는 사례 표가 보인다
        snap = self.page(html, "() => { const d = document.createElement('div'); d.innerHTML = window.__staticHTML(); return [...d.querySelectorAll('#s-market h4')].map(h => h.textContent); }")
        self.assertIn('가짜동 낙찰 사례 (옥션원)', snap)

    def test_ongoing_auctions_table(self):
        ongoing = {'cols': ['사건번호', '소재지 · 층 · 호', '최저가'], 'rows': [['2099타경1', '가짜 1층 101호', '0.7억 (70%)'], ['2099타경2', '가짜 1층 102호', '0.5억 (49%)']], 'selfKey': '2099타경1'}
        html, _, _ = self.build(fake([], {'src': 'auction', 'ongoing': ongoing}))
        r = self.page(html, """() => ({h4: [...document.querySelectorAll('#s-market h4')].map(h => h.textContent),
          rows: [...document.querySelectorAll('#s-market tbody tr')].map(tr => [tr.className, tr.textContent])})""")
        self.assertIn('같은 단지 진행 중 경매', r['h4'])                 # 낙찰 사례가 없어도 카드가 나온다
        marked = [text for cls, text in r['rows'] if 'hl' in cls.split()]
        self.assertEqual(len(marked), 1)                              # 본건 줄만 강조
        self.assertIn('2099타경1', marked[0])
        html, _, _ = self.build(fake([], {'src': 'auction', 'ongoing': dict(ongoing, rows=[])}), name='b.html')
        self.assertEqual(self.page(html, "() => [...document.querySelectorAll('#s-market h4')].map(h => h.textContent)"), [])    # 줄이 없으면 카드도 없다

    def test_dense_from_seven(self):
        six = [pin('auction', i, 6) for i in range(6)]
        seven = [pin('sale', i, 7) for i in range(7)]
        html, _, _ = self.build(fake(six + seven))
        maps = {m['id']: m for m in self.page(html, CARDS)}
        self.assertFalse(maps['stack-market-auction']['dense'])
        self.assertTrue(maps['stack-market-sale']['dense'])
        self.assertEqual(maps['stack-market-sale']['cards'], 7)


@unittest.skipUnless(HAVE, 'playwright 필요')
class TestOverlapWarning(Tmp):
    def warns(self, err):
        return [l for l in err.splitlines() if '카드 지도' in l]

    def test_overlap_gives_one_line(self):
        long_ = ['아주 긴 카드 줄 ' * 4] * 6
        html, out, err = self.build(fake([pin('sale', i, 12, long_) for i in range(12)]), snapshot=True)
        w = self.warns(err)
        self.assertEqual(len(w), 1, err)
        self.assertRegex(w[0], r'^\[경고\] 매매 카드 지도: 카드 \d+장이 겹쳐요')
        self.assertTrue(w[0].endswith('편집 모드에서 끌어 옮기거나 카드 줄을 줄이세요'))

    def test_normal_gives_none(self):
        html, out, err = self.build(fake([pin('rent', i, 3) for i in range(3)] + [pin('auction', i, 8) for i in range(8)]), snapshot=True)
        self.assertEqual(self.warns(err), [], err)

    def test_overflow_moves_cards_to_other_side(self):
        # 핀이 모두 본건 왼쪽 → 한 열에 다 안 들어가면 오른쪽 열로 넘긴다 (카드가 지도 안 · 서로 안 겹침)
        ms = [dict(pin('sale', i, 8), lng=LNG - 0.002 - 0.0002 * i) for i in range(8)]
        html, _, _ = self.build(fake(ms))
        r = self.page(html, """() => { const st = document.getElementById('stack-market-sale'), W = st.clientWidth;
          return {check: window.__cardCheck(), right: [...st.querySelectorAll('.mcard')].filter(c => c.offsetLeft > W / 2).length}; }""")
        self.assertEqual(r['check'], [])
        self.assertGreater(r['right'], 0)


@unittest.skipUnless(HAVE and HAVE_PPTX, 'playwright · python-pptx 필요')
class TestSlides(Tmp):
    def titles(self, pptx_path):
        from pptx import Presentation
        out = []
        for s in Presentation(pptx_path).slides:
            t = s.shapes.title
            out.append(t.text if t is not None else '')
        return out

    def slides(self, html, *opt):
        out = os.path.join(self.d, 'deck.pptx')
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_slides.py'), html, out] + list(opt), capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        return out, r.stdout.decode('utf-8', 'replace')

    def test_auction_map_slide_and_table_kept(self):
        ms = [pin('auction', i, 3) for i in range(3)]
        html, _, _ = self.build(fake(ms, {'title': '인근 낙찰 사례 (옥션원)', 'src': 'auction', 'summary': STATS, 'cases': CASES}))
        deck, out = self.slides(html)
        self.assertIn('auction', out.split('지도 캡처')[-1])     # 낙찰 카드 지도를 캡처했다
        t = self.titles(deck)
        self.assertIn('시세 분석 – 경매 낙찰', t)
        self.assertIn('가짜동 낙찰 사례 (옥션원)', t)           # 보고서에서 숨긴 낙찰 표도 슬라이드에는 그대로

    def test_auction_slide_without_maps(self):
        html, _, _ = self.build(fake([pin('auction', 0, 1)]))
        deck, out = self.slides(html, '--no-maps')
        self.assertIn('시세 분석 – 경매 낙찰', self.titles(deck))


if __name__ == '__main__':
    unittest.main()
