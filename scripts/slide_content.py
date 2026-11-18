#!/usr/bin/env python3
"""보고서 자료 → 슬라이드에 올릴 내용(표의 줄 · 머리 문장 · 발표자 노트). 화면에 어떻게 놓을지는 여기서 정하지 않는다.

build_deck.py(슬라이드 아티팩트)와 build_slides.py(.pptx)가 이 파일을 같이 쓴다 — 같은 보고서에서 같은 내용이 나오게.
두 빌더는 여기서 받은 값을 자기 화면(px · 인치)에 맞게 놓기만 한다. 장에 들어갈 내용을 바꿀 때는 여기 한 곳만 고친다.
comment_facts.py도 Report로 같은 자료를 읽는다.
"""
import math, re

from slide_data import BROKER_Q, CREDITS, em_width, eok, first_clause, has, lines, pct, unmark, won

COMMERCIAL_TYPES = ('근린상가', '지식산업센터')
MARKER_KINDS = ('rent', 'jeonse', 'sale', 'auction')
EMPTY_BY_AUTHOR = '(작성자 입력)'
PLAN_WORDS = ('구조도', '평면', '배치도', '건물개황도')     # 설명 글에 이 말이 든 감정평가서 도면 = 내부구조도 (보고서 화면과 같은 기준)


def is_plan(item):
    """감정평가서 문서 그림이 내부구조도 · 배치도 · 평면인지 (설명 글로 가른다)"""
    return any(word in str(item.get('caption') or '') for word in PLAN_WORDS)


class Report:
    """보고서 자료(data.json 내용)를 이름 붙여 읽는다.

    객체여야 하는데 글자 · 목록이 들어 있는 부분은 빈 것으로 읽고, 그 이름을 malformed에 적어 둔다.
    """
    PARTS = ('meta', 'auction', 'building', 'location', 'region', 'saleStatus', 'rights', 'appraisal', 'mgmt', 'market', 'calc', 'conclusion')

    def __init__(self, data):
        self.data = data
        self.malformed = [k for k in self.PARTS if data.get(k) is not None and not isinstance(data.get(k), dict)]

    def part(self, key):
        value = self.data.get(key)
        return value if isinstance(value, dict) else {}

    def items(self, key):
        """목록 부분에서 객체인 것만"""
        value = self.data.get(key)
        return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []

    meta = property(lambda self: self.part('meta'))
    auction = property(lambda self: self.part('auction'))
    building = property(lambda self: self.part('building'))
    location = property(lambda self: self.part('location'))
    region = property(lambda self: self.part('region'))
    sale_status = property(lambda self: self.part('saleStatus'))
    rights = property(lambda self: self.part('rights'))
    appraisal = property(lambda self: self.part('appraisal'))
    market = property(lambda self: self.part('market'))
    calc = property(lambda self: self.part('calc'))
    conclusion = property(lambda self: self.part('conclusion'))

    @property
    def is_field(self):
        """임장보고서(현장을 다녀온 뒤)인가 — 물건추천은 임장 전이라 중개사 · 현장 사진 · 관리 조사가 없다"""
        return self.meta.get('kind') != '물건추천'

    @property
    def is_commercial(self):
        return self.meta.get('type', '') in COMMERCIAL_TYPES

    @property
    def auction_site(self):
        return self.meta.get('auctionSite') or '옥션원'

    @property
    def fetched(self):
        """시세 조회일 꼬리말 — ' (2026-11-09 조회)'"""
        return f' ({self.meta["fetchedAt"]} 조회)' if self.meta.get('fetchedAt') else ''

    @property
    def brokers(self):
        return self.items('brokers')

    @property
    def broker_notes(self):
        return self.data.get('brokerNotes')

    @property
    def visited_brokers(self):
        return self.brokers if self.is_field else []

    @property
    def photos(self):
        """현장 사진 (그림이 있는 것만 · 임장보고서만)"""
        return [p for p in self.items('photos') if p.get('src')] if self.is_field else []

    @property
    def extra_sections(self):
        return self.items('extraSections')

    def _appraisal_images(self, doc):
        images = self.appraisal.get('images')
        images = [i for i in images if isinstance(i, dict)] if isinstance(images, list) else []
        return [i for i in images if (i.get('group') == 'doc') == doc and i.get('src')]

    @property
    def appraisal_photos(self):
        return self._appraisal_images(doc=False)

    @property
    def appraisal_docs(self):
        """감정평가서의 문서 그림 전부 (위치도 · 지적도 · 내부구조도)"""
        return self._appraisal_images(doc=True)

    @property
    def appraisal_plans(self):
        """감정평가서의 내부구조도 · 배치도 · 평면 — 따로 한 장으로 나간다"""
        return [i for i in self.appraisal_docs if is_plan(i)]

    @property
    def appraisal_location_docs(self):
        """감정평가서의 위치도 · 지적도 (내부구조도는 뺀다)"""
        return [i for i in self.appraisal_docs if not is_plan(i)]

    @property
    def management_answers(self):
        answers = self.part('mgmt').get('answers')
        return answers if isinstance(answers, dict) else {}

    @property
    def auctions(self):
        """인근 낙찰사례 (market.auctions)"""
        value = self.market.get('auctions')
        return value if isinstance(value, dict) else {}

    @property
    def age_map(self):
        """건물 노후도 그림 자료 — 그릴 수 있을 때만"""
        age = self.region.get('age')
        ok = isinstance(age, dict) and self.region.get('ageMap') is not False and age.get('src') and has(age.get('bands'))
        return age if ok else None

    @property
    def zone_map(self):
        """주변 정비구역 그림 자료 — 그릴 수 있을 때만"""
        zones = self.region.get('zones')
        ok = isinstance(zones, dict) and self.region.get('zoneMap') is not False and zones.get('src') and has(zones.get('list'))
        return zones if ok else None

    def markers_by_kind(self):
        """지도 핀을 종류별로 — 종류가 없거나 모르는 값이면 월세(rent)로 본다"""
        by_kind = {}
        markers = (self.market.get('map') or {}).get('markers') or []
        for marker in markers:
            if isinstance(marker, dict):
                kind = marker.get('kind') if marker.get('kind') in MARKER_KINDS else 'rent'
                by_kind.setdefault(kind, []).append(marker)
        return by_kind


