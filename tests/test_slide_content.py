"""slide_content.py(슬라이드에 올릴 내용 — 두 빌더가 같이 쓴다) 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_slide_content.py" -v
"""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import slide_content as content  # noqa: E402
from slide_content import Report  # noqa: E402
from slide_data import calc_cases  # noqa: E402


class TestReport(unittest.TestCase):
    def test_parts_and_kind(self):
        r = Report({'meta': {'kind': '임장보고서', 'type': '근린상가', 'fetchedAt': '2026-11-09'}, 'auction': {'caseNo': '2099타경1'}})
        self.assertEqual(r.auction['caseNo'], '2099타경1')
        self.assertEqual(r.rights, {})                                  # 없는 부분은 빈 것
        self.assertTrue(r.is_field)
        self.assertTrue(r.is_commercial)
        self.assertEqual(r.fetched, ' (2026-11-09 조회)')
        self.assertEqual(r.auction_site, '옥션원')
        self.assertFalse(Report({'meta': {'kind': '물건추천', 'type': '아파트'}}).is_field)

    def test_malformed_parts_read_as_empty(self):
        r = Report({'meta': '글자', 'market': [1, 2], 'rights': None, 'brokers': {'a': 1}, 'photos': ['x', {'src': 'a.jpg'}, {'caption': '그림 없음'}]})
        self.assertEqual(r.malformed, ['meta', 'market'])                # None은 없는 것으로 본다
        self.assertEqual((r.meta, r.market, r.auctions, r.brokers), ({}, {}, {}, []))
        self.assertEqual(r.markers_by_kind(), {})
        self.assertEqual(r.photos, [{'src': 'a.jpg'}])                   # 객체이고 그림이 있는 것만

    def test_field_only_data(self):
        data = {'meta': {'kind': '물건추천'}, 'brokers': [{'name': '가짜부동산'}], 'photos': [{'src': 'a.jpg'}]}
        r = Report(data)
        self.assertEqual(len(r.brokers), 1)
        self.assertEqual((r.visited_brokers, r.photos), ([], []))        # 물건추천은 임장 전
        self.assertEqual(content.chapters(r), [content.CHAPTER_PROPERTY, content.CHAPTER_CONCLUSION])
        data['meta']['kind'] = '임장보고서'
        self.assertEqual(content.chapters(Report(data)), [content.CHAPTER_PROPERTY, content.CHAPTER_BROKERS, content.CHAPTER_CONCLUSION])

    def test_markers_and_maps(self):
        r = Report({'market': {'map': {'markers': [{'kind': 'sale', 'label': 'A'}, {'label': 'B'}, {'kind': '모름', 'label': 'C'}, '글자']}},
                    'region': {'age': {'src': 'a.png', 'bands': [{'name': '30년 이상', 'n': 1}]}, 'ageMap': False, 'zones': {'src': 'z.png', 'list': [{'no': 1}]}}})
        by_kind = r.markers_by_kind()
        self.assertEqual([m['label'] for m in by_kind['sale']], ['A'])
        self.assertEqual([m['label'] for m in by_kind['rent']], ['B', 'C'])   # 종류가 없거나 모르는 값이면 월세
        self.assertIsNone(r.age_map)                                     # ageMap: false면 그리지 않는다
        self.assertEqual(r.zone_map['src'], 'z.png')


