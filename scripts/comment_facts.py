#!/usr/bin/env python3
"""AI 코멘트 근거 자료 — 발표자의 가정(수익률 표)과 그 보고서에 들어 있는 조사 값을 나란히 뽑아 글자로 보여 준다.

사용법:
  python3 comment_facts.py 보고서.html        (또는 data.json)

- 기준 숫자는 스킬에 없다. **그 보고서를 만들 때 조사한 값**(매매 · 월세 · 전세 사례, 인근 낙찰사례, 중개사 답, 지금 임차 조건)이 기준이다.
  시장이 바뀌면 조사 값이 바뀌고 기준도 따라 바뀐다.
- 수익률은 보고서 · 슬라이드와 같은 식(slide_data.calc_cases)으로 계산해 보여 준다 — Claude가 직접 계산하지 않는다.
- 여기서는 판단하지 않는다. 무엇을 짚을지는 references/slides.md의 'AI 코멘트' 규칙으로 정한다.

출력은 PARTS에 적힌 순서대로 나온다 — 부분마다 함수 하나. 부분을 더할 때는 함수를 쓰고 PARTS에 넣는다.

필요: pillow (slide_data.py가 쓴다)
"""
import datetime, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from slide_content import Report, auction_ongoing, marker_name  # noqa: E402
from slide_data import calc_cases, has, lines, load, pct, unmark, won  # noqa: E402

CLIP, MANY = 150, 12                                # 한 값에서 보여 줄 글자 수 · 한 목록에서 보여 줄 줄 수
UNKNOWN = ('미상', '확인 필요', '확인필요', '확인 요', '불명', '알 수 없', '모름', '미확인')
WHERE = {'auction': '물건 개요', 'location': '입지', 'region': '해당지역 조사', 'building': '물건 현황', 'saleStatus': '물건 현황', 'rights': '권리 분석',
         'appraisal': '감정평가서', 'photos': '현장 사진', 'photoNotes': '현장 사진', 'mgmt': '점유 · 관리 확인', 'market': '시세', 'brokers': '부동산 조사',
         'brokerNotes': '방문 부동산 의견 종합', 'calc': '수익률 시뮬레이션', 'conclusion': '물건 결론', 'extraSections': '추가 항목'}
RENT_TABLE_WORDS = ('월세', '전세', '임대', '전월세')
SALE_ANSWERS = {'expectSale': '예상 매매가', 'ownerFloor': '실거주자 마지노선', 'investorFloor': '투자자 마지노선', 'priceBasis': '가격 근거', 'buyerDemand': '매수 수요', 'opinion': '투자 의견'}
RENT_ANSWERS = {'expectRent': '예상 임대료', 'expectDeposit': '예상 보증금', 'tenantDemand': '임차 수요', 'rentTrend': '임대료 추세', 'mgmtFee': '관리비'}
MGMT_FACTS = (('occupy', '점유 · 임대차 현황'), ('vacancy', '공실률 · 임대 분위기'), ('unpaid', '미납 관리비'))


# ── 글자 다듬기 ──
def clip(value, limit=CLIP):
    """한 줄로 펴고(형광펜 표시도 뺀다) limit자에서 자른다"""
    text = re.sub(r'\s+', ' ', unmark(value if isinstance(value, str) else ('' if value is None else str(value)))).strip()
    return text if len(text) <= limit else text[:limit - 1] + '…'


def join(*parts):
    return ' · '.join(p for p in (clip(x) for x in parts) if p)


