"""comment_facts.py(AI 코멘트 근거 자료) 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_comment_facts.py" -v
"""
import datetime, json, os, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comment_facts as cf  # noqa: E402
from test_build_deck import fake  # noqa: E402

TODAY = datetime.date(2026, 11, 17)


def text(data):
    return '\n'.join(cf.facts(data, TODAY))


def small():
    """견줄 자료가 종류별로 하나씩 있는 가짜 임장보고서"""
    return {
        'meta': {'kind': '임장보고서', 'type': '오피스텔', 'title': '가짜오피스텔 502호', 'fetchedAt': '2026-11-09', 'date': '2026.11.10'},
        'auction': {'caseNo': '2099타경1', 'appraisal': 200000000, 'minPrice': 140000000},
        'market': {'map': {'markers': [{'kind': 'sale', 'label': '가짜A', 'key': '==1.9억==', 'lines': ['2026.10 실거래'], 'src': 'field'},
                                       {'kind': 'rent', 'label': '가짜B', 'sub': '가짜빌딩', 'note': '1,000/70'},
                                       {'kind': 'jeonse', 'label': '가짜C', 'note': '전세 1.5억'},
                                       {'kind': 'auction', 'label': '가짜D', 'key': '낙찰 1.6억 (80%)'}]},
                   'field': [{'type': '매매', 'place': '가짜E 3층', 'price': '1.85억', 'source': '가짜부동산', 'date': '2026.11.15'}],
                   'comps': [{'name': '가짜F', 'group': '주변 매물', '월세': '1,000/75', '수익률': '5.1%'}],
                   'tables': [{'title': '가짜동 매매 실거래', 'cols': ['계약일', '거래금액'], 'rows': [['2026.10.01', '19,000']] * 10},
                              {'title': '가짜동 전월세 실거래', 'cols': ['계약일', '보증금', '월세'], 'rows': [['2026.10.02', '1,000', '70']]}],
                   'auctions': {'summary': {'cols': ['구분', '낙찰가율'], 'rows': [['오피스텔 6개월', '78%']]}, 'cases': {'cols': ['사건', '낙찰가율'], 'rows': [['2098타경9', '81%']]},
                                'bullets': ['낙찰가율 78~81%']}},
        'brokers': [{'name': '가짜부동산', 'answers': {'expectSale': '1.8억도 어렵다', 'expectRent': '1,000/65', 'investorYield': '6%는 나와야 산다', 'buyerDemand': '거의 없음'}},
                    {'name': '둘째부동산', 'brief': {'sale': '1.9억 안팎', 'rent': '1,000/70'}}],
        'rights': {'baseRight': '2022.01.01 근저당', 'assumeAmount': '없음', 'checks': ['관리비 미납액'],
                   'tenants': [{'name': '김○○', 'part': '주거 미상', 'deposit': '1,000만 / 월 60만', 'moveIn': '2024.01.01', 'opposing': '없음'}]},
        'mgmt': {'answers': {'unpaid': '확인 필요'}},
        'photos': [{'src': 'x.jpg'}],
        'calc': {'defaults': {'rate': 0.06, 'deposit': 10000000, 'rent': 700000}, 'cases': [{'label': '가짜 Case', 'bid': 150000000, 'sale': 195000000}], 'notes': ['월세 70만 가정']},
        'conclusion': {'c1': '1.5억에 입찰', 'pros': ['역 5분'], 'cons': ['관리비 높음'], 'risks': ['매수 수요 약함']},
    }