def joined(parts, sep=' · '):
    return sep.join(x for x in parts if x)


def money(value):
    """숫자면 천 단위 쉼표, 글자면 그대로"""
    return won(value) if isinstance(value, (int, float)) else str(value or '')


# ── 표지 · 차례 ──
CHAPTER_PROPERTY = ('물건 설명', '개요 · 입지 · 해당지역 · 현황 · 권리 · 시세')
CHAPTER_BROKERS = ('부동산 조사내용', '중개사 의견 · 현장 사례')
CHAPTER_CONCLUSION = ('결론', '수익률 · 물건 결론')


def chapters(report):
    """차례 — [(이름, 설명)]. 방문한 중개사가 없으면 부동산 조사는 뺀다."""
    return [CHAPTER_PROPERTY] + ([CHAPTER_BROKERS] if report.visited_brokers else []) + [CHAPTER_CONCLUSION]


def presentation_title(report):
    pin = report.meta.get('pinLabel')
    return ('임장 발표' if report.is_field else '물건추천') + (f' · {pin}' if pin else '')


def presentation_date(report):
    """임장일(없으면 작성일)을 '2026. 11. 15' 꼴로"""
    meta = report.meta
    date = meta.get('fieldDate') if report.is_field and meta.get('fieldDate') else meta.get('date', '')
    return re.sub(r'(\d{4})\.(\d{1,2})\.(\d{1,2})', lambda m: f'{m.group(1)}. {int(m.group(2))}. {int(m.group(3))}', date or '')


def authors(report):
    return [x.strip() for x in str(report.meta.get('author', '')).split(',') if x.strip()]


# ── 물건 개요 ──
ROUND_COLS = ['회차', '매각기일', '최저매각가격', '결과']


def overview_rows(report):
    a = report.auction
    ratio = f' ({round(a["minPrice"] / a["appraisal"] * 100)}%)' if a.get('appraisal') and a.get('minPrice') else ''
    area = joined([f'건물 {a["buildingArea"]}' if a.get('buildingArea') else '', f'대지권 {a["landArea"]}' if a.get('landArea') else ''])
    claim = a.get('claimAmount')
    pairs = [('사건번호', a.get('caseNo')), ('법원', a.get('court')), ('소재지', a.get('address')), ('물건종별', a.get('category')),
             ('감정가', won(a['appraisal']) + '원' if a.get('appraisal') else ''),
             ('최저가', won(a['minPrice']) + '원' + ratio if a.get('minPrice') else ''),
             ('매각기일', a.get('saleDate')), ('면적', area), ('채권자', a.get('creditor')),
             ('청구금액', won(claim) + '원' if isinstance(claim, (int, float)) else str(claim or ''))]
    return [[label, value] for label, value in pairs if has(value)]