class TestContent(unittest.TestCase):
    def test_cover(self):
        r = Report({'meta': {'kind': '임장보고서', 'pinLabel': '가짜빌 502호', 'date': '2026.11.17', 'fieldDate': '2026.11.05', 'author': '시험, 가짜 ,'}})
        self.assertEqual(content.presentation_title(r), '임장 발표 · 가짜빌 502호')
        self.assertEqual(content.presentation_date(r), '2026. 11. 5')    # 임장일이 먼저
        self.assertEqual(content.authors(r), ['시험', '가짜'])
        self.assertEqual(content.presentation_title(Report({'meta': {'kind': '물건추천'}})), '물건추천')

    def test_overview_rows(self):
        r = Report({'auction': {'caseNo': '2099타경1', 'appraisal': 200000000, 'minPrice': 140000000, 'buildingArea': '30㎡', 'claimAmount': '약 1억', 'court': ''}})
        self.assertEqual(content.overview_rows(r), [['사건번호', '2099타경1'], ['감정가', '200,000,000원'], ['최저가', '140,000,000원 (70%)'], ['면적', '건물 30㎡'], ['청구금액', '약 1억']])
        self.assertEqual(content.overview_rows(Report({})), [])

    def test_building_rows_two_columns(self):
        rows = content.building_rows(Report({'building': {'name': '가짜빌', 'zoning': '2종', 'parking': '3대'}}))
        self.assertEqual(rows, [['건물명', '가짜빌', '주차', '3대'], ['용도지역', '2종', '', '']])

    def test_distance_and_zones(self):
        self.assertEqual([content.distance_text(d) for d in (0, 4, 126, 994, 995, 2340)], ['구역 안', '10m', '130m', '990m', '1.0km', '2.3km'])
        zones = {'radius': 1500, 'total': 7, 'list': [{'name': '존치A', 'kind': '존치관리구역', 'dist': 10}, {'name': '가짜1구역', 'kind': '재개발', 'dist': 420}]}
        self.assertEqual(content.zones_headline(zones), '반경 1.5km 안 정비 관련 구역 7곳 · 가장 가까운 곳 가짜1구역 420m')
        zones['list'][1]['dist'] = 0
        self.assertIn('본건 위치가 가짜1구역 안이에요', content.zones_headline(zones))
        self.assertIn('찾지 못했어요', content.zones_headline({'list': [{'name': '존치A', 'kind': '존치관리구역'}]}))

    def test_age(self):
        age = {'self': '2019년', 'bands': [{'name': '30년 이상', 'n': 40, 'color': '#b91c1c'}, {'name': '20~30년', 'n': 30, 'color': 'javascript:1'}, {'name': '10년 미만', 'n': 30}]}
        head, total = content.age_summary(age)
        self.assertEqual((head, total), ('반경 약 500m 건물 100동 중 30년 이상 40% · 20년 이상 70% · 본건 2019년', 100))
        self.assertEqual([content.band_color(b) for b in age['bands']], ['b91c1c', '999999', '999999'])     # 색 값이 이상하면 회색
        self.assertEqual(content.band_label(age['bands'][0], total), '30년 이상 40%')

    def test_rights_marks(self):
        rights = {'baseRight': '근저당', 'assumeAmount': '없음', 'tenants': [{'name': '김○○', 'opposing': '있음'}],
                  'registry': [{'no': '1', 'amount': 1000, 'note': '말소기준등기', 'status': '소멸'}, {'no': '2', 'amount': '미상', 'status': '인수'}, {'no': '3'}]}
        self.assertEqual(content.rights_headline(rights), '말소기준권리 근저당 · 인수 금액 없음')
        self.assertTrue(content.tenant_opposes(content.tenant_rows(rights)[0]))
        rows = content.registry_rows(rights)
        self.assertEqual([r[4] for r in rows], ['1,000', '미상', ''])
        self.assertEqual([content.registry_mark(r) for r in rows], ['base', 'assumed', None])

    def test_calc_table_drops_rows_without_assumption(self):
        data = {'meta': {'type': '오피스텔'}, 'auction': {'appraisal': 200000000}, 'calc': {'cases': [{'bid': 150000000}, {'label': '둘째', 'bid': 160000000, 'rent': 700000}]}}
        cols, rows = content.calc_table(calc_cases(data))
        labels = [r[0] for r in rows]
        self.assertEqual(cols, ['항목', 'Case 1', '둘째'])
        self.assertIn('월세', labels)                                     # 한 Case라도 값이 있으면 줄을 둔다
        self.assertNotIn('보증금', labels)
        self.assertFalse({'예상 매도가', '세전 차익', '세후 수익률'} & set(labels))
        self.assertEqual(rows[labels.index('낙찰가')], ['낙찰가', '150,000,000', '160,000,000'])
        self.assertEqual(rows[labels.index('감정가 대비')][1], '75.0%')
        self.assertTrue(content.calc_highlight(rows[labels.index('실투자금')]))

    def test_basis_groups(self):
        auctions = {'basis': [{'slide': '가', 'cols': ['a'], 'rows': [['1']]}, {'slide': '가', 'cols': ['a'], 'rows': []}, {'slide': '가', 'cols': ['a'], 'rows': [['2']]},
                              {'cols': ['a'], 'rows': [['3']]}, {'rows': [['4']]}]}
        groups = content.basis_groups(auctions)
        self.assertEqual([(title, len(tables)) for title, tables in groups], [('가', 2), (content.BASIS_TITLE, 1)])     # 줄 · 칸 이름이 없는 표는 뺀다
        self.assertEqual(content.basis_groups({'basis': {'cols': ['a'], 'rows': [['1']]}})[0][0], content.BASIS_TITLE)   # 표 하나만 적어도 된다
        self.assertEqual(content.basis_groups({}), [])

    def test_auction_marks(self):
        cases = {'rows': [['x']], 'grayKey': 'HUG', 'selfKey': '가짜타워'}
        mark = content.auction_case_mark(cases)
        self.assertEqual([mark(r) for r in (['가짜타워 1층', 'HUG'], ['다른 건물', 'HUG'], ['다른 건물', ''])], ['self', 'gray', None])
        self.assertEqual(content.auction_cases_note({'source': '옥션원'}, cases), '출처: 옥션원 · 회색 = HUG 자기낙찰 · 노란색 = 가짜타워')
        self.assertIsNone(content.auction_cases({'cases': {'rows': []}}))
        self.assertIsNone(content.auction_summary({'summary': {'cols': ['a']}}))

    def test_brokers(self):
        broker = {'name': '가짜부동산', 'phone': '02-000-0000', 'attitude': '호의적', 'note': '20년 토박이', 'brief': {'sale': '1.9억'},
                  'answers': {'expectSale': '1.8억 · 급매', 'expectRent': '1,000/65 · 수요 많음', 'opinion': ''}}
        self.assertEqual(content.broker_summary_rows([broker]), [['가짜부동산', '1.9억', '1,000/65', '-']])     # 요약이 있으면 요약, 없으면 답의 첫 마디
        self.assertEqual(content.broker_intro(broker), ['02-000-0000 · 호의적', '20년 토박이'])
        rows, skipped = content.broker_answers(broker, content.broker_questions(Report({'meta': {'type': '오피스텔'}})))
        self.assertEqual([r[0] for r in rows], ['예상 매매가', '예상 전세 · 월세'])
        self.assertEqual(skipped, 13)
        self.assertEqual(content.broker_note(skipped), '답변 없는 질문 13개는 뺐어요. 괄호 속 시각은 녹취 근거.')
        self.assertEqual(content.broker_questions(Report({'meta': {'type': '근린상가'}}))[0], ('expectDeposit', '예상 보증금'))

    def test_photos_and_management(self):
        r = Report({'meta': {'kind': '임장보고서'}, 'photos': [{'src': 'a.jpg', 'caption': '외관'}, {'src': 'b.jpg', 'caption': '현관 안내문', 'memo': '14:02'}],
                    'appraisal': {'images': [{'src': 'c.jpg'}, {'src': 'd.jpg', 'group': 'doc'}, {'caption': '그림 없음'}]}, 'mgmt': {'answers': {'unpaid': '120만', 'etc': ''}}})
        self.assertEqual(content.overview_photo(r)['src'], 'a.jpg')
        self.assertEqual(content.door_photo(r)['src'], 'b.jpg')
        self.assertEqual(content.photo_caption(r.photos[1]), '현관 안내문 · 14:02')
        self.assertEqual(([p['src'] for p in r.appraisal_photos], [p['src'] for p in r.appraisal_docs]), (['c.jpg'], ['d.jpg']))
        self.assertTrue(content.has_management(r))
        self.assertEqual(content.management_rows(r), [['미납 관리비', '120만']])