def days_ago(text, today):
    """글자에서 날짜를 찾아 오늘까지 며칠 지났는지 — 날짜가 없거나 이상하면 None"""
    m = re.search(r'(\d{4})\D{1,2}(\d{1,2})\D{1,2}(\d{1,2})', str(text or ''))
    if not m:
        return None
    try:
        return (today - datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
    except ValueError:
        return None


def pin_text(marker):
    """지도 핀 한 개 — 이름 · 가격 · 내용 ([현장] = 현장에서 들은 사례)"""
    detail = ' / '.join(lines(marker.get('lines'))) or marker.get('note')
    return join(marker_name(marker), marker.get('key'), detail) + (' [현장]' if marker.get('src') == 'field' else '')


def field_case_text(case):
    return join(case.get('place'), case.get('spec'), case.get('price'), case.get('source'), case.get('date'), case.get('memo'))


def comp_text(comp, *prices):
    """비교 물건 카드 한 개 — prices = 보여 줄 값의 키(매매 · 월세 · 전세 · 수익률)"""
    name = ('[본건] ' if comp.get('self') else '') + str(comp.get('name', ''))
    shown = [f'{key} {comp.get(key)}' if has(comp.get(key)) else '' for key in prices]
    return join(name, comp.get('group'), *shown, comp.get('specs'))


def broker_line(broker, labels, brief_key):
    """중개사 한 곳이 한 말 — labels에 든 질문의 답, 답이 없으면 한 줄 요약(brief)"""
    answers = broker.get('answers') or {}
    said = ' / '.join(f'{label}: {clip(answers[key], 110)}' for key, label in labels.items() if has(answers.get(key)))
    brief = (broker.get('brief') or {}).get(brief_key)
    return f'  - {clip(broker.get("name", ""), 30)} — ' + (said or (f'요약: {clip(brief)}' if has(brief) else '답 없음'))


def is_rent_table(table):
    return any(word in str(table.get('title', '')) for word in RENT_TABLE_WORDS)


def table_text(table):
    """표의 제목 · 칸 이름 · 값을 한 덩어리 글자로 (어떤 낱말이 들어 있는지 볼 때)"""
    cells = (c for r in table['rows'] for c in (r if isinstance(r, list) else [r]))
    return str(table.get('title', '')) + ' '.join(str(c) for c in (table.get('cols') or [])) + ' '.join(str(c) for c in cells)


class FactSheet:
    """근거 자료를 줄 단위로 모은다. 끝에 한꺼번에 적을 것(비어 있는 곳 · 견줄 자료 건수)도 여기 모아 둔다."""

    def __init__(self, report, today):
        self.report, self.today = report, today
        self.lines = []
        self.empty = []                              # '비어 있는 곳'에 적을 문장
        self.counts = {}                             # 견줄 자료 건수 {종류: 건수} (지도 핀 · 현장 사례)
        self.also = {}                               # 건수에는 안 잡히지만 표 · 비교 카드로는 있는 종류
        market = report.market
        self.markers = report.markers_by_kind()
        self.field_cases = [f for f in (market.get('field') or []) if isinstance(f, dict)]
        self.comps = [c for c in (market.get('comps') or []) if isinstance(c, dict)]
        self.tables = [t for t in (market.get('tables') or []) if isinstance(t, dict) and has(t.get('rows'))]

    def add(self, line):
        self.lines.append(line)

    def listing(self, items, text, many=MANY):
        """목록을 many줄까지 — 넘으면 '외 n건'"""
        for item in items[:many]:
            self.add('  - ' + text(item))
        if len(items) > many:
            self.add(f'  - (외 {len(items) - many}건 — 보고서 참고)')

    def table(self, table, many=8):
        """표를 many줄까지 — 넘으면 '외 n줄'"""
        cols, rows = table.get('cols') or [], table.get('rows') or []
        if cols:
            self.add('  | ' + ' | '.join(clip(c, 30) for c in cols))
        for r in rows[:many]:
            self.add('  | ' + ' | '.join(clip(c, 40) for c in (r if isinstance(r, list) else [r])))
        if len(rows) > many:
            self.add(f'  | (외 {len(rows) - many}줄)')

    def titled_tables(self, pick):
        for table in [t for t in self.tables if pick(t)]:
            note = f' ({clip(table.get("note"), 80)})' if has(table.get('note')) else ''
            self.add(f'표 "{clip(table.get("title"), 60)}" {len(table["rows"])}줄' + note + ':')
            self.table(table)

    def tables_mention(self, *words):
        return any(word in table_text(table) for table in self.tables for word in words)

    def part(self, title, write):
        """한 부분(## 제목)을 쓴다 — 자료 꼴이 예상과 달라 그 부분이 틀어져도 나머지는 보여 준다"""
        self.add('')
        self.add(f'## {title}')
        try:
            write(self)
        except Exception as e:
            self.add(f'  (이 부분은 읽지 못했어요: {type(e).__name__}: {e})')


# ── 부분 ──
def header(sheet):
    meta, auction = sheet.report.meta, sheet.report.auction
    sheet.add(f'# AI 코멘트 근거 자료 — {clip(meta.get("title") or meta.get("pinLabel") or "")}')
    sheet.add(join(meta.get('kind'), meta.get('type'), auction.get('caseNo'), f'감정가 {won(auction["appraisal"])}원' if auction.get('appraisal') else '',
                   f'최저가 {won(auction["minPrice"])}원' if auction.get('minPrice') else '', f'매각기일 {auction["saleDate"]}' if auction.get('saleDate') else ''))
    dates = []
    for label, key in (('시세 조회일', 'fetchedAt'), ('작성일', 'date'), ('임장일', 'fieldDate')):
        if has(meta.get(key)):
            days = days_ago(meta[key], sheet.today)
            dates.append(f'{label} {meta[key]}' + (f' ({days}일 전)' if days is not None and days >= 0 else ''))
    sheet.add('날짜: ' + (' · '.join(dates) if dates else '없음') + f' · 오늘 {sheet.today.isoformat()}')
    if sheet.report.malformed:                       # 객체여야 할 자리에 글자 · 목록이 들어 있다 — 빈 것으로 읽었다고 알린다
        sheet.add('자료 꼴이 틀려 읽지 못한 부분(빈 것으로 봤다): ' + ' · '.join(sheet.report.malformed))
    if not has(meta.get('fetchedAt')):
        sheet.empty.append('시세 조회일(meta.fetchedAt)이 없다 — 시세가 언제 것인지 알 수 없다')


def assumptions(sheet):
    """발표자의 가정 — 수익률 표의 Case마다 입찰가 · 대출 · 임대 · 매도가와 그것으로 계산한 수익률"""
    calc = sheet.report.calc
    cases = calc_cases(sheet.report.data)
    given = set((calc.get('defaults') or {}).keys())                    # 보고서에 직접 적은 가정
    for case in calc.get('cases') or []:
        given |= set(case.keys()) if isinstance(case, dict) else set()
    source = lambda key: '보고서에 적은 값' if key in given else '스킬 기본값 그대로(보고서에 적지 않음)'
    sheet.add('대출 조건: ' + ' · '.join(f'{label} ' + source(key) for label, key in (('대출 비율', 'ltv'), ('금리', 'rate'))))
    if not cases:
        sheet.add('  (수익률 Case 없음)')
        sheet.empty.append('수익률 시뮬레이션: Case가 없다')
        return
    for i, (case, result) in enumerate(cases):
        label = case.get('label') or f'Case {i + 1}'
        given_amount = lambda key: float(case.get(key) or 0)
        amount = lambda key: won(case.get(key)) if given_amount(key) else '없음'
        rent_yield = lambda key: pct(result[key]) if given_amount('rent') else '-'
        sheet.add(f'- {clip(label, 40)}: 낙찰가 {won(case.get("bid"))} (감정가 대비 {pct(result["bidRate"])}) · 대출 {pct(case.get("ltv"), 0)} · 금리 {pct(case.get("rate"))} · '
                  f'보증금 {amount("deposit")} · 월세 {amount("rent")} · 한 달 이자 {won(result["monthInt"])} · 실투자금 {won(result["realInvest"])}')
        sheet.add(f'    임대 수익률(실투자 대비, 이자 뺀 뒤) {rent_yield("netYield")} · 표면 수익률 {rent_yield("grossYield")} · '
                  f'예상 매도가 {amount("sale")} · 세전 차익 {won(result["gain"]) if math.isfinite(result["gain"]) else "-"} · 세후 수익률 {pct(result["afterRate"])}')
        if not given_amount('sale'):
            sheet.empty.append(f'수익률 시뮬레이션: "{clip(label, 30)}"에 예상 매도가가 없다')
    for note in lines(calc.get('notes')):
        sheet.add('  가정 메모: ' + clip(note, 220))


def sale_evidence(sheet):
    """예상 매도가와 견줄 것 — 매매 사례(지도 · 현장 · 비교 카드 · 실거래 표)와 중개사가 말한 매매가 · 매수 수요"""
    report = sheet.report
    pins = sheet.markers.get('sale', [])
    field = [f for f in sheet.field_cases if '매매' in str(f.get('type', ''))]
    comps = [c for c in sheet.comps if has(c.get('매매'))]
    sheet.counts['매매 사례'] = len(pins) + len(field)
    sheet.also['매매 사례'] = bool(comps) or sheet.tables_mention('매매', '거래금액')
    sheet.add(f'매매 사례(지도) {len(pins)}건:')
    sheet.listing(pins, pin_text)
    if field:
        sheet.add(f'현장 조사 매매 {len(field)}건:')
        sheet.listing(field, field_case_text)
    if comps:
        sheet.add(f'비교 물건 카드(매매가 있는 것) {len(comps)}건:')
        sheet.listing(comps, lambda c: comp_text(c, '매매'))
    sheet.titled_tables(lambda t: not is_rent_table(t))
    brokers = report.brokers
    if not report.is_field and not brokers:
        sheet.add('  (물건추천 — 임장 전이라 중개사 조사 없음)')
        return
    sheet.add(f'중개사가 말한 매매가 · 매수 수요 ({len(brokers)}곳):')
    for broker in brokers:
        sheet.add(broker_line(broker, SALE_ANSWERS, 'sale'))
    sheet.counts['중개사'] = len(brokers)


def auction_evidence(sheet):
    """입찰가와 견줄 것 — 인근 낙찰사례(통계 요약 · 사례 목록)와 작성자의 해석"""
    auctions = sheet.report.auctions
    pins = sheet.markers.get('auction', [])
    rows = (auctions.get('cases') or {}).get('rows') or []
    sheet.counts['인근 낙찰사례'] = max(len(pins), len(rows))
    if has((auctions.get('summary') or {}).get('rows')):
        sheet.add('매각 통계 요약:')
        sheet.table(auctions['summary'], 6)
    if rows:
        sheet.add(f'낙찰사례 {len(rows)}건:')
        sheet.table(auctions['cases'], 10)
    elif pins:
        sheet.add(f'낙찰사례(지도) {len(pins)}건:')
        sheet.listing(pins, pin_text)
    else:
        sheet.add('  (인근 낙찰사례 없음)')
    ongoing = auction_ongoing(auctions)
    if ongoing:
        sheet.add(f'같은 단지에서 지금 진행 중인 경매 {len(ongoing["rows"])}건 (다음 기일 · 최저가 — 본건과 입찰자를 나눠 가진다):')
        sheet.table(ongoing, 8)
    for note in lines(auctions.get('bullets'))[:5]:
        sheet.add('  해석(작성자): ' + clip(note, 200))


def rent_evidence(sheet):
    """월세 · 보증금 가정과 견줄 것 — 임대 사례, 중개사가 말한 임대 조건, 지금 임차인, 관리실에서 들은 것"""
    report = sheet.report
    commercial = report.is_commercial
    rent_pins, jeonse_pins = sheet.markers.get('rent', []), sheet.markers.get('jeonse', [])
    field = [f for f in sheet.field_cases if '매매' not in str(f.get('type', ''))]
    comps = [c for c in sheet.comps if has(c.get('월세')) or has(c.get('전세'))]
    is_jeonse = lambda f: '전세' in str(f.get('type', ''))
    rent_kind = '임대 사례' if commercial else '월세 사례'
    sheet.counts[rent_kind] = len(rent_pins) + len([f for f in field if not is_jeonse(f)])
    sheet.also[rent_kind] = any(has(c.get('월세')) for c in comps) or sheet.tables_mention('월세', '임대')
    if not commercial:
        sheet.counts['전세 사례'] = len(jeonse_pins) + len([f for f in field if is_jeonse(f)])
        sheet.also['전세 사례'] = any(has(c.get('전세')) for c in comps) or sheet.tables_mention('전세', '전월세')
    sheet.add(f'{"임대" if commercial else "월세"} 사례(지도) {len(rent_pins)}건:')
    sheet.listing(rent_pins, pin_text)
    if jeonse_pins:
        sheet.add(f'전세 사례(지도) {len(jeonse_pins)}건:')
        sheet.listing(jeonse_pins, pin_text)
    if field:
        sheet.add(f'현장 조사 임대 {len(field)}건:')
        sheet.listing(field, lambda f: join(f.get('type')) + ' — ' + field_case_text(f))
    if comps:
        sheet.add(f'비교 물건 카드(임대가 있는 것) {len(comps)}건:')
        sheet.listing(comps, lambda c: comp_text(c, '월세', '전세', '수익률'))
    sheet.titled_tables(is_rent_table)
    brokers = report.brokers
    if report.is_field or brokers:
        sheet.add(f'중개사가 말한 임대 조건 ({len(brokers)}곳):')
    for broker in brokers:
        sheet.add(broker_line(broker, RENT_ANSWERS, 'rent'))
    tenants = [t for t in (report.rights.get('tenants') or []) if isinstance(t, dict)]
    sheet.add(f'지금 임차인 ({len(tenants)}명 · 권리 분석):')
    sheet.listing(tenants, lambda t: join(t.get('name'), t.get('part'), f'보증금 · 월세 {t["deposit"]}' if has(t.get('deposit')) else '', f'전입 {t["moveIn"]}' if has(t.get('moveIn')) else '',
                                          f'대항력 {t["opposing"]}' if has(t.get('opposing')) else '', t.get('note')))
    answers = report.management_answers
    for key, label in MGMT_FACTS:
        if has(answers.get(key)):
            sheet.add(f'관리실 — {label}: {clip(answers[key], 200)}')


def yield_evidence(sheet):
    """수익률과 견줄 것 — 중개사가 말한 수익률, 비교 카드의 수익률, 시세 요약 숫자"""
    report, market = sheet.report, sheet.report.market
    brokers = report.brokers
    key = 'tradeYield' if report.is_commercial else 'investorYield'
    said = [(b.get('name', ''), (b.get('answers') or {}).get(key)) for b in brokers]
    said = [(name, value) for name, value in said if has(value)]
    if report.is_field or brokers:
        sheet.add(f'중개사가 말한 {"거래 수익률" if report.is_commercial else "투자자들이 찾는 수익률"} ({len(brokers)}곳 중 {len(said)}곳이 답함):')
        sheet.listing(said, lambda x: f'{clip(x[0], 30)} — {clip(x[1])}')
    comps = [c for c in sheet.comps if has(c.get('수익률'))]
    if comps:
        sheet.add('비교 물건 카드의 수익률:')
        sheet.listing(comps, lambda c: join(c.get('name'), f'수익률 {c["수익률"]}'))
    for stat in market.get('stats') or []:
        if isinstance(stat, dict) and (has(stat.get('value')) or has(stat.get('label'))):
            sheet.add(f'시세 요약 숫자: {clip(stat.get("label"), 60)} = {clip(stat.get("value"), 60)}')
    if has(market.get('summary')):
        sheet.add('시세 한 줄 결론(작성자): ' + clip(market['summary'], 220))


def conclusion(sheet):
    """작성자가 쓴 결론 — 자료와 어긋나는지 볼 곳"""
    report, co = sheet.report, sheet.report.conclusion
    for label, key in (('결론 I', 'c1'), ('결론 II', 'c2')):
        sheet.add(f'{label}: ' + (clip(co.get(key), 300) if has(co.get(key)) else '(비어 있음)'))
        if not has(co.get(key)):
            sheet.empty.append(f'물건 결론: {label}이 비어 있다')
    for label, key in (('장점', 'pros'), ('단점', 'cons'), ('리스크', 'risks')):
        items = lines(co.get(key))
        sheet.add(f'{label} {len(items)}개: ' + (' / '.join(clip(x, 90) for x in items) if items else '(비어 있음)'))
        if not items:
            sheet.empty.append(f'물건 결론: {label}이 비어 있다')
    if report.is_field:
        sheet.add('손품과 현장에서 달랐던 점: ' + (' / '.join(clip(x, 120) for x in lines(co.get('gap'))) if has(co.get('gap')) else '(비어 있음)'))
        if not has(co.get('gap')):
            sheet.empty.append('물건 결론: "손품과 현장에서 달랐던 점"이 비어 있다')
    for note in lines(report.broker_notes)[:6]:
        sheet.add('중개사 의견 종합(작성자): ' + clip(note, 220))


def unknown_spots(data):
    """보고서 어디든 '미상 · 확인 필요 · 모름'이 적힌 글 — ['[어느 장] (누구 —) 글']"""
    hits, seen = [], set()

    def walk(node, top, owner=''):
        if isinstance(node, dict):
            me = next((str(node[k]) for k in ('name', 'label', 'title', 'place') if isinstance(node.get(k), str) and node.get(k).strip()), owner)
            for key, value in node.items():
                if key not in ('src', 'card', 'lat', 'lng'):
                    walk(value, top, me)
        elif isinstance(node, list):
            for value in node:
                walk(value, top, owner)
        elif isinstance(node, str) and len(node) < 400 and any(w in node for w in UNKNOWN) and not node.startswith('data:'):
            text = clip(node, 140)
            text = text if (not owner or owner == node) else f'{clip(owner, 30)} — {text}'
            if (top, text) not in seen:
                seen.add((top, text))
                hits.append(f'[{WHERE.get(top, top)}] {text}')

    for top, node in data.items():
        if top not in ('meta', 'calc'):
            walk(node, top)
    return hits


def rights_and_unknowns(sheet):
    """권리 분석의 핵심 값 · 보고서가 적어 둔 확인할 것 · '미상'이 적힌 곳"""
    rights = sheet.report.rights
    for label, key in (('말소기준권리', 'baseRight'), ('인수 금액', 'assumeAmount'), ('배당', 'dividendNote'), ('배당요구종기', 'claimDeadline')):
        if has(rights.get(key)):
            sheet.add(f'{label}: {clip(rights[key], 200)}')
    for check in lines(rights.get('checks'))[:8]:
        sheet.add('확인할 것(보고서): ' + clip(check, 200))
    for note in lines(rights.get('tenantNote'))[:5]:
        sheet.add('임차인 메모: ' + clip(note, 200))
    hits = unknown_spots(sheet.report.data)
    sheet.add(f'"미상 · 확인 필요 · 모름"이 적힌 곳 {len(hits)}군데:')
    sheet.listing(hits, lambda x: x, 20)


def empties(sheet):
    """비어 있는 곳 · 견줄 자료 건수 — 앞 부분들이 모아 둔 것을 한꺼번에 적는다"""
    report, counts = sheet.report, sheet.counts
    if report.is_field:
        if not report.brokers:
            sheet.empty.append('부동산 조사: 방문한 중개사가 0곳이다')
        if not report.photos:
            sheet.empty.append('현장 사진이 없다')
        if not has(report.management_answers):
            sheet.empty.append('점유 · 관리 확인: 관리실 조사 내용이 없다')
    else:
        counts.pop('중개사', None)                   # 물건추천은 임장 전이라 중개사 수를 세지 않는다
    for kind, n in counts.items():
        if n == 0 and not sheet.also.get(kind) and kind != '중개사':      # 중개사 0곳은 위에서 이미 적었다
            sheet.empty.append(f'{kind}: 0건 — 견줄 자료가 없다')
    sheet.add('견줄 자료 건수(지도 · 현장 사례): '
              + ' · '.join(f'{kind} {n}{"곳" if kind == "중개사" else "건"}' + (' (+표 · 비교 카드)' if sheet.also.get(kind) else '') for kind, n in counts.items()))
    for line in sheet.empty:
        sheet.add('- ' + line)
    if not sheet.empty:
        sheet.add('  (비어 있는 곳 없음)')


PARTS = (('수익률 시뮬레이션 — 발표자의 가정 (계산은 보고서와 같은 식)', assumptions),
         ('예상 매도가와 견줄 것 — 매매 사례 · 중개사', sale_evidence),
         ('입찰가와 견줄 것 — 인근 낙찰사례', auction_evidence),
         ('월세 · 보증금 가정과 견줄 것 — 임대 사례 · 중개사 · 지금 임차 조건', rent_evidence),
         ('수익률과 견줄 것 — 중개사가 말한 수익률 · 시세 요약', yield_evidence),
         ('물건 결론 — 작성자가 쓴 것 (자료와 어긋나는지 볼 곳)', conclusion),
         ('권리 분석 · 직접 확인할 것', rights_and_unknowns),
         ('비어 있는 곳', empties))


def facts(S, today=None):
    """보고서 자료 → 글자 줄 목록"""
    sheet = FactSheet(Report(S), today or datetime.date.today())
    header(sheet)
    for title, write in PARTS:
        sheet.part(title, write)
    return sheet.lines


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    args = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(args) != 1:
        print(__doc__)
        sys.exit(1)
    if not os.path.exists(args[0]):
        sys.exit(f'입력 파일이 없어요: {args[0]}')
    S, _, _ = load(args[0])
    if not isinstance(S, dict):
        sys.exit('보고서 자료를 읽지 못했어요 (자료가 객체가 아니에요)')
    print('\n'.join(facts(S)))


if __name__ == '__main__':
    main()
