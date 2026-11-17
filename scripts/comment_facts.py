#!/usr/bin/env python3
"""AI 코멘트 근거 자료 — 발표자의 가정(수익률 표)과 그 보고서에 들어 있는 조사 값을 나란히 뽑아 글자로 보여 준다.

사용법:
  python3 comment_facts.py 보고서.html        (또는 data.json)

- 기준 숫자는 스킬에 없다. **그 보고서를 만들 때 조사한 값**(매매 · 월세 · 전세 사례, 인근 낙찰사례, 중개사 답, 지금 임차 조건)이 기준이다.
  시장이 바뀌면 조사 값이 바뀌고 기준도 따라 바뀐다.
- 수익률은 보고서 · 슬라이드와 같은 식(slide_data.calc_cases)으로 계산해 보여 준다 — Claude가 직접 계산하지 않는다.
- 여기서는 판단하지 않는다. 무엇을 짚을지는 references/slides.md의 'AI 코멘트' 규칙으로 정한다.

필요: pillow (slide_data.py가 쓴다)
"""
import datetime, math, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from slide_data import calc_cases, has, lines, load, pct, unmark, won  # noqa: E402

CLIP, MANY = 150, 12
UNKNOWN = ('미상', '확인 필요', '확인필요', '확인 요', '불명', '알 수 없', '모름', '미확인')
WHERE = {'auction': '물건 개요', 'location': '입지', 'region': '해당지역 조사', 'building': '물건 현황', 'saleStatus': '물건 현황', 'rights': '권리 분석',
         'appraisal': '감정평가서', 'photos': '현장 사진', 'photoNotes': '현장 사진', 'mgmt': '점유 · 관리 확인', 'market': '시세', 'brokers': '부동산 조사',
         'brokerNotes': '방문 부동산 의견 종합', 'calc': '수익률 시뮬레이션', 'conclusion': '물건 결론', 'extraSections': '추가 항목'}


def t(v, n=CLIP):
    s = re.sub(r'\s+', ' ', unmark(v if isinstance(v, str) else ('' if v is None else str(v)))).strip()
    return s if len(s) <= n else s[:n - 1] + '…'


def join(*parts):
    return ' · '.join(p for p in (t(x) for x in parts) if p)


def days_ago(text, today):
    m = re.search(r'(\d{4})\D{1,2}(\d{1,2})\D{1,2}(\d{1,2})', str(text or ''))
    if not m:
        return None
    try:
        return (today - datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))).days
    except ValueError:
        return None


def some(items, fmt, out, many=MANY):
    for x in items[:many]:
        out.append('  - ' + fmt(x))
    if len(items) > many:
        out.append(f'  - (외 {len(items) - many}건 — 보고서 참고)')


def table_rows(tb, out, many=8):
    cols, rows = tb.get('cols') or [], tb.get('rows') or []
    if cols:
        out.append('  | ' + ' | '.join(t(c, 30) for c in cols))
    for r in rows[:many]:
        out.append('  | ' + ' | '.join(t(c, 40) for c in (r if isinstance(r, list) else [r])))
    if len(rows) > many:
        out.append(f'  | (외 {len(rows) - many}줄)')