def round_rows(report):
    return [[r.get('round', ''), r.get('date', ''), won(r.get('price')), r.get('result', '')] for r in (report.auction.get('rounds') or [])]


def round_in_progress(row):
    return '진행' in row[3]


def overview_photo(report):
    """개요 장에 넣을 사진 한 장 — 현장 사진 셋째(없으면 첫째), 그것도 없으면 감정평가서 사진"""
    photos = report.photos
    field = photos[2] if len(photos) > 2 else (photos[0] if photos else None)
    return field or (report.appraisal_photos[0] if report.appraisal_photos else None)


def overview_note(report):
    return f'출처: {report.auction_site} 텍스트(스터디원 붙여넣기).'


# ── 입지 ──
STATION_COLS = ['역 · 노선', '거리']


def station_rows(report):
    return [[f'{x.get("name", "")} ({x.get("line", "")})', x.get('distance', '')] for x in (report.location.get('stations') or [])]


def location_points(report):
    return lines(report.location.get('points'))


def location_note(report):
    approx = not (report.location.get('map') or {}).get('confirmed')
    return ('역 거리: 레벨업 MCP' + report.fetched + (' · 본건 좌표는 근사값' if approx else '')
            + (' · ' + CREDITS['location'] if CREDITS.get('location') else ''))


# ── 해당지역 · 노후도 · 정비구역 ──
ISSUE_COLS = ['호재 · 이슈', '내용']
ZONE_COLS = ['번호', '구역', '본건에서']
MAP_CREDIT = '지도 © 국토교통부 브이월드'


def region_has_content(region):
    return has(region.get('issues')) or has(region.get('notes')) or has(region.get('reason'))


def issue_rows(region):
    return [[i.get('title', ''), i.get('desc', '')] for i in region['issues']]


def region_note(report):
    return f'정비사업: {report.auction_site} 인근개발정보 · 중개사 의견'


def age_summary(age):
    """→ (머리 문장, 전체 동 수)"""
    bands = age['bands']
    total = age.get('total') or sum(b.get('n', 0) for b in bands) or 1
    count = lambda prefix: sum(b.get('n', 0) for b in bands if str(b.get('name', '')).startswith(prefix))
    head = f"반경 약 500m 건물 {total:,}동 중 30년 이상 {count('30년') / total * 100:.0f}% · 20년 이상 {(count('30년') + count('20~30')) / total * 100:.0f}%"
    if age.get('self'):
        head += f" · 본건 {age['self']}"
    return head, total


def band_label(band, total):
    return f"{band.get('name', '')} {band.get('n', 0) / total * 100:.0f}%"


def band_color(band):
    """범례 색 'RRGGBB' — 값이 이상하면 회색"""
    color = str(band.get('color', '#999999')).lstrip('#')
    return color if re.fullmatch(r'[0-9a-fA-F]{6}', color) else '999999'


def age_note(age):
    return (age.get('basis') or '') + ' 굵은 테두리 · 검은 고리가 본건. ' + MAP_CREDIT


def distance_text(meters):
    if meters <= 0:
        return '구역 안'
    tens = int(meters / 10 + 0.5)
    return f'{max(10, tens * 10)}m' if tens < 100 else f'{meters / 1000:.1f}km'


def zones_headline(zones):
    km = f"{(zones.get('radius') or 2000) / 1000:g}km"
    active = [z for z in zones['list'] if not str(z.get('kind', '')).startswith('존치')]      # 존치관리구역은 정비 대상이 아니다
    count = max(zones.get('total') or 0, len(active))
    if not active:
        return f'브이월드 자료에서는 반경 {km} 안 정비 관련 구역을 찾지 못했어요 (없다는 뜻은 아니에요)'
    nearest = active[0]
    if (nearest.get('dist') or 0) <= 0:
        return f"본건 위치가 {nearest.get('name', '')} 안이에요 · 반경 {km} 안 정비 관련 구역 {count}곳"
    return f"반경 {km} 안 정비 관련 구역 {count}곳 · 가장 가까운 곳 {nearest.get('name', '')} {distance_text(nearest.get('dist', 0))}"


