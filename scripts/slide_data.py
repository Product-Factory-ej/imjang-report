#!/usr/bin/env python3
"""발표 슬라이드가 같이 쓰는 자료 읽기 · 계산 · 지도 캡처.

build_slides.py(.pptx)와 build_deck.py(Claude 슬라이드 아티팩트)가 이 파일을 같이 쓴다 — 같은 보고서에서 같은 숫자 · 같은 지도 그림이 나오게.
python-pptx가 없어도 불러올 수 있다 (필요: pillow, 지도 캡처는 playwright).
"""
import base64, io, json, math, os, re, sys

from PIL import Image


def has(v):
    if v is None:
        return False
    if isinstance(v, str):
        return v.strip() != ''
    if isinstance(v, (list, dict)):
        return len(v) > 0
    return True


def lines(v):
    if isinstance(v, list):
        return [str(x) for x in v if has(x)]
    return [x for x in str(v or '').split('\n') if x.strip()]


def won(n):
    try:
        return f'{int(round(float(n))):,}'
    except (TypeError, ValueError):
        return '-'


def eok(n):
    try:
        n = int(round(float(n)))
    except (TypeError, ValueError):
        return '-'
    e, r = divmod(abs(n) // 10000, 10000)
    s = (f'{e}억' if e else '') + (f' {r:,}만' if r else '')
    return ('-' if n < 0 else '') + (s.strip() or '0')


def pct(v, d=1):
    return '-' if v is None or not math.isfinite(v) else f'{v * 100:.{d}f}%'


# ── 글자 폭 어림 (줄바꿈 · 표 높이 계산용) ──
def em_width(s):
    w = 0.0
    for ch in s:
        o = ord(ch)
        if ch == ' ':
            w += 0.3
        elif o < 0x80:
            w += 0.62 if ch.isupper() else 0.55
        elif 0x2000 <= o <= 0x206F or ch in '·…→←↑↓':
            w += 0.6
        else:
            w += 1.0
    return w


def img_bytes(src, base_dir):
    if not src:
        return None
    if src.startswith('data:image/'):
        return base64.b64decode(src.split(',', 1)[1])
    path = src if os.path.isabs(src) else os.path.join(base_dir, src)
    if not os.path.exists(path):
        return None
    with open(path, 'rb') as f:
        return f.read()


# ── 지도 캡처 ──
CREDITS = {}    # 지도 캡처마다 배경 그림 출처 (예: '지도 © 국토교통부 브이월드') — 발표자 노트에 적는다


def capture_maps(html_path, out_dir):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('[안내] playwright가 없어 지도를 캡처하지 못했어요 — pip install playwright && python3 -m playwright install chromium', file=sys.stderr)
        return {}
    import pathlib
    shots, blank = {}, []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={'width': 1180, 'height': 900}, device_scale_factor=1.6)
        # 보고서 화면은 토스 스타일이지만 슬라이드 지도는 승인된 예전 카드 모양으로 찍는다 (template.html의 html.deck-capture 규칙).
        # 카드 자리는 처음 그릴 때 정해지므로 <html>이 생기자마자(보고서 스크립트보다 먼저) 붙인다.
        pg.add_init_script("new MutationObserver((m, o) => { const h = document.documentElement; if (h) { h.classList.add('deck-capture'); o.disconnect(); } }).observe(document, {childList: true});")
        if os.environ.get('MAP_OFFLINE'):        # 시험용: 인터넷이 막힌 실행 환경 흉내 (지도 타일 · 구글을 받지 못한다)
            pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
        pg.goto(pathlib.Path(html_path).resolve().as_uri())
        pg.wait_for_timeout(1500)
        pg.add_style_tag(content='.map-warn{display:none!important}')   # 보고서용 안내 띠(근사 좌표 등)는 발표 캡처에서 뺀다 — 발표자 노트에 적음
        targets = [('location', '#s-location .stack'), ('rent', '#stack-market-rent'), ('jeonse', '#stack-market-jeonse'),
                   ('sale', '#stack-market-sale'), ('auction', '#stack-market-auction'), ('comp', '#stack-market-comp')]
        for key, sel in targets:
            el = pg.query_selector(sel)
            if not el:
                continue
            el.scroll_into_view_if_needed()
            pg.wait_for_timeout(2600)            # 지도 타일이 다 올라올 때까지
            if not el.evaluate("e => !!e.querySelector('.bgimg') || e.querySelectorAll('.vtile img.leaflet-tile-loaded').length > 2"):
                blank.append(key)                # 파일에 지도 그림이 없고, 이 실행 환경에서는 브이월드 타일도 못 받았다
            png = el.screenshot()
            CREDITS[key] = el.evaluate("e => ((e.closest('.mapbox') || e).querySelector('.map-copy') || {}).textContent || ''")
            im = Image.open(io.BytesIO(png)).convert('RGB')
            buf = io.BytesIO()
            im.save(buf, 'JPEG', quality=86)
            shots[key] = buf.getvalue()
        b.close()
    if blank:
        print(f'[안내] 슬라이드 지도 {len(blank)}장은 지도 배경 없이 들어갔어요 — 보고서를 브라우저로 열어 [저장]을 누른 파일(지도 그림이 파일에 들어가요)로 '
              f'다시 만들면 지도가 나와요', file=sys.stderr)
    return shots