def facts(S, today=None):
    """보고서 자료 → 글자 줄 목록. 한 부분이 틀어져도 나머지는 나오게 부분마다 따로 감싼다."""
    today = today or datetime.date.today()
    M, A, MK = S.get('meta') or {}, S.get('auction') or {}, S.get('market') or {}
    R, CO, CA = S.get('rights') or {}, S.get('conclusion') or {}, S.get('calc') or {}
    field = M.get('kind') != '물건추천'
    commercial = M.get('type') in ('근린상가', '지식산업센터')
    BR = [b for b in (S.get('brokers') or []) if isinstance(b, dict)]
    marks = {}
    for m in (MK.get('map') or {}).get('markers') or []:
        if isinstance(m, dict):
            marks.setdefault(m.get('kind') if m.get('kind') in ('rent', 'jeonse', 'sale', 'auction') else 'rent', []).append(m)
    fld = [f for f in (MK.get('field') or []) if isinstance(f, dict)]
    comps = [c for c in (MK.get('comps') or []) if isinstance(c, dict)]
    AU = MK.get('auctions') or {}
    pin = lambda m: join(m.get('label', '') + (f' ({m["sub"]})' if m.get('sub') else ''), m.get('key'), ' / '.join(lines(m.get('lines'))) or m.get('note')) + (' [현장]' if m.get('src') == 'field' else '')
    fline = lambda f: join(f.get('place'), f.get('spec'), f.get('price'), f.get('source'), f.get('date'), f.get('memo'))
    ans = lambda b, *keys: [(k, (b.get('answers') or {}).get(k)) for k in keys if has((b.get('answers') or {}).get(k))]
    tabs = [tb for tb in (MK.get('tables') or []) if isinstance(tb, dict) and has(tb.get('rows'))]
    rentish = lambda tb: any(w in str(tb.get('title', '')) for w in ('월세', '전세', '임대', '전월세'))
    blob = lambda tb: str(tb.get('title', '')) + ' '.join(str(c) for c in (tb.get('cols') or [])) + ' '.join(str(c) for r in tb['rows'] for c in (r if isinstance(r, list) else [r]))
    in_tabs = lambda *words: any(w in blob(tb) for tb in tabs for w in words)
    empty, count, also, out = [], {}, {}, []

    def show_tabs(pick):
        for tb in [x for x in tabs if pick(x)]:
            out.append(f'표 "{t(tb.get("title"), 60)}" {len(tb["rows"])}줄' + (f' ({t(tb.get("note"), 80)})' if has(tb.get('note')) else '') + ':')
            table_rows(tb, out)

    def part(title, fn):
        out.append('')
        out.append(f'## {title}')
        try:
            fn()
        except Exception as e:                      # 자료 꼴이 예상과 달라도 나머지는 보여 준다
            out.append(f'  (이 부분은 읽지 못했어요: {type(e).__name__}: {e})')

    # ── 머리 ──
    out.append(f'# AI 코멘트 근거 자료 — {t(M.get("title") or M.get("pinLabel") or "")}')
    out.append(join(M.get('kind'), M.get('type'), A.get('caseNo'), f'감정가 {won(A["appraisal"])}원' if A.get('appraisal') else '', f'최저가 {won(A["minPrice"])}원' if A.get('minPrice') else '',
                    f'매각기일 {A["saleDate"]}' if A.get('saleDate') else ''))
    dts = []
    for lab, key in (('시세 조회일', 'fetchedAt'), ('작성일', 'date'), ('임장일', 'fieldDate')):
        if has(M.get(key)):
            d = days_ago(M[key], today)
            dts.append(f'{lab} {M[key]}' + (f' ({d}일 전)' if d is not None and d >= 0 else ''))
    out.append('날짜: ' + (' · '.join(dts) if dts else '없음') + f' · 오늘 {today.isoformat()}')
    if not has(M.get('fetchedAt')):
        empty.append('시세 조회일(meta.fetchedAt)이 없다 — 시세가 언제 것인지 알 수 없다')

    # ── 발표자의 가정 ──
    def p_calc():
        cases = calc_cases(S)
        given = set((CA.get('defaults') or {}).keys())
        for c0 in CA.get('cases') or []:
            given |= set(c0.keys()) if isinstance(c0, dict) else set()
        out.append('대출 조건: ' + ' · '.join(f'{lab} ' + ('보고서에 적은 값' if k in given else '스킬 기본값 그대로(보고서에 적지 않음)') for lab, k in (('대출 비율', 'ltv'), ('금리', 'rate'))))
        if not cases:
            out.append('  (수익률 Case 없음)')
            empty.append('수익률 시뮬레이션: Case가 없다')
            return
        for i, (c, r) in enumerate(cases):
            n = lambda k: float(c.get(k) or 0)
            out.append(f'- {t(c.get("label") or f"Case {i + 1}", 40)}: 낙찰가 {won(c.get("bid"))} (감정가 대비 {pct(r["bidRate"])}) · 대출 {pct(c.get("ltv"), 0)} · 금리 {pct(c.get("rate"))} · '
                       f'보증금 {won(c.get("deposit")) if n("deposit") else "없음"} · 월세 {won(c.get("rent")) if n("rent") else "없음"} · 한 달 이자 {won(r["monthInt"])} · 실투자금 {won(r["realInvest"])}')
            out.append(f'    임대 수익률(실투자 대비, 이자 뺀 뒤) {pct(r["netYield"]) if n("rent") else "-"} · 표면 수익률 {pct(r["grossYield"]) if n("rent") else "-"} · '
                       f'예상 매도가 {won(c.get("sale")) if n("sale") else "없음"} · 세전 차익 {won(r["gain"]) if math.isfinite(r["gain"]) else "-"} · 세후 수익률 {pct(r["afterRate"])}')
            if not n('sale'):
                empty.append(f'수익률 시뮬레이션: "{t(c.get("label") or f"Case {i + 1}", 30)}"에 예상 매도가가 없다')
        for x in lines(CA.get('notes')):
            out.append('  가정 메모: ' + t(x, 220))
    part('수익률 시뮬레이션 — 발표자의 가정 (계산은 보고서와 같은 식)', p_calc)

    # ── 견줄 조사 값 ──
    def p_sale():
        ms = marks.get('sale', [])
        fs = [f for f in fld if '매매' in str(f.get('type', ''))]
        cs = [c for c in comps if has(c.get('매매'))]
        count['매매 사례'] = len(ms) + len(fs)
        also['매매 사례'] = bool(cs) or in_tabs('매매', '거래금액')
        out.append(f'매매 사례(지도) {len(ms)}건:')
        some(ms, pin, out)
        if fs:
            out.append(f'현장 조사 매매 {len(fs)}건:')
            some(fs, fline, out)
        if cs:
            out.append(f'비교 물건 카드(매매가 있는 것) {len(cs)}건:')
            some(cs, lambda c: join(('[본건] ' if c.get('self') else '') + str(c.get('name', '')), c.get('group'), f'매매 {c.get("매매")}', c.get('specs')), out)
        show_tabs(lambda tb: not rentish(tb))
        if not field and not BR:
            out.append('  (물건추천 — 임장 전이라 중개사 조사 없음)')
            return
        got = [(b.get('name', ''), ans(b, 'expectSale', 'ownerFloor', 'investorFloor', 'priceBasis', 'buyerDemand', 'opinion'), (b.get('brief') or {}).get('sale')) for b in BR]
        out.append(f'중개사가 말한 매매가 · 매수 수요 ({len(BR)}곳):')
        names = {'expectSale': '예상 매매가', 'ownerFloor': '실거주자 마지노선', 'investorFloor': '투자자 마지노선', 'priceBasis': '가격 근거', 'buyerDemand': '매수 수요', 'opinion': '투자 의견'}
        for name, a, brief in got:
            txt = ' / '.join(f'{names[k]}: {t(v, 110)}' for k, v in a) or (f'요약: {t(brief)}' if has(brief) else '답 없음')
            out.append(f'  - {t(name, 30)} — {txt}')
        count['중개사'] = len(BR)
    part('예상 매도가와 견줄 것 — 매매 사례 · 중개사', p_sale)

    def p_auction():
        ms = marks.get('auction', [])
        rows = ((AU.get('cases') or {}).get('rows') or []) if isinstance(AU, dict) else []
        count['인근 낙찰사례'] = max(len(ms), len(rows))
        if isinstance(AU, dict) and has((AU.get('summary') or {}).get('rows')):
            out.append('매각 통계 요약:')
            table_rows(AU['summary'], out, 6)
        if rows:
            out.append(f'낙찰사례 {len(rows)}건:')
            table_rows(AU['cases'], out, 10)
        elif ms:
            out.append(f'낙찰사례(지도) {len(ms)}건:')
            some(ms, pin, out)
        else:
            out.append('  (인근 낙찰사례 없음)')
        for x in lines(AU.get('bullets') if isinstance(AU, dict) else None)[:5]:
            out.append('  해석(작성자): ' + t(x, 200))
    part('입찰가와 견줄 것 — 인근 낙찰사례', p_auction)

    def p_rent():
        rs, js = marks.get('rent', []), marks.get('jeonse', [])
        fs = [f for f in fld if '매매' not in str(f.get('type', ''))]
        cs = [c for c in comps if has(c.get('월세')) or has(c.get('전세'))]
        rk = '임대 사례' if commercial else '월세 사례'
        count[rk] = len(rs) + len([f for f in fs if '전세' not in str(f.get('type', ''))])
        also[rk] = any(has(c.get('월세')) for c in cs) or in_tabs('월세', '임대')
        if not commercial:
            count['전세 사례'] = len(js) + len([f for f in fs if '전세' in str(f.get('type', ''))])
            also['전세 사례'] = any(has(c.get('전세')) for c in cs) or in_tabs('전세', '전월세')
        out.append(f'{"임대" if commercial else "월세"} 사례(지도) {len(rs)}건:')
        some(rs, pin, out)
        if js:
            out.append(f'전세 사례(지도) {len(js)}건:')
            some(js, pin, out)
        if fs:
            out.append(f'현장 조사 임대 {len(fs)}건:')
            some(fs, lambda f: join(f.get('type')) + ' — ' + fline(f), out)
        if cs:
            out.append(f'비교 물건 카드(임대가 있는 것) {len(cs)}건:')
            some(cs, lambda c: join(('[본건] ' if c.get('self') else '') + str(c.get('name', '')), c.get('group'), f'월세 {c["월세"]}' if has(c.get('월세')) else '', f'전세 {c["전세"]}' if has(c.get('전세')) else '',
                                    f'수익률 {c["수익률"]}' if has(c.get('수익률')) else '', c.get('specs')), out)
        show_tabs(rentish)
        names = {'expectRent': '예상 임대료', 'expectDeposit': '예상 보증금', 'tenantDemand': '임차 수요', 'rentTrend': '임대료 추세', 'mgmtFee': '관리비'}
        if field or BR:
            out.append(f'중개사가 말한 임대 조건 ({len(BR)}곳):')
        for b in BR:
            a = ans(b, 'expectRent', 'expectDeposit', 'tenantDemand', 'rentTrend', 'mgmtFee')
            txt = ' / '.join(f'{names[k]}: {t(v, 110)}' for k, v in a) or (f'요약: {t((b.get("brief") or {}).get("rent"))}' if has((b.get('brief') or {}).get('rent')) else '답 없음')
            out.append(f'  - {t(b.get("name", ""), 30)} — {txt}')
        tn = [x for x in (R.get('tenants') or []) if isinstance(x, dict)]
        out.append(f'지금 임차인 ({len(tn)}명 · 권리 분석):')
        some(tn, lambda x: join(x.get('name'), x.get('part'), f'보증금 · 월세 {x["deposit"]}' if has(x.get('deposit')) else '', f'전입 {x["moveIn"]}' if has(x.get('moveIn')) else '',
                                f'대항력 {x["opposing"]}' if has(x.get('opposing')) else '', x.get('note')), out)
        mg = (S.get('mgmt') or {}).get('answers') or {}
        for k, lab in (('occupy', '점유 · 임대차 현황'), ('vacancy', '공실률 · 임대 분위기'), ('unpaid', '미납 관리비')):
            if has(mg.get(k)):
                out.append(f'관리실 — {lab}: {t(mg[k], 200)}')
    part('월세 · 보증금 가정과 견줄 것 — 임대 사례 · 중개사 · 지금 임차 조건', p_rent)

    def p_yield():
        key = 'tradeYield' if commercial else 'investorYield'
        got = [(b.get('name', ''), (b.get('answers') or {}).get(key)) for b in BR]
        said = [(n, v) for n, v in got if has(v)]
        if field or BR:
            out.append(f'중개사가 말한 {"거래 수익률" if commercial else "투자자들이 찾는 수익률"} ({len(BR)}곳 중 {len(said)}곳이 답함):')
            some(said, lambda x: f'{t(x[0], 30)} — {t(x[1])}', out)
        cs = [c for c in comps if has(c.get('수익률'))]
        if cs:
            out.append('비교 물건 카드의 수익률:')
            some(cs, lambda c: join(c.get('name'), f'수익률 {c["수익률"]}'), out)
        for s_ in MK.get('stats') or []:
            if isinstance(s_, dict) and (has(s_.get('value')) or has(s_.get('label'))):
                out.append(f'시세 요약 숫자: {t(s_.get("label"), 60)} = {t(s_.get("value"), 60)}')
        if has(MK.get('summary')):
            out.append('시세 한 줄 결론(작성자): ' + t(MK['summary'], 220))
    part('수익률과 견줄 것 — 중개사가 말한 수익률 · 시세 요약', p_yield)

    # ── 결론 · 권리 ──
    def p_concl():
        for lab, k in (('결론 I', 'c1'), ('결론 II', 'c2')):
            out.append(f'{lab}: ' + (t(CO.get(k), 300) if has(CO.get(k)) else '(비어 있음)'))
            if not has(CO.get(k)):
                empty.append(f'물건 결론: {lab}이 비어 있다')
        for lab, k in (('장점', 'pros'), ('단점', 'cons'), ('리스크', 'risks')):
            xs = lines(CO.get(k))
            out.append(f'{lab} {len(xs)}개: ' + (' / '.join(t(x, 90) for x in xs) if xs else '(비어 있음)'))
            if not xs:
                empty.append(f'물건 결론: {lab}이 비어 있다')
        if field:
            out.append('손품과 현장에서 달랐던 점: ' + (' / '.join(t(x, 120) for x in lines(CO.get('gap'))) if has(CO.get('gap')) else '(비어 있음)'))
            if not has(CO.get('gap')):
                empty.append('물건 결론: "손품과 현장에서 달랐던 점"이 비어 있다')
        for x in lines(S.get('brokerNotes'))[:6]:
            out.append('중개사 의견 종합(작성자): ' + t(x, 220))
    part('물건 결론 — 작성자가 쓴 것 (자료와 어긋나는지 볼 곳)', p_concl)

    def p_rights():
        for lab, k in (('말소기준권리', 'baseRight'), ('인수 금액', 'assumeAmount'), ('배당', 'dividendNote'), ('배당요구종기', 'claimDeadline')):
            if has(R.get(k)):
                out.append(f'{lab}: {t(R[k], 200)}')
        for x in lines(R.get('checks'))[:8]:
            out.append('확인할 것(보고서): ' + t(x, 200))
        for x in lines(R.get('tenantNote'))[:5]:
            out.append('임차인 메모: ' + t(x, 200))
        hits, seen = [], set()

        def walk(node, top, who=''):
            if isinstance(node, dict):
                me = next((str(node[k]) for k in ('name', 'label', 'title', 'place') if isinstance(node.get(k), str) and node.get(k).strip()), who)
                for k, v in node.items():
                    if k not in ('src', 'card', 'lat', 'lng'):
                        walk(v, top, me)
            elif isinstance(node, list):
                for v in node:
                    walk(v, top, who)
            elif isinstance(node, str) and len(node) < 400 and any(w in node for w in UNKNOWN) and not node.startswith('data:'):
                s = t(node, 140)
                s = s if (not who or who == node) else f'{t(who, 30)} — {s}'
                if (top, s) not in seen:
                    seen.add((top, s))
                    hits.append(f'[{WHERE.get(top, top)}] {s}')
        for top, node in S.items():
            if top not in ('meta', 'calc'):
                walk(node, top)
        out.append(f'"미상 · 확인 필요 · 모름"이 적힌 곳 {len(hits)}군데:')
        some(hits, lambda x: x, out, 20)
    part('권리 분석 · 직접 확인할 것', p_rights)

    # ── 비어 있는 곳 · 건수 ──
    def p_empty():
        if field:
            if not BR:
                empty.append('부동산 조사: 방문한 중개사가 0곳이다')
            if not [p for p in (S.get('photos') or []) if isinstance(p, dict) and p.get('src')]:
                empty.append('현장 사진이 없다')
            if not has(((S.get('mgmt') or {}).get('answers'))):
                empty.append('점유 · 관리 확인: 관리실 조사 내용이 없다')
        if not field:
            count.pop('중개사', None)
        for k, n in count.items():
            if n == 0 and not also.get(k) and k != '중개사':      # 중개사 0곳은 위에서 이미 적었다
                empty.append(f'{k}: 0건 — 견줄 자료가 없다')
        out.append('견줄 자료 건수(지도 · 현장 사례): ' + ' · '.join(f'{k} {n}{"곳" if k == "중개사" else "건"}' + (' (+표 · 비교 카드)' if also.get(k) else '') for k, n in count.items()))
        for x in empty:
            out.append('- ' + x)
        if not empty:
            out.append('  (비어 있는 곳 없음)')
    part('비어 있는 곳', p_empty)
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) != 1:
        print(__doc__)
        sys.exit(1)
    if not os.path.exists(a[0]):
        sys.exit(f'입력 파일이 없어요: {a[0]}')
    S, _, _ = load(a[0])
    if not isinstance(S, dict):
        sys.exit('보고서 자료를 읽지 못했어요 (자료가 객체가 아니에요)')
    print('\n'.join(facts(S)))


if __name__ == '__main__':
    main()