class TestSameOrder(unittest.TestCase):
    def test_both_builders_have_the_same_sections(self):
        """슬라이드 아티팩트와 .pptx는 같은 장을 같은 순서로 만든다"""
        import deck_sections
        try:
            import pptx_sections
        except ImportError:
            self.skipTest('python-pptx 없음')
        self.assertEqual([f.__name__ for f in deck_sections.SECTIONS], [f.__name__ for f in pptx_sections.SECTIONS])


class TestNearlyEmptyReport(unittest.TestCase):
    """사건 정보도 없는 거의 빈 보고서로도 두 빌더가 멈추지 않는다 (전에는 .pptx가 0줄짜리 표에서 멈췄다)"""
    DATA = {'meta': {'kind': '물건추천', 'type': '아파트', 'title': '거의 빈 보고서'}}

    def test_pptx(self):
        try:
            import build_slides
        except ImportError:
            self.skipTest('python-pptx 없음')
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'a.pptx')
            count, maps = build_slides.build(dict(self.DATA), d, None, out, build_slides.DEFAULT_TEMPLATE)
            self.assertTrue(os.path.getsize(out) > 0)
            self.assertGreaterEqual(count, 5)                             # 표지 · 구분 장 · 개요 · 입지 · 결론 …
            self.assertEqual(maps, [])

    def test_deck(self):
        import build_deck, tempfile
        with tempfile.TemporaryDirectory() as d:
            deck, assets, sections, title, maps = build_deck.build(dict(self.DATA), d, None, os.path.join(d, '_work'))
            self.assertEqual(title, '물건추천')
            self.assertIn('cover', [sid for sid, _ in deck.slides])


if __name__ == '__main__':
    unittest.main()