# ── 수익률 (보고서 계산식과 같음) ──
HIGH_ACQ_TAX_TYPES = ('근린상가', '지식산업센터', '오피스텔', '근린주택')      # 취득세율 4% (그 밖의 주택은 1%)
NAN = float('nan')


def calc_defaults(property_type):
    """보고서에 적지 않은 가정에 쓰는 기본값"""
    return dict(ltv=0.8, rate=0.05, acqRate=0.04 if property_type in HIGH_ACQ_TAX_TYPES else 0.01, eduRatio=0.1, ruralRate=0.002,
                bond=1000000, legal=1000000, demolition=0, etcCost=0, deposit=0, rent=0, sale=0, taxRate=0.09)


def calc_case(case, appraisal):
    """Case 한 개(가정을 다 채운 것) → 계산 결과. 계산할 수 없는 값은 NaN"""
    n = lambda key: float(case.get(key) or 0)
    r = {}
    r['loan'] = n('bid') * n('ltv')
    r['invest'] = n('bid') - r['loan']
    r['bidRate'] = n('bid') / appraisal if appraisal else NAN
    r['acqTax'] = n('bid') * n('acqRate')
    r['eduTax'] = r['acqTax'] * n('eduRatio')
    r['ruralTax'] = n('bid') * n('ruralRate')
    r['acqTotal'] = r['acqTax'] + r['eduTax'] + r['ruralTax'] + n('bond') + n('legal')
    r['etcTotal'] = n('demolition') + n('etcCost')
    r['monthInt'] = r['loan'] * n('rate') / 12
    r['balance'] = r['invest'] + r['acqTotal'] + r['etcTotal']
    r['totalBuy'] = n('bid') + r['acqTotal'] + r['etcTotal']
    r['realInvest'] = r['totalBuy'] - r['loan'] - n('deposit')
    r['grossYield'] = n('rent') * 12 / (n('bid') - n('deposit')) if n('bid') - n('deposit') > 0 else NAN
    r['netYield'] = (n('rent') - r['monthInt']) * 12 / r['realInvest'] if r['realInvest'] > 0 else NAN
    r['gain'] = n('sale') - r['totalBuy'] if n('sale') else NAN
    r['gainRate'] = r['gain'] / r['realInvest'] if r['realInvest'] > 0 and math.isfinite(r['gain']) else NAN
    r['after'] = (r['gain'] * (1 - n('taxRate')) if r['gain'] > 0 else r['gain']) if math.isfinite(r['gain']) else NAN      # 차익이 날 때만 세금
    r['afterRate'] = r['after'] / r['realInvest'] if r['realInvest'] > 0 and math.isfinite(r['after']) else NAN
    return r


def calc_cases(S):
    """수익률 표의 Case들 → [(가정을 다 채운 Case, 계산 결과)]"""
    meta = S.get('meta') if isinstance(S.get('meta'), dict) else {}
    calc = S.get('calc') if isinstance(S.get('calc'), dict) else {}
    defaults = calc_defaults(meta.get('type', ''))
    defaults.update(calc.get('defaults') or {})
    units = S.get('units') or []                     # 여러 호수를 묶어 파는 물건이면 감정가를 더한다
    appraisal = sum(u.get('auction', {}).get('appraisal') or 0 for u in units) if units else (S.get('auction') or {}).get('appraisal') or 0
    out = []
    for given in calc.get('cases') or []:
        case = dict(defaults)
        case.update(given)
        out.append((case, calc_case(case, appraisal)))
    return out


# ── 데이터 읽기 ──
def load(path):
    """보고서 .html(또는 data.json) → (자료, 그림 기준 폴더, html 경로 — json이면 None)"""
    base_dir = os.path.dirname(os.path.abspath(path))
    with open(path, encoding='utf-8') as f:
        text = f.read()
    if path.lower().endswith('.json'):
        return json.loads(text), base_dir, None
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', text, re.S)
    if not m:
        sys.exit('report-data 블록을 찾지 못했어요. 이 스킬로 만든 보고서 HTML인지 확인하세요.')
    return json.loads(m.group(1).replace('<\\/', '</')), base_dir, path