def zone_rows(zones):
    return [[str(z.get('no', '')), z.get('name', ''), distance_text(z.get('dist', 0))] for z in zones['list']]


# ── 물건 현황 ──
SALE_ITEM_COLS = ['구분', '내용', '면적', '감정가', '비고']


def building_rows(report):
    """건축물대장 항목을 두 묶음으로 나란히 — [[이름, 값, 이름, 값]]"""
    b = report.building
    pairs = [('건물명', b.get('name')), ('용도', joined([b.get('mainUse'), b.get('etcUse')])), ('용도지역', b.get('zoning')), ('사용승인', b.get('useAprDay')),
             ('층수 · 구조', joined([b.get('floorsText'), b.get('structure')])), ('세대', b.get('units')), ('주차', b.get('parking')), ('승강기', b.get('elevator')),
             ('대지 · 연면적', joined([b.get('landArea'), b.get('totalArea')])), ('건폐 · 용적률', joined([b.get('bcRat'), b.get('vlRat')]))]
    pairs = [(label, value) for label, value in pairs if has(value)]
    half = math.ceil(len(pairs) / 2)
    return [[pairs[i][0], pairs[i][1]] + (list(pairs[i + half]) if i + half < len(pairs) else ['', '']) for i in range(half)]


def sale_item_rows(report):
    return [[i.get('kind', ''), i.get('desc', ''), i.get('area', ''), money(i.get('price')), i.get('note', '')] for i in (report.sale_status.get('items') or [])]


def status_extra_lines(report):
    """공시가격 → 전세 보증보험 상한, MCP로 받은 추가 항목"""
    out = []
    price = report.building.get('officialPrice')
    if price:
        out.append(f'공시가격 {eok(price)} ({report.building.get("officialPriceYear", "")}년) → 전세 보증보험 상한(공시가 × 126%) {eok(round(price * 1.26))}')
    for x in report.extra_sections:
        if x.get('src') == 'mcp' and has(x.get('kv')):
            out += [f'{k}: {v}' for k, v in x['kv']]
    return out


# ── 권리 분석 ──
TENANT_COLS = ['임차인', '점유', '전입 · 확정 · 배당요구', '보증금', '대항력', '비고']
REGISTRY_COLS = ['순위', '접수', '권리', '권리자', '금액', '비고', '소멸']


def rights_headline(rights):
    return joined([f'말소기준권리 {rights["baseRight"]}' if rights.get('baseRight') else '', f'배당요구종기 {rights["claimDeadline"]}' if rights.get('claimDeadline') else '',
                   f'인수 금액 {rights["assumeAmount"]}' if rights.get('assumeAmount') else ''])


def tenant_rows(rights):
    return [[t.get('name', ''), t.get('part', ''), f'{t.get("moveIn", "")} · {t.get("fixed", "")} · {t.get("claim", "")}', t.get('deposit', ''), t.get('opposing', ''), t.get('note', '')]
            for t in (rights.get('tenants') or [])]


def registry_rows(rights):
    return [[r.get('no', ''), r.get('date', ''), r.get('kind', ''), r.get('holder', ''), money(r.get('amount')), r.get('note', ''), r.get('status', '')]
            for r in (rights.get('registry') or [])]


def tenant_opposes(row):
    """대항력 있는 임차인 줄인가"""
    return '있음' in row[4]


def registry_mark(row):
    """등기 줄 표시 — 'base'(말소기준권리) · 'assumed'(낙찰자가 인수) · None"""
    return 'base' if '말소기준' in row[5] else ('assumed' if '인수' in row[6] else None)


# ── 감정평가서 · 사진 · 관리 ──
APPRAISAL_CAUTION = '감정 당시 사진이라 지금과 다를 수 있어요'
MGMT_LABELS = [('occupy', '점유 · 임대차'), ('unpaid', '미납 관리비'), ('fee', '관리비 수준'), ('vacancy', '공실 · 임대 분위기'), ('parking', '주차'), ('rules', '관리 규약'), ('etc', '기타')]
MGMT_NOTE = '현관 안내문 · 관리실 조사'