class TestFacts(unittest.TestCase):
    def test_assumptions_sit_next_to_surveyed_values(self):
        s = text(small())
        self.assertTrue(s.startswith('# AI 코멘트 근거 자료 — 가짜오피스텔 502호'))
        # 발표자의 가정: 보고서와 같은 식으로 계산한 값 (낙찰가 1.5억 · 대출 80% = 1.2억 · 금리 6% → 한 달 이자 60만 · 보증금 1,000만 · 월세 70만)
        # 취득 비용 = 취득세 600만(4%) + 교육세 60만 + 농특세 30만 + 채권 100만 + 법무 100만 = 890만 → 총 매입 1억 5,890만 · 실투자금 2,890만
        # 임대 수익률 (70만−60만)×12 ÷ 2,890만 = 4.2% · 세전 차익 1.95억 − 1억 5,890만 = 3,610만 · 세후 3,610만×0.91 ÷ 2,890만 = 113.7%
        self.assertIn('- 가짜 Case: 낙찰가 150,000,000 (감정가 대비 75.0%) · 대출 80% · 금리 6.0% · 보증금 10,000,000 · 월세 700,000 · 한 달 이자 600,000 · 실투자금 28,900,000', s)
        self.assertIn('임대 수익률(실투자 대비, 이자 뺀 뒤) 4.2% · 표면 수익률 6.0% · 예상 매도가 195,000,000 · 세전 차익 36,100,000 · 세후 수익률 113.7%', s)
        self.assertIn('가정 메모: 월세 70만 가정', s)
        # 견줄 조사 값: 종류별로 제자리에
        order = [s.index(h) for h in ('## 수익률 시뮬레이션', '## 예상 매도가와 견줄 것', '## 입찰가와 견줄 것', '## 월세 · 보증금 가정과 견줄 것', '## 수익률과 견줄 것', '## 물건 결론',
                                      '## 권리 분석', '## 비어 있는 곳')]
        self.assertEqual(order, sorted(order))
        part = lambda a, b: s[s.index(a):s.index(b)]
        sale = part('## 예상 매도가와 견줄 것', '## 입찰가와 견줄 것')
        self.assertIn('가짜A · 1.9억 · 2026.10 실거래 [현장]', sale)                       # 형광펜 표시는 빼고, 현장 사례는 표시
        self.assertIn('가짜E 3층 · 1.85억 · 가짜부동산 · 2026.11.15', sale)
        self.assertIn('표 "가짜동 매매 실거래" 10줄', sale)
        self.assertIn('(외 2줄)', sale)
        self.assertNotIn('전월세', sale)
        self.assertIn('가짜부동산 — 예상 매매가: 1.8억도 어렵다 / 매수 수요: 거의 없음', sale)
        self.assertIn('둘째부동산 — 요약: 1.9억 안팎', sale)
        self.assertIn('| 2098타경9 | 81%', part('## 입찰가와 견줄 것', '## 월세 · 보증금'))
        rent = part('## 월세 · 보증금 가정과 견줄 것', '## 수익률과 견줄 것')
        for must in ('가짜B (가짜빌딩) · 1,000/70', '가짜C · 전세 1.5억', '표 "가짜동 전월세 실거래" 1줄', '가짜부동산 — 예상 임대료: 1,000/65',
                     '김○○ · 주거 미상 · 보증금 · 월세 1,000만 / 월 60만 · 전입 2024.01.01 · 대항력 없음', '관리실 — 미납 관리비: 확인 필요'):
            self.assertIn(must, rent)
        self.assertIn('중개사가 말한 투자자들이 찾는 수익률 (2곳 중 1곳이 답함):\n  - 가짜부동산 — 6%는 나와야 산다', s)
        self.assertIn('견줄 자료 건수(지도 · 현장 사례): 매매 사례 2건 (+표 · 비교 카드) · 중개사 2곳 · 인근 낙찰사례 1건 · 월세 사례 1건 (+표 · 비교 카드) · 전세 사례 1건 (+표 · 비교 카드)', s)

    def test_loan_terms_dates_and_unknowns(self):
        s = text(small())
        self.assertIn('대출 조건: 대출 비율 스킬 기본값 그대로(보고서에 적지 않음) · 금리 보고서에 적은 값', s)
        self.assertIn('날짜: 시세 조회일 2026-11-09 (8일 전) · 작성일 2026.11.10 (7일 전) · 오늘 2026-11-17', s)
        self.assertIn('[권리 분석] 김○○ — 주거 미상', s)                                    # 누구의 미상인지 같이
        self.assertIn('[점유 · 관리 확인] 확인 필요', s)
        self.assertIn('확인할 것(보고서): 관리비 미납액', s)
        d = small()
        del d['meta']['fetchedAt']
        d['calc'] = {'cases': [{'bid': 150000000}]}
        s = text(d)
        self.assertIn('금리 스킬 기본값 그대로', s)
        self.assertIn('- 시세 조회일(meta.fetchedAt)이 없다', s)
        self.assertIn('- 수익률 시뮬레이션: "Case 1"에 예상 매도가가 없다', s)

    def test_empty_places(self):
        d = small()
        d.update(brokers=[], photos=[], mgmt={}, conclusion={'c1': '1.5억에 입찰'})
        d['market'] = {}
        s = text(d)
        tail = s[s.index('## 비어 있는 곳'):]
        for must in ('물건 결론: 결론 II이 비어 있다', '물건 결론: 장점이 비어 있다', '물건 결론: 리스크이 비어 있다', '"손품과 현장에서 달랐던 점"이 비어 있다', '부동산 조사: 방문한 중개사가 0곳이다',
                     '현장 사진이 없다', '관리실 조사 내용이 없다', '매매 사례: 0건 — 견줄 자료가 없다', '월세 사례: 0건', '전세 사례: 0건', '인근 낙찰사례: 0건'):
            self.assertIn(must, tail)
        self.assertEqual(tail.count('중개사'), 2)                                            # 건수 줄 + "0곳이다" 한 번씩 — 두 번 짚지 않는다
        d['meta']['kind'] = '물건추천'                                                      # 임장 전: 중개사 · 사진 · 관리실은 없는 게 정상
        tail = text(d)
        self.assertIn('(물건추천 — 임장 전이라 중개사 조사 없음)', tail)
        tail = tail[tail.index('## 비어 있는 곳'):]
        for no in ('중개사', '현장 사진', '관리실', '손품과 현장'):
            self.assertNotIn(no, tail)
        d['meta']['type'] = '근린상가'
        self.assertIn('임대 사례: 0건', text(d))
        self.assertNotIn('전세 사례', text(d))

    def test_bad_shapes_do_not_stop_the_rest(self):
        junk = {'meta': {'kind': '임장보고서', 'type': '오피스텔'}, 'market': {'map': {'markers': ['x', None]}, 'tables': 'x', 'comps': [1], 'auctions': 'x', 'field': [None]},
                'brokers': [None, {'name': 3, 'answers': 'x'}], 'rights': {'tenants': 'x'}, 'calc': {'cases': ['x'], 'defaults': 3}, 'conclusion': {'pros': 5}}
        for d in (junk, {}, {'meta': {}}):
            s = text(d)
            self.assertIn('## 비어 있는 곳', s)
            self.assertIn('## 물건 결론', s)
        self.assertIn('읽지 못했어요', text(junk))
        for d in (fake(), fake('물건추천', big=False)):                                       # 슬라이드 테스트의 가짜 자료 전체
            s = text(d)
            self.assertNotIn('읽지 못했어요', s)
            self.assertLess(len(s), 20000)                                                  # 사례가 많아도 줄여서 보여 준다

    def test_ongoing_auctions_are_listed(self):
        d = small()
        d.setdefault('market', {}).setdefault('auctions', {})['ongoing'] = {
            'cols': ['사건번호', '호실', '다음 기일', '최저가'], 'rows': [['2099타경7', '가짜빌 301호', '2026.12.15', '1.2억 (64%)']]}
        s = text(d)
        bid = s[s.index('## 입찰가와 견줄 것'):s.index('## 월세 · 보증금')]
        self.assertIn('같은 단지에서 지금 진행 중인 경매 1건', bid)
        self.assertIn('| 2099타경7 | 가짜빌 301호 | 2026.12.15 | 1.2억 (64%)', bid)
        self.assertNotIn('진행 중인 경매', text(small()))                              # 없으면 적지 않는다

    def test_wrong_top_level_shapes_are_reported_not_fatal(self):
        """객체여야 할 자리에 글자 · 목록이 있어도 멈추지 않고, 어느 부분을 못 읽었는지 알려 준다"""
        for d in ({'meta': '글자'}, {'market': [1, 2]}, {'meta': {}, 'rights': '글자', 'calc': [1], 'conclusion': ['a'], 'brokers': {'a': 1}}):
            s = text(d)
            self.assertIn('## 비어 있는 곳', s)
            self.assertIn('자료 꼴이 틀려 읽지 못한 부분', s)
        self.assertIn('읽지 못한 부분(빈 것으로 봤다): meta', text({'meta': '글자'}))
        self.assertIn('rights · calc · conclusion', text({'meta': {}, 'rights': '글자', 'calc': [1], 'conclusion': ['a']}))
        self.assertNotIn('자료 꼴이 틀려', text(small()))


class TestCli(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_cli(self, *args):
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'comment_facts.py')] + list(args), capture_output=True, env=env)
        return r.returncode, r.stdout.decode('utf-8', 'replace'), r.stderr.decode('utf-8', 'replace')

    def test_json_and_html(self):
        js, html = os.path.join(self.d, 'data.json'), os.path.join(self.d, 'report.html')
        with open(js, 'w', encoding='utf-8') as f:
            json.dump(small(), f, ensure_ascii=False)
        with open(html, 'w', encoding='utf-8') as f:
            f.write('<html><script id="report-data" type="application/json">' + json.dumps(small(), ensure_ascii=False).replace('</', '<\\/') + '</script></html>')
        for src in (js, html):
            code, out, err = self.run_cli(src)
            self.assertEqual(code, 0, err)
            self.assertTrue(out.startswith('# AI 코멘트 근거 자료 — 가짜오피스텔 502호'))
            self.assertIn('## 비어 있는 곳', out)
        code, out, err = self.run_cli(os.path.join(self.d, '없는파일.html'))
        self.assertNotEqual(code, 0)
        self.assertIn('입력 파일이 없어요', err)
        self.assertNotIn('Traceback', err)
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn('사용법', out)


if __name__ == '__main__':
    unittest.main()