BROKER_Q = {
    '주거': [('expectSale', '예상 매매가'), ('expectRent', '예상 전세 · 월세'), ('investorYield', '투자자들이 찾는 수익률'), ('ownerFloor', '실거주자 매매가 마지노선'),
             ('investorFloor', '투자자 기준 마지노선'), ('pros', '건물의 장점'), ('cons', '건물의 단점'), ('bestLine', '가장 좋은 라인'), ('rank', '주변 비교 · 선호도'),
             ('rankWhy', '선호도 이유'), ('buyerDemand', '매수 수요'), ('tenantDemand', '임차 수요'), ('rentTrend', '임대료 추세'), ('opinion', '투자 의견'), ('etc', '기타')],
    '상업': [('expectDeposit', '예상 보증금'), ('expectRent', '예상 임대료'), ('expectSale', '예상 매매가'), ('mgmtFee', '평당 관리비'), ('tradeYield', '거래 수익률'),
             ('pros', '건물의 장점'), ('cons', '건물의 단점'), ('floorBiz', '층별 입주 업종'), ('bestLine', '가장 좋은 라인'), ('rank', '선호도 순위'), ('rankWhy', '선호도 이유'),
             ('opinion', '투자 의견'), ('priceBasis', '가격과 근거'), ('etc', '기타')],
}


def unmark(s):
    """카드 형광펜 표시(==노랑== ++초록++ ^^하늘^^ !!주황!!)를 뺀 글자 — !!는 짝이 맞을 때만 (보고서 template.html의 plain과 같다)"""
    return re.sub(r'==|\+\+|\^\^', '', re.sub(r'!!(?=\S)(.+?)(?<=\S)!!', r'\1', str(s or '')))


def first_clause(s):
    s = str(s or '').strip()
    return s.split(' · ')[0] if s else ''


# ── AI 코멘트 — 발표자가 자료를 마무리하기 전에 보는 검토 메모 (슬라이드 맨 끝 장) ──
COMMENT_TITLE = 'AI 코멘트 · 마무리 전에 볼 것'
COMMENT_COLS = ['구분', '어디', '무엇이', '할 일']
COMMENT_KINDS = ('채우기', '맞추기', '보강', '확인')      # 비어 있음 · 서로 어긋남 · 근거가 약함 · 직접 확인할 것
COMMENT_Q = '발표 때 나올 만한 질문'
COMMENT_MAX_ITEMS, COMMENT_MAX_Q = 8, 5


def load_comment(path):
    """ai_comment.json → {'summary': 글, 'rows': [[구분, 어디, 무엇이, 할 일]], 'questions': [글]}
    꼴이 틀리면 ValueError(사람이 읽을 한 줄). 파일 꼴은 references/slides.md의 'AI 코멘트'."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            d = json.load(f)
    except OSError as e:
        raise ValueError(f'코멘트 파일을 열지 못했어요: {path} ({e.strerror or e})') from None
    except ValueError as e:
        raise ValueError(f'코멘트 파일이 JSON이 아니에요: {path} ({e})') from None
    if not isinstance(d, dict):
        raise ValueError('코멘트 파일은 {"summary": …, "items": […], "questions": […]} 꼴이어야 해요')
    txt = lambda v: re.sub(r'\s+', ' ', str(v)).strip() if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ''
    items = d.get('items') or []
    if not isinstance(items, list):
        raise ValueError('코멘트 파일의 items는 목록이어야 해요')
    rows = []
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            raise ValueError(f'코멘트 파일의 items[{i}]는 {{"kind", "where", "issue", "todo"}} 꼴이어야 해요')
        kind, where, issue, todo = (txt(it.get(k)) for k in ('kind', 'where', 'issue', 'todo'))
        if not issue:
            continue
        if kind not in COMMENT_KINDS:
            raise ValueError(f'코멘트 파일의 items[{i}].kind는 {" · ".join(COMMENT_KINDS)} 중 하나여야 해요 (지금: "{kind}")')
        rows.append([kind, where, issue, todo])
    qs = d.get('questions') or []
    if isinstance(qs, str):
        qs = [qs]
    if not isinstance(qs, list):
        raise ValueError('코멘트 파일의 questions는 목록이어야 해요')
    qs = [q for q in (txt(x) for x in qs) if q]
    if len(rows) > COMMENT_MAX_ITEMS:
        raise ValueError(f'코멘트 항목이 {len(rows)}개예요 — 마무리에 꼭 필요한 {COMMENT_MAX_ITEMS}개까지만 남기세요')
    if len(qs) > COMMENT_MAX_Q:
        raise ValueError(f'예상 질문이 {len(qs)}개예요 — {COMMENT_MAX_Q}개까지만 남기세요')
    out = {'summary': txt(d.get('summary')), 'rows': rows, 'questions': qs}
    if not (out['summary'] or rows or qs):
        raise ValueError('코멘트 파일에 내용이 없어요 (summary · items · questions가 모두 비었어요)')
    return out