def appraisal_meta(report):
    a = report.appraisal
    return joined([a.get('firm'), f'가격시점 {a["date"]}' if a.get('date') else ''])


def appraisal_photo_note(report):
    a = report.appraisal
    return f'{a.get("firm", "")} · 가격시점 {a.get("date", "")} — {APPRAISAL_CAUTION}'


def appraisal_tables(report):
    """감정평가서에서 옮긴 근거 표 (추가 항목 중 src가 appraisal이고 줄이 있는 것)"""
    return [x for x in report.extra_sections if x.get('src') == 'appraisal' and has(x.get('table')) and has(x['table'].get('rows'))]


def photo_caption(item):
    return ' · '.join(x for x in [item.get('caption'), item.get('memo')] if has(x))


# ── 내부구조도 ──
PLAN_TITLE = '내부구조도'
PLAN_NOTE = '출처: 감정평가서 도면 — 본건 표시 · 치수는 감정평가서에 있는 그대로'
PLANS_MAX = 4                                       # 슬라이드에 올리는 도면 수


def plan_caption(item):
    return str(item.get('caption') or '').strip() or PLAN_TITLE


def plan_pages(sizes, box_w, box_h, gap, min_w):
    """도면을 장마다 나눈다 → [[(도면 번호, 칸 폭)…]…]. sizes = [(가로, 세로)…], box = 한 장에서 그림이 쓸 수 있는 폭 · 높이.

    그림 높이를 box_h에 맞췄을 때의 폭으로 나란히 놓다가, 폭이 넘치면 다음 장으로 넘긴다 — 넓은 배치도는 한 장을 혼자 쓰고
    좁고 긴 호실 평면은 그 옆에 붙는다. 칸 폭은 설명 글이 들어가게 min_w보다 좁아지지 않는다.
    """
    pages, page, used = [], [], 0.0
    for i, (w, h) in enumerate(sizes):
        cell = min(box_w, max(min_w, box_h * w / h))
        if page and used + gap + cell > box_w:
            pages.append(page)
            page, used = [], 0.0
        used += (gap if page else 0) + cell
        page.append((i, cell))
    if page:
        pages.append(page)
    return pages


def has_management(report):
    return report.is_field and any(has(v) for v in report.management_answers.values())


def management_rows(report):
    answers = report.management_answers
    return [[label, answers[key]] for key, label in MGMT_LABELS if has(answers.get(key))]


def door_photo(report):
    """현관 안내문 · 우편함 사진 (관리 확인 장 옆에 놓는다)"""
    return next((p for p in report.photos if re.search(r'안내문|현관|우편함', p.get('caption', ''))), None)


# ── 시세 ──
def market_views(report):
    """지도 카드 한 장씩 — [(종류, 장 제목, 머리 문장이 든 키)]"""
    return [('rent', '시세 분석 – 임대' if report.is_commercial else '시세 분석 – 월세', 'headline'), ('jeonse', '시세 분석 – 전세', 'headlineJeonse'),
            ('sale', '시세 분석 – 매매', 'headlineSale'), ('auction', '시세 분석 – 경매 낙찰', 'headlineAuction')]


def market_note(report, kind):
    source = f'{report.auction_site} 매각 결과 (스터디원 붙여넣기)' if kind == 'auction' else '국토부 실거래 (레벨업 MCP)' + report.fetched
    return source + ' · 핀 위치는 도로명 주소로 계산한 근사 위치일 수 있음'


def map_credit(kind):
    """지도 캡처 배경 그림의 출처 꼬리말 (' · 지도 © …')"""
    return ' · ' + CREDITS[kind] if CREDITS.get(kind) else ''


def market_headline(report, key):
    return (report.market.get('map') or {}).get(key)


def marker_name(marker):
    return marker.get('label', '') + (f' ({marker["sub"]})' if marker.get('sub') else '')


def marker_detail_rows(markers):
    """지도 없이 표로 보여 줄 때 — [[위치, 가격, 내용]]"""
    return [[marker_name(m), unmark(m.get('key', '')), '\n'.join(unmark(x) for x in (m.get('lines') or [])) or m.get('note', '')] for m in markers]


