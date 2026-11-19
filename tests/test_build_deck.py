"""build_deck.py(보고서 → Claude 슬라이드 아티팩트 파일) 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_build_deck.py" -v
지도 캡처는 가짜 그림으로 바꿔 넣는다(지도 서버 · 보고서 빌드 없음). playwright가 없으면 화면 넘침 시험만 건너뛴다.
"""
import base64, io, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
import build_deck as bd  # noqa: E402
import deck_assets  # noqa: E402
import deck_layout as layout  # noqa: E402
import slide_data  # noqa: E402
from PIL import Image  # noqa: E402

try:
    import playwright.sync_api  # noqa: F401
    HAVE = True
except ImportError:
    HAVE = False


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def dump(obj, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False)


def jpg(w, h, color='#88AACC'):
    b = io.BytesIO()
    Image.new('RGB', (w, h), color).save(b, 'JPEG')
    return b.getvalue()


def uri(w, h, color='#88AACC'):
    return 'data:image/jpeg;base64,' + base64.b64encode(jpg(w, h, color)).decode()


LONG = '띄어쓰기없이아주길게이어지는가짜문장이라서칸보다길면글자에서끊겨야하는경우를확인합니다'


def fake(kind='임장보고서', big=True):
    """모든 장이 나오는 가짜 자료. big=True면 표 · 글을 넘치게 넣는다."""
    n = 30 if big else 3
    d = {
        'meta': {'kind': kind, 'type': '오피스텔', 'title': '가짜동 가짜오피스텔 502호', 'author': '시험, 가짜', 'pinLabel': '가짜오피스텔 502호', 'date': '2026.11.17', 'fieldDate': '2026.11.15'},
        'auction': {'caseNo': '2099타경1234', 'court': '가짜지방법원 본원 경매1계', 'address': '가짜시 가짜구 가짜동 12-3 외 2필지, 가짜오피스텔 5층 502호', 'category': '오피스텔',
                    'appraisal': 250000000, 'minPrice': 175000000, 'saleDate': '2026.12.01(화) 10:00', 'buildingArea': '30.1㎡ (9.1평)', 'landArea': '8.2㎡', 'creditor': '가짜은행',
                    'claimAmount': 123456789, 'summary': '역 5분 거리 2019년식 오피스텔 — 시험하려고 지어낸 자료예요. ' + ('설명이 길어지는 경우. ' * (6 if big else 1)),
                    'rounds': [{'round': f'{i + 1}차', 'date': f'2026-1{i}-01', 'price': 250000000 - i * 30000000, 'result': '진행' if i == 0 else ''} for i in range(5)]},
        'location': {'map': {'confirmed': False}, 'stations': [{'name': f'가짜{i}역', 'line': f'{i + 1}호선 · 가짜선', 'distance': f'{300 + i * 90}m · 도보 약 {5 + i}분'} for i in range(4)],
                     'points': ['역세권 · 대형마트 도보 10분', LONG] + [f'입지 요점 {i} — 조금 긴 설명이 붙는 줄' for i in range(n // 3)]},
        'region': {'reason': '신축 · 인근 재개발 · 더블역세권 ' + ('· 설명 ' * (20 if big else 1)), 'issues': [{'title': f'호재 {i}', 'desc': f'가짜 호재 설명 {i} ' + '길게 ' * (i % 5)} for i in range(n // 2 + 1)],
                   'notes': [f'지역 메모 {i}' for i in range(4)],
                   'age': {'src': uri(988, 640), 'total': 100, 'self': '2019년(7년)', 'basis': '가짜 기준',
                           'bands': [{'name': '30년 이상', 'n': 40, 'color': '#B91C1C'}, {'name': '20~30년', 'n': 30, 'color': '#F59E0B'}, {'name': '10~20년', 'n': 20, 'color': '#10B981'},
                                     {'name': '10년 미만', 'n': 10, 'color': 'javascript:1'}]},
                   'zones': {'src': uri(988, 640, '#CCBBEE'), 'radius': 2000, 'total': n, 'basis': '가짜 기준', 'w': 988, 'h': 640,
                             'list': [{'no': i + 1, 'name': f'가짜{i + 1}구역 주택재개발 지구단위계획구역', 'kind': '재개발', 'dist': 120 + i * 130} for i in range(min(n, 15))]}},
        'building': {'name': '가짜오피스텔', 'mainUse': '업무시설', 'etcUse': '오피스텔, 근린생활시설', 'zoning': '일반상업지역', 'useAprDay': '2019.05.18', 'floorsText': '지상 13층 / 지하 2층',
                     'structure': '철근콘크리트구조', 'units': '109호', 'parking': '88대', 'elevator': '승용 3대', 'landArea': '1,203㎡', 'totalArea': '7,610㎡', 'bcRat': '59.9%', 'vlRat': '575%',
                     'officialPrice': 150000000, 'officialPriceYear': 2026},
        'saleStatus': {'items': [{'kind': '건물', 'desc': '13층 중 5층 · 오피스텔', 'area': '30.1㎡', 'price': 125000000, 'note': ''}, {'kind': '토지', 'desc': '대지권', 'area': '8.2㎡', 'price': 125000000}],
                       'position': ['주위는 오피스텔 · 상가 혼재', '차량 접근 가능'], 'note': '유치권 신고 있음 — 성립 여부 확인 필요 ' + ('(시험) ' * (10 if big else 0))},
        'rights': {'baseRight': '2022.08.10 근저당 가짜은행', 'claimDeadline': '2026.03.17', 'assumeAmount': '없음',
                   'tenants': [{'name': f'김○{i}', 'part': f'주거 50{i}호', 'moveIn': '2024.08.28', 'fixed': '2024.07.18', 'claim': '2026.01.30', 'deposit': '5,000만 / 월 95만',
                                'opposing': '있음' if i % 2 else '없음', 'note': '전입세대 열람 확인' if i % 3 == 0 else ''} for i in range(n // 3 + 1)],
                   'tenantNote': ['임차인 메모 1', '임차인 메모 2'],
                   'registry': [{'no': f'{i + 1}(을{i})', 'date': '2022.08.10', 'kind': '근저당', 'holder': '가짜은행 가짜지점', 'amount': 415200000 - i, 'note': '말소기준등기' if i == 0 else '', 'status': '소멸' if i < 4 else '인수'}
                                for i in range(n // 2 + 2)],
                   'checks': [f'확인할 것 {i}' for i in range(4)]},
        'appraisal': {'firm': '가짜감정평가법인', 'date': '2026.01.02',
                      'images': [{'src': uri(800, 600, '#AAC'), 'caption': f'감정 사진 {i}'} for i in range(5)] + [{'src': uri(600, 900, '#EEE'), 'caption': '위치도', 'group': 'doc'},
                                   {'src': uri(1200, 800, '#F4F4F4'), 'caption': '내부구조도 ① 5층 배치도 — 본건 502호 (빨간색 표시)', 'group': 'doc'},
                                   {'src': uri(360, 900, '#F0F0F0'), 'caption': '내부구조도 ② 502호 평면 — 폭 3,600 × 깊이 9,000 (mm, 방위 · 축척 없음)', 'group': 'doc'},
                                   {'src': uri(1600, 700, '#EFEFEF'), 'caption': '건물개황도', 'group': 'doc'}]},
        'extraSections': [{'src': 'mcp', 'kv': [['공동주택가격', '1.5억'], ['대지지분', '8.2㎡']]},
                          {'src': 'appraisal', 'title': '거래사례 비교', 'lead': '가짜 근거 설명', 'table': {'cols': ['사례', '금액', '비고'], 'rows': [[f'사례 {i}', f'{i},000', LONG if i == 3 else '']for i in range(n // 2)], 'num': [1]}}],
        'photos': [{'src': uri(*( (600, 900) if i % 3 == 0 else (900, 600))), 'caption': '현관 안내문' if i == 1 else f'현장 사진 {i}', 'memo': '14:02 촬영' if i % 2 else ''} for i in range(9)],
        'mgmt': {'answers': {'occupy': '임차인 거주', 'unpaid': '약 120만 원', 'fee': '평당 8천 원', 'vacancy': '공실 거의 없음', 'parking': '세대당 0.8대', 'etc': LONG}},
        'market': {'map': {'view': 'card', 'headline': '월세는 1,000 / ==55~80==', 'headlineSale': '매매 ==2.0~2.3억==', 'headlineAuction': '낙찰가율 ==70%== (!!2026.03!!)',
                           'markers': [{'label': f'가짜빌 {i}차', 'sub': '2019년식' if i % 2 else '', 'kind': k, 'key': f'1,000 / =={55 + i}==', 'lines': [f'전용 2{i}㎡ · !!2026.0{i % 9 + 1}!!'], 'note': '메모'}
                                       for k in ('rent', 'jeonse', 'sale', 'auction') for i in range(n // 2 if k == 'rent' else 3)]},
                   'stats': [{'label': '월세 범위', 'value': '1,000 / 55~80'}, {'label': '매매 실거래', 'value': '2.0억 ~ 2.3억'}, {'label': '중개사 예상 매매가', 'value': '2.8억 이하도 어려움'}],
                   'summary': '월세 수요는 꾸준하고 매매는 드물어요.',
                   'tables': [{'title': f'가짜동 실거래 {t}', 'note': '국토부 실거래 · 금액 단위 만원', 'cols': ['계약일', '단지', '전용㎡', '층', '구분', '보증금', '월세', '준공'],
                               'rows': [['2026.10.17', f'가짜단지 {i}', '46.56', str(i), '전세', '32,500', '-', '2020'] for i in range(n // 2 + 1)], 'num': [2, 3, 5, 6]} for t in range(2)],
                   'auctions': {'title': '인근 낙찰사례', 'source': '옥션원', 'lead': '최근 1년 낙찰 통계', 'bullets': ['통계 메모'],
                                'summary': {'cols': ['구분', '매각가율', '건수'], 'rows': [['최근 1년', '70%', '12'], ['최근 3개월', '72%', '3']]},
                                'cases': {'title': '인근 낙찰사례 목록', 'cols': ['매각일', '사건번호', '소재지 · 층 · 호', '감정가', '낙찰가', '낙찰가율', '입찰', '비고'], 'num': [3, 4],
                                          'rows': [['2026.07.14', f'99-{i}', f'가짜타워 {i}층 {i}01호', '250,000,000', '175,000,000', '70%', '3명', 'HUG' if i % 4 == 0 else ''] for i in range(n)],
                                          'grayKey': 'HUG', 'selfKey': '가짜타워 1층', 'note': '가짜 노트'},
                                'ongoing': {'lead': '같은 건물에서 함께 진행 중인 사건', 'cols': ['사건번호', '소재지 · 층 · 호', '전용평', '감정가', '유찰', '다음 기일', '최저가 (감정가 대비)', '비고'], 'num': [2, 3],
                                            'rows': [[f'2099타경{1234 + i}', f'가짜오피스텔 5층 50{i + 2}호', '9.1', '250,000,000', f'{i}회', '2026.12.15', '160,000,000 (64%)', '본건' if i == 0 else '']
                                                     for i in range(n // 3 + 1)], 'selfKey': '2099타경1234', 'note': '가짜 진행 노트'},
                                'basis': [{'slide': '낙찰 기준점', 'title': f'기준 {i}', 'lead': '가짜 설명', 'cols': ['구분', '값', '근거'], 'rows': [['A', '1', '짧음'], ['B', '2', LONG]], 'bullets': ['메모']} for i in range(3)]},
                   'field': [{'type': '매매', 'place': f'가짜단지 {i}', 'spec': '46㎡', 'price': '2.1억', 'source': '가짜부동산', 'memo': '직접 중개'} for i in range(n // 3 + 1)]},
        'brokers': [{'name': f'가짜부동산 {i}', 'phone': '02-000-0000', 'addr': '가짜로 1', 'attitude': '호의적', 'note': '20년 토박이',
                     'answers': {k: f'{lab} 답변 {i} ' + ('(녹취 12:3%d) ' % i) * (3 if big else 1) for k, lab in slide_data.BROKER_Q['주거']}} for i in range(3)],
        'brokerNotes': ['중개사 공통 의견'],
        'calc': {'notes': ['가정: 대출 80% · 금리 5%'],
                 'cases': [{'label': f'Case {i + 1}', 'bid': 180000000 + i * 10000000, 'rent': 650000, 'deposit': 10000000, 'sale': 230000000} for i in range(3)]},
        'conclusion': {'pros': [f'장점 {i} ' + '설명 ' * (4 if big else 0) for i in range(5)], 'cons': [f'단점 {i}' for i in range(4)], 'risks': [f'리스크 {i}' for i in range(3)],
                       'c1': '2회 유찰 후 4회차에 매수 ' + '— 이유 설명 ' * (12 if big else 0), 'c2': ''},
    }
    if kind == '물건추천':
        d['meta'].pop('fieldDate')
    return d


MAPS = {k: jpg(1581, 1024 if k != 'location' else 704, '#DDE8D8') for k in ('location', 'rent', 'sale', 'auction')}


def run_build(data, root, maps=None, urls=None, comment=None):
    """가짜 지도 그림으로 덱을 만든다 → (order, removed, todo, AS)"""
    work = os.path.join(root, '_work')
    os.makedirs(work, exist_ok=True)
    if urls is not None:
        dump(urls, os.path.join(work, 'urls.json'))
    old = bd.capture_maps
    bd.capture_maps = lambda *a, **k: dict(maps or {})
    try:
        D, AS, sections, title, _ = bd.build(data, root, 'fake.html' if maps else None, work, comment=comment)
    finally:
        bd.capture_maps = old
    return bd.write(D, AS, sections, title, root, work) + (AS,)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def slide(self, sid):
        return read(os.path.join(self.d, 'project', 'slides', sid + '.html'))

    def index(self):
        return json.loads(read(os.path.join(self.d, 'project', 'deck.json')))


class TestPieces(unittest.TestCase):
    def test_lines_wrap_at_spaces(self):
        self.assertEqual(layout.n_lines('가나다', 240, 24), 1)
        self.assertEqual(layout.n_lines('가나다라마 바사아자차', 240, 24), 2)          # 10칸 폭: 낱말 둘이 한 줄에 안 들어감
        self.assertGreaterEqual(layout.n_lines('가' * 25, 240, 24), 3)              # 칸보다 긴 낱말은 글자에서 끊긴다
        self.assertEqual(layout.n_lines('한 줄\n두 줄', 2000, 24), 2)

    def test_table_markup(self):
        t = layout.Table(['이름', '금액'], [['a<b', '1,000'], ['여러\n줄', '2']], num=(1,), row_cls=lambda r: 'y' if r[1] == '2' else None)
        h = t.render()
        self.assertEqual(h.count('style="width:'), 2)                           # 폭은 첫 줄에만
        self.assertIn('<tr class="h"><th', h)
        self.assertIn('a&lt;b', h)
        self.assertIn('여러<br>줄', h)
        self.assertIn('<tr class="y">', h)
        self.assertIn('<td class="r">1,000</td>', h)
        self.assertAlmostEqual(sum(t.frac), 1.0, places=6)
        self.assertEqual(len(t.part_h), 2)
        self.assertNotIn('<th', layout.Table(None, [['k', 'v']], key=(0,)).render())    # 머리줄 없는 표

    def test_paginate_splits_tables_and_keeps_titles(self):
        rows = [[f'r{i}', 'x'] for i in range(40)]
        pages = layout.paginate([layout.subheading('제목'), layout.caption('설명', keep=True), layout.Table(['a', 'b'], rows)])
        self.assertGreater(len(pages), 1)
        self.assertTrue(all('<tr class="h">' in ''.join(p) for p in pages))      # 머리줄은 쪽마다
        self.assertEqual(sum(''.join(p).count('<td>r') for p in pages), 40)
        self.assertIn('<h3>', pages[0][0])
        # 쪽 끝에 제목만 남지 않는다: 큰 조각 뒤에 [제목 → 설명 → 표]가 오면 셋이 같이 넘어간다
        pages = layout.paginate([layout.Block('<p>큰 조각</p>', layout.BODY_H - 120), layout.subheading('제목'), layout.caption('설명', keep=True), layout.Table(['a', 'b'], rows[:3])])
        self.assertEqual(len(pages), 2)
        self.assertEqual(len(pages[0]), 1)
        self.assertIn('<h3>', pages[1][0])
        self.assertEqual(len(layout.paginate([layout.caption('a'), layout.Break(), layout.caption('b')])), 2)
        # 다음 쪽에 한 줄만 남지 않는다
        one = layout.Table(['a', 'b'], rows[:2]).part_h[0]
        fit = int((layout.BODY_H - layout.Table(['a', 'b'], rows[:2]).head_h) // one)
        pages = layout.paginate([layout.Table(['a', 'b'], rows[:fit + 1])])
        self.assertEqual([p[0].count('<td>r') for p in pages], [fit - 1, 2])

    def test_photo_chunks(self):
        P = lambda w, h: (deck_assets.Pic('x', w, h), '')
        self.assertEqual([len(c) for c in deck_assets.photo_chunks([P(4, 3)] * 7)], [3, 2, 2])     # 3 + 3 + 1 대신 마지막 넉 장은 2 + 2
        self.assertEqual([len(c) for c in deck_assets.photo_chunks([P(3, 4)] * 5)], [4, 1])
        self.assertEqual([len(c) for c in deck_assets.photo_chunks([P(4, 3)] * 4)], [2, 2])


class TestBuild(Tmp):
    def test_files_follow_the_slides_format(self):
        order, removed, todo, AS = run_build(fake(), self.d, MAPS)
        idx = self.index()
        self.assertEqual((idx['v'], idx['lists'], idx['format'], idx['cover']), (5, 'css', {'v': 1, 'shared': ['project/deck.css']}, 'cover'))
        self.assertEqual(idx['createdOnFiles']['v'], 1)
        self.assertEqual(idx['order'], order)
        self.assertEqual(idx['title'], '임장 발표 · 가짜오피스텔 502호')
        self.assertTrue(idx['faces']['noto-sans-kr']['href'].startswith('https://fonts.googleapis.com/css2?'))
        self.assertEqual(sorted(f[:-5] for f in os.listdir(os.path.join(self.d, 'project', 'slides'))), sorted(order))
        self.assertTrue(all(s['start'] in order for s in idx['sections'].values()))
        css = read(os.path.join(self.d, 'project', 'deck.css'))
        self.assertNotIn('@import', css)
        self.assertFalse([m for m in re.findall(r'font-size:(\d+)px', css) if int(m) < 24])
        for sid in order:
            self.assertRegex(sid, r'^[A-Za-z0-9_-]{1,64}$')
            h = self.slide(sid)
            self.assertTrue(h.startswith(f'<section id="{sid}" class="'), sid)
            self.assertTrue(h.rstrip().endswith('</section>'), sid)
            self.assertEqual(h.count('<section'), 1, sid)
            self.assertFalse(re.search(r'<(style|script|link|html|head|body|iframe)\b', h), sid)
            self.assertFalse(re.search(r'data:|https?://', h), sid)                 # 그림은 올린 주소만 — 내장 · 바깥 주소 없음
            self.assertLessEqual(h.count('<aside>'), 1, sid)
            if '<aside>' in h:
                self.assertTrue(h.rstrip().endswith('</aside>\n</section>'), sid)
            for tag in re.findall(r'<img[^>]*>', h):
                self.assertIn(' alt="', tag)
                self.assertRegex(tag, r'style="width:\d+px;height:\d+px;object-fit:(cover|contain)"')
                self.assertNotIn(' src=', tag)                                      # 주소를 주지 않았으니 빈 그림 틀
            self.assertFalse(re.search(r'font-size:(1\d|2[0-3])px', h), sid)
            for t in re.findall(r'<table>.*?</table>', h, re.S):
                self.assertLessEqual(t.count('<tr'), 100)
        for must in ('cover', 'toc', 'sec-property', 'overview', 'location', 'region', 'age', 'zones', 'status', 'plans', 'plans-2', 'rights', 'appraisal-photos', 'appraisal-basis',
                     'photos', 'mgmt', 'market-rent', 'market-sale', 'market-auction', 'market', 'auctions', 'auction-cases', 'auction-ongoing', 'auction-basis-1', 'sec-brokers',
                     'brokers', 'field-cases', 'broker-1', 'sec-conclusion', 'calc', 'conclusion'):
            self.assertIn(must, order)
        at = order.index
        self.assertTrue(at('status') < at('plans') < at('plans-2') < at('rights'))             # 물건 현황 바로 뒤에 내부구조도
        self.assertTrue(max(i for i, s in enumerate(order) if s.startswith('auction-cases')) < at('auction-ongoing') < at('auction-basis-1'))
        self.assertNotIn('plans-3', order)
        plans = self.slide('plans')
        self.assertIn('내부구조도 (1/2)', plans)
        self.assertEqual(plans.count('<img'), 2)                                    # 넓은 배치도 옆에 좁고 긴 호실 평면
        self.assertIn('object-fit:contain', plans)                                  # 도면은 잘라 내지 않는다
        self.assertEqual(self.slide('plans-2').count('<img'), 1)                    # 아주 넓은 도면은 한 장을 혼자
        self.assertNotIn('구조도', self.slide('region'))                            # 해당지역 장 옆 그림은 위치도
        ongoing = self.slide('auction-ongoing')
        self.assertIn('같은 단지 진행 중 경매', ongoing)
        self.assertIn('2099타경1234', ongoing)
        self.assertIn('노란색 = 2099타경1234', ongoing)                              # 발표자 노트
        self.assertIn('background:#999999', self.slide('age'))                      # 색 값이 이상하면 회색으로 (그대로 넣지 않는다)
        self.assertNotIn('javascript', self.slide('age'))
        self.assertEqual(sorted(os.listdir(AS.dir)), sorted(AS.items))
        self.assertEqual(len(todo), len(AS.items))
        self.assertEqual(len([n for n in AS.items if n.startswith('map-')]), 3 + 1)

    def test_recommend_report_has_no_field_parts(self):
        order, _, _, _ = run_build(fake('물건추천', big=False), self.d)
        for sid in ('toc', 'photos', 'mgmt', 'sec-brokers', 'brokers', 'broker-1'):
            self.assertNotIn(sid, order)
        self.assertIn('물건추천 · 가짜오피스텔 502호', self.slide('cover'))
        self.assertIn('<p class="eyebrow">02</p>', self.slide('sec-conclusion'))      # 부동산 조사가 없으니 결론이 02
        self.assertIn('(작성자 입력)', self.slide('conclusion'))                      # 빈 결론 칸
        self.assertIn('<tr class="h"><th', self.slide('market-rent'))                 # 지도 캡처가 없으면 사례 표
        self.assertIn('가짜빌 1차 (2019년식)', self.slide('market-sale'))

    def test_urls_fill_image_src(self):
        _, _, todo, AS = run_build(fake(big=False), self.d, MAPS)
        names = sorted(AS.items)
        urls = {names[0]: '/_blob/abc_DEF-123', names[1]: '_blob/xyz', names[2]: 'https://evil.example/x.jpg', names[3]: '/_blob/has space'}
        _, _, todo2, AS2 = run_build(fake(big=False), self.d, MAPS, urls)
        self.assertEqual(sorted(AS2.bad), sorted(names[2:4]))                      # /_blob/… 꼴이 아니면 쓰지 않는다
        self.assertEqual(len(todo2), len(todo) - 2)
        allhtml = ''.join(self.slide(s) for s in self.index()['order'])
        self.assertIn('src="/_blob/abc_DEF-123"', allhtml)
        self.assertIn('src="/_blob/xyz"', allhtml)                                 # 앞 / 가 없어도 붙여 준다
        self.assertNotIn('evil.example', allhtml)
        man = json.loads(read(os.path.join(self.d, '_work', 'manifest.json')))
        self.assertEqual(sum(1 for i in man['images'] if i['url']), 2)

    def test_rebuild_keeps_created_time_and_drops_old_slides(self):
        order, _, _, _ = run_build(fake(), self.d)
        at = self.index()['createdOnFiles']
        idx = self.index()
        idx['createdOnFiles'] = {'v': 1, 'at': '2000-01-01T00:00:00Z'}
        idx['designSystems'] = [{'title': 'x'}]
        dump(idx, os.path.join(self.d, 'project', 'deck.json'))
        order2, removed, _, _ = run_build(fake('물건추천', big=False), self.d)
        self.assertNotEqual(at['at'], '2000-01-01T00:00:00Z')
        self.assertEqual(self.index()['createdOnFiles']['at'], '2000-01-01T00:00:00Z')   # 처음 만든 시각은 그대로
        self.assertEqual(self.index()['designSystems'], [{'title': 'x'}])
        self.assertIn('toc', removed)
        self.assertEqual(sorted(f[:-5] for f in os.listdir(os.path.join(self.d, 'project', 'slides'))), sorted(order2))

    def test_cli_and_build_all(self):
        src = os.path.join(self.d, 'data.json')
        dump(fake(big=False), src)
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        out = os.path.join(self.d, 'deck')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_deck.py'), src, '--out', out], capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8', 'replace'))
        text = r.stdout.decode('utf-8')
        self.assertRegex(text, r'완료: .* · 슬라이드 \d+장 · 지도 캡처 없음')
        self.assertIn('올릴 것', text)
        first = next(l.strip() for l in text.splitlines() if l.startswith('  '))
        self.assertTrue(os.path.exists(first), first)                              # 올릴 그림 경로는 그대로 쓸 수 있는 전체 경로
        self.assertTrue(os.path.exists(os.path.join(out, 'project', 'deck.json')))


def fake_comment(n=3, q=2, long=False):
    """지어낸 AI 코멘트 파일 내용"""
    more = (' ' + LONG + ' 그리고 설명이 길게 이어지는 경우') if long else ''
    kinds = ['채우기', '맞추기', '보강', '확인']
    return {'summary': '가짜 총평 — 수익률이 예상 매도가 가정 하나에 달려 있다.' + more,
            'items': [{'kind': kinds[i % 4], 'where': '수익률 시뮬레이션' if i % 2 else '물건 결론', 'issue': f'가짜 문제 {i + 1} — 결론 II가 비어 있다.' + more,
                       'todo': f'가짜 할 일 {i + 1} — 한 문장으로 적는다.' + more} for i in range(n)],
            'questions': [f'가짜 질문 {i + 1} — 매도가가 내려가면 수익률은?' + more for i in range(q)]}


class TestComment(Tmp):
    """AI 코멘트 — 발표자가 마무리 전에 볼 검토 메모 장 (맨 끝)"""

    def load(self, obj, raw=None):
        path = os.path.join(self.d, 'ai_comment.json')
        with open(path, 'w', encoding='utf-8') as f:
            f.write(raw if raw is not None else json.dumps(obj, ensure_ascii=False))
        return slide_data.load_comment(path)

    def test_load_comment_checks_the_file(self):
        c = self.load({'summary': '  총평   한 줄 ', 'items': [{'kind': '보강', 'where': '시세 요약', 'issue': '근거가\n약해요', 'todo': ''},
                                                              {'kind': '아무거나', 'where': '', 'issue': '', 'todo': '문제가 비면 건너뛴다'}], 'questions': '질문 하나'})
        self.assertEqual(c, {'summary': '총평 한 줄', 'rows': [['보강', '시세 요약', '근거가 약해요', '']], 'questions': ['질문 하나']})
        self.assertEqual(self.load(None, '﻿{"summary": "BOM이 있어도 읽는다"}')['summary'], 'BOM이 있어도 읽는다')
        for bad, word in [({'items': [{'kind': '칭찬', 'issue': '없는 구분'}]}, 'kind'), ({'summary': '', 'items': [], 'questions': []}, '내용이 없어요'),
                          ({'items': '글자'}, '목록'), ({'items': ['글자']}, 'items[0]'), (['목록'], '꼴이어야'),
                          (fake_comment(n=9), '8개까지'), (fake_comment(q=6), '5개까지')]:
            with self.assertRaises(ValueError) as cm:
                self.load(bad)
            self.assertIn(word, str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            self.load(None, '{깨진 파일')
        self.assertIn('JSON이 아니에요', str(cm.exception))
        with self.assertRaises(ValueError) as cm:
            slide_data.load_comment(os.path.join(self.d, '없는파일.json'))
        self.assertIn('열지 못했어요', str(cm.exception))

    def test_comment_slide_comes_last(self):
        c = self.load({'summary': '총평 <b>& 기호</b>', 'items': [{'kind': '맞추기', 'where': '물건 결론', 'issue': '결론과 리스크가 어긋나요', 'todo': '한쪽으로 맞추기'}], 'questions': ['질문 1']})
        order, _, _, _ = run_build(fake(big=False), self.d, comment=c)
        self.assertEqual(order[-1], 'ai-comment')
        self.assertEqual(order[-2], 'conclusion')
        h = self.slide('ai-comment')
        self.assertIn('<h2>AI 코멘트 · 마무리 전에 볼 것</h2>', h)
        self.assertIn('총평 &lt;b&gt;&amp; 기호&lt;/b&gt;', h)                                  # 글자는 그대로 글자로
        self.assertIn('<th style="width:8.0%">구분</th>', h)
        self.assertIn('<td class="k">맞추기</td><td>물건 결론</td><td>결론과 리스크가 어긋나요</td><td>한쪽으로 맞추기</td>', h)
        self.assertIn('<h3>발표 때 나올 만한 질문</h3>', h)
        self.assertIn('<th style="width:38.5%">할 일</th>', h)
        self.assertNotIn('<aside>', h)                                                          # 안내 문구 · 발표자 노트는 붙이지 않는다
        self.assertNotIn('AI가', h)
        self.assertRegex(h, r'<li>질문 1</li></ul>\n<p class="foot">[^<]*</p>\n</section>\s*$')    # 질문 다음은 저작권 줄뿐
        self.assertEqual(self.index()['sections']['ai-comment']['start'], 'ai-comment')
        order2, removed, _, _ = run_build(fake(big=False), self.d)                             # 코멘트 없이 다시 → 그 장은 없어진 장
        self.assertNotIn('ai-comment', order2)
        self.assertEqual(removed, ['ai-comment'])
        self.assertNotIn('ai-comment', self.index()['sections'])

    def test_summary_only_and_long_comment(self):
        order, _, _, _ = run_build(fake(big=False), self.d, comment=self.load({'summary': '고칠 곳이 보이지 않아요'}))
        self.assertEqual(order[-1], 'ai-comment')
        self.assertNotIn('<table>', self.slide('ai-comment'))
        order, _, _, _ = run_build(fake(big=False), self.d, comment=self.load(fake_comment(n=8, q=5, long=True)))
        pages = [s for s in order if s.startswith('ai-comment')]
        self.assertGreater(len(pages), 1)
        self.assertEqual(order[-len(pages):], pages)                                          # 여러 쪽이어도 모두 맨 끝
        self.assertIn(f'(1/{len(pages)})</h2>', self.slide('ai-comment'))
        asked = [self.slide(s) for s in pages if '<li>' in self.slide(s)]
        self.assertEqual(len(asked), 1)                                                       # 질문은 제목과 함께 한 쪽에 모여 있다
        self.assertIn('<h3>발표 때 나올 만한 질문</h3>\n<ul class="bl">', asked[0])
        self.assertEqual(asked[0].count('<li>'), 5)
        self.assertEqual(self.index()['sections']['ai-comment']['start'], 'ai-comment')

    def run_cli(self, script, args):
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + args, capture_output=True, env=env)
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    def test_cli(self):
        src, cm, out = os.path.join(self.d, 'data.json'), os.path.join(self.d, 'c.json'), os.path.join(self.d, 'deck')
        dump(fake(big=False), src)
        dump(fake_comment(), cm)
        code, text, err = self.run_cli('build_deck.py', [src, '--out', out, '--comment', cm])
        self.assertEqual(code, 0, err)
        self.assertIn('AI 코멘트: 맨 끝 1장 · 항목 3개 · 예상 질문 2개', text)
        code, text, err = self.run_cli('build_deck.py', [src, '--out', out])
        self.assertIn('AI 코멘트: 없음', text)
        self.assertIn('없어진 장 1개', text)
        dump({'items': [{'kind': '칭찬', 'issue': 'x'}]}, cm)
        for script, args in (('build_deck.py', [src, '--out', out, '--comment', cm]), ('build_all.py', [src, '--deck', out, '--comment', cm])):
            code, text, err = self.run_cli(script, args)
            self.assertNotEqual(code, 0)
            self.assertIn('kind는 채우기 · 맞추기 · 보강 · 확인 중 하나', err)
            self.assertNotIn('Traceback', err)
        code, text, err = self.run_cli('build_all.py', [src, '--save-data', os.path.join(self.d, 'x.json'), '--comment', cm])
        self.assertNotEqual(code, 0)
        self.assertIn('--slides나 --deck과 함께', err)

    def test_pptx_gets_the_same_slide(self):
        try:
            from pptx import Presentation
        except ImportError:
            self.skipTest('python-pptx 필요')
        src, cm, out = os.path.join(self.d, 'data.json'), os.path.join(self.d, 'c.json'), os.path.join(self.d, 't.pptx')
        dump(fake(big=False), src)
        dump(fake_comment(), cm)
        code, text, err = self.run_cli('build_all.py', [src, '--slides', out, '--comment', cm, '--no-maps'])
        self.assertEqual(code, 0, err)
        self.assertIn('AI 코멘트: 맨 끝 장 · 항목 3개 · 예상 질문 2개', text)
        prs = Presentation(out)
        last = prs.slides[len(prs.slides) - 1]
        texts = [sh.text_frame.text for sh in last.shapes if sh.has_text_frame]
        self.assertIn('AI 코멘트 · 마무리 전에 볼 것', texts)
        tbl = next(sh.table for sh in last.shapes if getattr(sh, 'has_table', False) and sh.has_table)
        self.assertEqual([c.text for c in tbl.rows[0].cells], ['구분', '어디', '무엇이', '할 일'])
        self.assertEqual(tbl.rows[1].cells[0].text, '채우기')
        self.assertTrue(any('예상 질문 — 가짜 질문 1' in t for t in texts))
        self.assertFalse(any('AI가' in t or '지워도' in t for t in texts))                      # 안내 문구 없음
        self.assertFalse(last.has_notes_slide and last.notes_slide.notes_text_frame.text.strip())


VIEW_CSS = """* { margin: 0 }
body { font: 32px/1.2 sans-serif }
body > section { width: 1920px !important; height: 1080px !important; overflow: hidden !important; box-sizing: border-box !important; position: relative; isolation: isolate }
section[hidden], aside, noscript { display: none !important }
h1 { font-size: 96px; font-weight: 600 } h2 { font-size: 64px; font-weight: 600 } h3 { font-size: 44px; font-weight: 600 }
p, li, h1, h2, h3, td, th { overflow-wrap: break-word; text-wrap: pretty }
table { width: 100%; border-collapse: separate; border-spacing: 0; border: solid #0003; border-width: 2px 0 0 2px }
th, td { padding: .35em .6em; text-align: left; border: solid #0003; border-width: 0 2px 2px 0 }
"""
CHECK_JS = """() => [...document.querySelectorAll('body > section')].map(s => {
  const r0 = s.getBoundingClientRect(), bad = [];
  for (const e of s.querySelectorAll('*')) {
    if (e.tagName === 'ASIDE') continue;
    const cs = getComputedStyle(e), r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    if (cs.position !== 'absolute' && r.bottom - r0.top > 921) bad.push('bottom ' + Math.round(r.bottom - r0.top) + ' ' + e.tagName);
    if (r.right - r0.left > 1793 || r.left - r0.left < 127 && cs.position !== 'absolute') bad.push('side ' + Math.round(r.right - r0.left) + ' ' + e.tagName);
    if ([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(cs.fontSize) < 24) bad.push('font ' + cs.fontSize + ' ' + e.tagName);
  }
  return {id: s.id, n: s.querySelectorAll('*').length, bad: [...new Set(bad)].slice(0, 4)};
})"""


@unittest.skipUnless(HAVE, 'playwright 필요')
class TestLayout(Tmp):
    """Slides 미리보기 규칙(SKILL의 viewer 안내)과 같은 CSS로 그려, 넘치는 장이 없는지 본다."""

    def check(self, data, comment=None):
        import pathlib
        from playwright.sync_api import sync_playwright
        order, _, _, _ = run_build(data, self.d, MAPS, comment=comment)
        css = read(os.path.join(self.d, 'project', 'deck.css'))
        page = os.path.join(self.d, 'view.html')
        with open(page, 'w', encoding='utf-8') as f:
            f.write(f'<!doctype html><meta charset="utf-8"><style>{VIEW_CSS}</style><style>{css}</style><body>' + ''.join(self.slide(s) for s in order) + '</body>')
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={'width': 1920, 'height': 1080})
            pg.goto(pathlib.Path(page).resolve().as_uri())
            rep = pg.evaluate(CHECK_JS)
            b.close()
        self.assertEqual(len(rep), len(order))
        self.assertEqual([(r['id'], r['bad']) for r in rep if r['bad']], [])
        self.assertLessEqual(max(r['n'] for r in rep), 200)                        # 한 장에 요소 200개까지

    def test_no_overflow_with_heavy_content(self):
        self.check(fake())

    def test_no_overflow_with_light_content(self):
        self.check(fake('물건추천', big=False))

    def test_no_overflow_with_long_comment(self):
        path = os.path.join(self.d, 'c.json')
        dump(fake_comment(n=8, q=5, long=True), path)
        self.check(fake('물건추천', big=False), comment=slide_data.load_comment(path))


if __name__ == '__main__':
    unittest.main()