def market_tables(report):
    """시세 요약 장의 표 (지도 카드와 겹치는 표 · 빈 표는 뺀다)"""
    return [t for t in (report.market.get('tables') or []) if not t.get('mapDup') and has(t.get('rows'))]


# ── 인근 낙찰사례 ──
BASIS_TITLE = '낙찰 기준점 · 본건 적용'


def auction_source_note(auctions):
    return '출처: ' + (auctions.get('source') or '작성자 조사 (경매 사이트)')


def auction_summary(auctions):
    """매각 통계 요약 표 — 줄이 있을 때만"""
    summary = auctions.get('summary')
    return summary if has(summary) and has(summary.get('rows')) else None


def auction_cases(auctions):
    cases = auctions.get('cases') or {}
    return cases if has(cases.get('rows')) else None


def auction_case_mark(cases):
    """낙찰사례 줄 표시 함수 — 'self'(본건과 같은 건물) · 'gray'(HUG 자기낙찰 등) · None"""
    gray_key, self_key = cases.get('grayKey'), cases.get('selfKey')

    def mark(row):
        text = ' '.join(str(v) for v in row)
        return 'self' if (self_key and self_key in text) else ('gray' if (gray_key and gray_key in text) else None)
    return mark


def auction_cases_note(auctions, cases):
    gray_key, self_key = cases.get('grayKey'), cases.get('selfKey')
    return auction_source_note(auctions) + (' · 회색 = HUG 자기낙찰' if gray_key else '') + (f' · 노란색 = {self_key}' if self_key else '')


ONGOING_TITLE = '같은 단지 진행 중 경매'


def auction_ongoing(auctions):
    """같은 건물 · 단지에서 지금 진행 중인 경매 표 — 칸 이름과 줄이 있을 때만"""
    ongoing = auctions.get('ongoing')
    return ongoing if isinstance(ongoing, dict) and has(ongoing.get('cols')) and has(ongoing.get('rows')) else None


def auction_ongoing_rows(ongoing):
    """진행 중 경매 표의 줄을 머리줄 칸 수에 맞춘다 (모자라면 빈칸 · 넘치면 자른다 · 줄이 목록이 아니면 한 칸으로)"""
    n = len(ongoing['cols'])
    rows = [list(r) if isinstance(r, (list, tuple)) else [r] for r in ongoing['rows']]
    return [r[:n] + [''] * (n - len(r)) for r in rows]


def auction_ongoing_note(auctions, ongoing):
    return auction_source_note(auctions) + (f' · 노란색 = {ongoing["selfKey"]}' if has(ongoing.get('selfKey')) else '')


def basis_groups(auctions):
    """낙찰 기준점 표를 장 제목(slide)이 같은 것끼리 묶는다 — [(장 제목, [표 자료])]. 칸 이름이나 줄이 없는 표는 뺀다."""
    basis = auctions.get('basis')
    basis = basis if isinstance(basis, list) else ([basis] if basis else [])
    groups = []
    for b in basis:
        if not b.get('cols') or not has(b.get('rows')):
            continue
        title = b.get('slide') or BASIS_TITLE
        if not groups or groups[-1][0] != title:
            groups.append((title, []))
        groups[-1][1].append(b)
    return groups


def column_text_widths(cols, rows):
    """칸마다 가장 긴 줄의 글자 폭(em)"""
    return [max(em_width(p) for v in [c] + [r[j] if j < len(r) else '' for r in rows] for p in str(v).split('\n')) for j, c in enumerate(cols)]


# ── 부동산 조사 ──
BROKER_SUMMARY_COLS = ['부동산', '예상 매매가', '예상 전세 · 월세', '핵심 코멘트']
FIELD_CASE_COLS = ['종류', '물건', '가격', '출처', '메모']
BROKER_ANSWER_COLS = ['항목', '답변']


def broker_summary_rows(brokers):
    rows = []
    for b in brokers:
        brief, answers = b.get('brief') or {}, b.get('answers') or {}
        rows.append([b.get('name', ''), brief.get('sale') or first_clause(answers.get('expectSale')) or '-', brief.get('rent') or first_clause(answers.get('expectRent')) or '-',
                     brief.get('comment') or first_clause(answers.get('opinion') or answers.get('etc')) or '-'])
    return rows


def field_case_rows(report):
    def place(f):
        spec = f.get('spec')
        shown = has(spec) and spec != '-' and spec not in f.get('place', '')
        return f.get('place', '') + (f' ({spec})' if shown else '')
    return [[f.get('type', ''), place(f), f.get('price', ''), f.get('source', ''), f.get('memo', '')] for f in (report.market.get('field') or [])]


def broker_questions(report):
    return BROKER_Q['상업' if report.is_commercial else '주거']


def broker_intro(broker):
    """중개사 소개 문단 — 연락처 · 주소 · 태도 한 줄, 메모 한 줄"""
    info = ' · '.join(str(x) for x in [broker.get('phone'), broker.get('addr'), broker.get('attitude'), broker.get('field')] if has(x))
    return ([info] if info else []) + ([broker['note']] if has(broker.get('note')) else [])


def broker_answers(broker, questions):
    """→ (답이 있는 [[질문, 답]], 답이 없는 질문 수)"""
    answers = broker.get('answers') or {}
    rows = [[label, answers[key]] for key, label in questions if has(answers.get(key))]
    return rows, sum(1 for key, _ in questions if not has(answers.get(key)))


def broker_note(skipped):
    return (f'답변 없는 질문 {skipped}개는 뺐어요. ' if skipped else '') + '괄호 속 시각은 녹취 근거.'


# ── 결론 ──
CALC_NOTE = '계산식은 보고서 · 스터디 엑셀과 같음'
CALC_HIGHLIGHT = ('실투자금', '세전 수익률', '세후 수익률')
CALC_SPLIT_AT = '예상 매도가'                       # 표를 둘로 나눌 때: 매입 쪽 | 매도 · 수익률 쪽
CONCLUSION_LISTS = [('장점', 'PROS', 'pros'), ('단점', 'CONS', 'cons'), ('리스크', 'RISK', 'risks')]
CONCLUSION_SAYS = [('결론 I', 'c1'), ('결론 II', 'c2')]
CONCLUSION_NOTE = '결론은 작성자 의견'


def finite(value):
    return won(value) if math.isfinite(value) else '-'


CALC_ROWS = [                                       # (항목, 값을 만드는 함수(Case 가정, 계산 결과))
    ('낙찰가', lambda c, r: won(c.get('bid'))), ('감정가 대비', lambda c, r: pct(r['bidRate'])), ('대출 (비율)', lambda c, r: f'{won(r["loan"])} ({pct(c.get("ltv"), 0)})'),
    ('투자금', lambda c, r: won(r['invest'])), ('취득 비용', lambda c, r: won(r['acqTotal'])), ('기타 비용', lambda c, r: won(r['etcTotal'])),
    ('보증금', lambda c, r: won(c.get('deposit'))), ('월세', lambda c, r: won(c.get('rent'))), ('한 달 이자', lambda c, r: won(r['monthInt'])),
    ('잔금', lambda c, r: won(r['balance'])), ('총 매입가', lambda c, r: won(r['totalBuy'])), ('실투자금', lambda c, r: won(r['realInvest'])),
    ('예상 매도가', lambda c, r: won(c.get('sale'))), ('세전 차익', lambda c, r: finite(r['gain'])), ('세전 수익률', lambda c, r: pct(r['gainRate'])),
    ('세후 차익', lambda c, r: finite(r['after'])), ('세후 수익률', lambda c, r: pct(r['afterRate']))]
CALC_NEEDS = {'월세': 'rent', '보증금': 'deposit', '예상 매도가': 'sale', '세전 차익': 'sale', '세전 수익률': 'sale', '세후 차익': 'sale', '세후 수익률': 'sale'}


def calc_table(cases):
    """수익률 표 → (칸 이름, 줄). 어느 Case에도 값이 없는 가정(월세 · 보증금 · 매도가)에 딸린 줄은 뺀다."""
    given = lambda key: any(float(c.get(key) or 0) for c, _ in cases)
    drop = {label for label, key in CALC_NEEDS.items() if not given(key)}
    cols = ['항목'] + [c.get('label') or f'Case {i + 1}' for i, (c, _) in enumerate(cases)]
    rows = [[label] + [value(c, r) for c, r in cases] for label, value in CALC_ROWS if label not in drop]
    return cols, rows


def calc_notes(report):
    return lines(report.calc.get('notes'))


def calc_highlight(row):
    return row[0] in CALC_HIGHLIGHT
