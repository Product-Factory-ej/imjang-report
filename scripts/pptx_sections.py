#!/usr/bin/env python3
"""발표 슬라이드(.pptx)의 장 — 보고서 한 부분마다 함수 하나. SECTIONS에 적힌 순서대로 들어간다.

장에 들어갈 내용(표의 줄 · 문장)은 slide_content.py에서 받아 오고(build_deck.py와 같이 쓴다), 여기서는 그것을 발표 양식의
본문 영역(인치)에 어떻게 놓을지만 정한다. 장을 더하거나 순서를 바꿀 때는 deck_sections.py의 SECTIONS도 같이 본다.
"""
import io, math

from PIL import Image
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

import slide_content as content
from pptx_draw import (AVAIL, DARK, GRAY_BG, INK, L_CONCL, L_COVER, L_SECTION, L_TOC, LIGHT, LINE, MUTED, RED, RED_BG, ROUNDED, TEAL, TITLE_PLACEHOLDERS, W,
                       WHITE, X0, X1, Y0, Y1, YEL_BG, add_pic, add_table, add_text, basis_block, bullet_box, callout, emu, fit_widths, fit_widths_unbroken, image_size, lead_box,
                       photo_grid,
                       set_bullet, stack_blocks, table_height, text_h)
from slide_data import COMMENT_COLS, COMMENT_TITLE, calc_cases, em_width, has, img_bytes, lines, unmark

REGISTRY_FILL = {'base': YEL_BG, 'assumed': RED_BG, None: None}
AUCTION_FILL = {'self': YEL_BG, 'gray': GRAY_BG, None: None}
CONCLUSION_COLOR = {'pros': TEAL, 'cons': MUTED, 'risks': RED}
ZONE_ROWS_MAX = 12                                  # 정비구역 표에 넣는 줄 수 (가까운 순)
PLAN_MIN_W, PLAN_GAP, PLAN_CAPTION_PT = 2.4, 0.3, 10    # 도면 칸의 최소 폭 · 칸 사이(인치) · 설명 글 크기
PLAN_CAPTION_ROOM = 0.5                             # 장을 나눌 때 그림 아래 설명 글 자리로 잡아 두는 높이 (두 줄)


class PptxContext:
    """장 함수들이 같이 쓰는 것 — 보고서, 그림 기준 폴더, 지도 캡처, 만들고 있는 덱, AI 코멘트."""

    def __init__(self, report, base_dir, maps, deck, comment=None):
        self.report, self.base_dir, self.maps, self.deck, self.comment = report, base_dir, maps, deck, comment

    def image(self, item):
        """보고서의 그림 항목 → 그림 바이트 (없으면 None)"""
        return img_bytes(item.get('src'), self.base_dir)


# ── 표지 · 목차 ──
def cover(c):
    report = c.report
    s = c.deck.slide(L_COVER, '레벨업 스터디')
    for ph in s.placeholders:                        # "임장 발표 · 물건"은 제목 둘째 줄 (발표 양식과 같음)
        if ph.placeholder_format.type in TITLE_PLACEHOLDERS:
            run = ph.text_frame.add_paragraph().add_run()
            run.text = content.presentation_title(report)
            run.font.size = Pt(22)
    who = content.authors(report)                    # 이름은 한 줄에 둘씩
    paras = [[(content.presentation_date(report), {'pt': 20})]] + [[(', '.join(who[i:i + 2]), {'pt': 20})] for i in range(0, len(who), 2)]
    add_text(s, 6.28, 4.27, 4.3, 1.2, paras, color=WHITE, font='휴먼엑스포', space_after=1, margin=0.02, name='표지 정보')
    if report.is_field:
        c.deck.slide(L_TOC)


def property_chapter(c):
    c.deck.slide(L_SECTION, content.CHAPTER_PROPERTY[0])


# ── 물건 개요 ──
def overview(c):
    """왼쪽에 사건 정보 표 + 매각 일정, 오른쪽에 사진 · 한 줄 요약"""
    report = c.report
    s = c.deck.body('물건 개요', notes=content.overview_note(report))
    left_w = 5.65
    h = add_table(s, X0, Y0, [1.2, left_w - 1.2], None, content.overview_rows(report), pt=10.5, first_col_fill=LIGHT)
    rounds = content.round_rows(report)
    if rounds:
        add_table(s, X0, Y0 + h + 0.15, [0.8, 1.6, 2.15, 1.1], content.ROUND_COLS, rounds, pt=10, num=(2,), center=(0, 3),
                  row_fill=lambda r: YEL_BG if content.round_in_progress(r) else None)
    right_x = X0 + left_w + 0.25
    right_w = X1 - right_x
    photo = content.overview_photo(report)
    if photo and c.image(photo):
        add_pic(s, c.image(photo), right_x, Y0, right_w, 3.25, crop=True)
        add_text(s, right_x, Y0 + 3.27, right_w, 0.3, [photo.get('caption', '')], pt=10, color=MUTED, margin=0.02)
    summary = report.auction.get('summary')
    if has(summary):
        callout(s, right_x, Y0 + 3.75, right_w, 1.55, summary, margin=0.15)


# ── 입지 ──
def location(c):
    """위에 위치 지도, 아래 왼쪽에 역 표 · 오른쪽에 요점"""
    report = c.report
    stations = content.station_rows(report)
    s = c.deck.body('물건 분석 · 입지', notes=content.location_note(report))
    y = Y0
    location_map = c.maps.get('location')
    if location_map:
        im = Image.open(io.BytesIO(location_map))
        map_h = min(3.7, W * im.height / im.width)
        add_pic(s, location_map, X0, y, W, map_h)
        y += map_h + 0.2
    half = (W - 0.3) / 2
    if stations:
        add_table(s, X0, y, [half * 0.6, half * 0.4], content.STATION_COLS, stations, pt=10.5)
    points = content.location_points(report)
    if points:
        add_text(s, X0 + half + 0.3 if stations else X0, y, half if stations else W, Y1 - y, points, pt=12.5, bullets=True)


# ── 해당지역 ──
def region(c):
    """선정 이유 · 호재 표 · 메모, 감정평가서 문서 그림(위치도 등)이 있으면 오른쪽에"""
    report = c.report
    area = report.region
    if not content.region_has_content(area):
        return
    s = c.deck.body('해당지역 조사', notes=content.region_note(report))
    docs = report.appraisal_location_docs
    doc = docs[0] if docs else None
    text_w = 5.7 if doc else W
    y = Y0
    if has(area.get('reason')):
        box_h = text_h(area['reason'], text_w - 0.3, 13) + 0.3
        callout(s, X0, y, text_w, box_h, area['reason'])
        y += box_h + 0.15
    if has(area.get('issues')):
        y += add_table(s, X0, y, [1.7, text_w - 1.7], content.ISSUE_COLS, content.issue_rows(area), pt=10.5) + 0.2
    if has(area.get('notes')):
        add_text(s, X0, y, text_w, Y1 - y, lines(area['notes']), pt=11, bullets=True, space_after=3)
    if doc:
        doc_x, doc_w = X0 + text_w + 0.25, W - text_w - 0.25
        add_pic(s, c.image(doc), doc_x, Y0, doc_w, AVAIL - 0.35)
        add_text(s, doc_x, Y1 - 0.32, doc_w, 0.3, [f'감정평가서 {doc.get("caption", "")}'], pt=10, color=MUTED, margin=0.02, align=PP_ALIGN.CENTER)


def building_age(c):
    """건물 노후도 (빌라 · 근린주택 — building_age.py가 그린 그림) + 아래에 연식대별 범례"""
    age = c.report.age_map
    if not age:
        return
    head, total = content.age_summary(age)
    s = c.deck.body('해당지역 – 건물 노후도', notes=content.age_note(age))
    callout(s, X0, Y0, W, 0.42, head, margin=0.1)
    add_pic(s, img_bytes(age['src'], c.base_dir), X0, Y0 + 0.55, W, Y1 - Y0 - 1.05)
    x = X0
    for band in age['bands']:
        swatch = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, emu(x), emu(Y1 - 0.33), emu(0.16), emu(0.16))
        swatch.fill.solid()
        swatch.fill.fore_color.rgb = RGBColor.from_string(content.band_color(band).upper())
        swatch.line.fill.background()
        label = content.band_label(band, total)
        label_w = min(3.6, 0.15 + em_width(label) * 10.5 / 72)
        add_text(s, x + 0.2, Y1 - 0.42, label_w, 0.32, [label], pt=10.5, color=INK, margin=0.02)
        x += 0.2 + label_w + 0.1


def zones(c):
    """주변 정비구역 (모든 유형 — redev_zones.py가 브이월드 지구단위계획에서 찾아 그린 그림) + 오른쪽에 가까운 구역 표"""
    area = c.report.zone_map
    if not area:
        return
    s = c.deck.body('해당지역 – 정비구역', notes=(area.get('basis') or '') + ' 빨간 점이 본건, 회색은 존치관리구역. ' + content.MAP_CREDIT)
    callout(s, X0, Y0, W, 0.42, content.zones_headline(area), margin=0.1)
    table_w = 3.45
    pic_w = W - table_w - 0.2
    pic_h = min(Y1 - Y0 - 1.0, pic_w * (area.get('h') or 640) / (area.get('w') or 988))
    add_pic(s, img_bytes(area['src'], c.base_dir), X0, Y0 + 0.55, pic_w, pic_h)
    add_text(s, X0, Y0 + 0.62 + pic_h, pic_w, 0.4, ['빨간 점 = 본건 · 보라 = 정비 관련 구역 · 회색 = 존치관리구역(정비 제외). '
                                                '이 자료에 없는 구역도 있어요 — 구역 안인지는 토지이용계획, 진행 단계는 구청에서 확인'], pt=10, color=MUTED, margin=0.02)
    rows = content.zone_rows(area)
    add_table(s, X0 + pic_w + 0.2, Y0 + 0.55, [0.42, table_w - 1.2, 0.78], content.ZONE_COLS, rows[:ZONE_ROWS_MAX], pt=9.5, num=(2,), center=(0,))
    if len(rows) > ZONE_ROWS_MAX:
        add_text(s, X0 + pic_w + 0.2, Y1 - 0.32, table_w, 0.3, [f'가까운 {ZONE_ROWS_MAX}곳만 표시 — 나머지는 보고서 참고'], pt=9.5, color=MUTED, margin=0.02)


# ── 물건 현황 · 권리 ──
def status(c):
    """건축물대장 + 매각물건현황 — 한 장에 안 들어가면 두 장으로"""
    report = c.report
    sale = report.sale_status
    building, extra, items = content.building_rows(report), content.status_extra_lines(report), content.sale_item_rows(report)
    building_w = [1.15, W / 2 - 1.15, 1.15, W / 2 - 1.15]
    item_w = [0.6, 5.0, 1.55, 1.45, W - 8.6]
    warning = sale.get('note')
    building_h = table_height(None, building, building_w, 10.5) if building else 0
    item_h = table_height(content.SALE_ITEM_COLS, items, item_w, 10) if items else 0
    extra_h = sum(text_h(e, W - 0.4, 11) for e in extra) + 0.15 if extra else 0
    warning_h = text_h(warning, W - 0.3, 11) + 0.3 if has(warning) else 0
    position = lines(sale.get('position'))
    split = building_h + item_h + extra_h + warning_h + 0.6 > AVAIL
    s = c.deck.body('물건 현황 · 건축물대장' if split else '물건 현황', notes='건축물대장: 레벨업 MCP' + report.fetched + f' · 매각물건현황: {report.auction_site}')
    y = Y0 + (add_table(s, X0, Y0, building_w, None, building, pt=10.5, first_col_fill=LIGHT) + 0.18 if building else 0)
    if extra:
        add_text(s, X0, y, W, extra_h, extra, pt=11, bullets=True)
        y += extra_h + 0.1
    if split:
        s = c.deck.body('물건 현황 · 매각물건현황', notes=f'출처: {report.auction_site} 매각물건현황')
        y = Y0
    if items:
        y += add_table(s, X0, y, item_w, content.SALE_ITEM_COLS, items, pt=10, num=(3,), center=(0,)) + 0.15
    if split and position:
        position_h = sum(text_h(p, W - 0.4, 10.5) for p in position) + 0.1 * len(position)
        if y + position_h + warning_h < Y1:
            add_text(s, X0, y, W, position_h, position, pt=10.5, bullets=True, color=INK, space_after=2)
            y += position_h + 0.1
    if has(warning):
        add_text(s, X0, y, W, warning_h, [warning], pt=11, color=RED, fill=RED_BG, shape=ROUNDED, margin=0.12, anchor=MSO_ANCHOR.MIDDLE)


def rights(c):
    """임차인 표 · 등기부 표 · 확인할 것 — 한 장에 안 들어가면 임차인 | 등기부로 나눈다"""
    report = c.report
    r = report.rights
    head, tenants, registry, checks = content.rights_headline(r), content.tenant_rows(r), content.registry_rows(r), lines(r.get('checks'))
    tenant_w = [1.25, 1.2, 2.15, 1.8, 0.75, W - 7.15]
    registry_w = [0.75, 1.0, 1.6, 2.4, 1.45, W - 8.05, 0.85]
    tenant_h = table_height(['임차인'] * 6, tenants, tenant_w, 9.5) if tenants else 0
    registry_h = table_height(['순위'] * 7, registry, registry_w, 9.5) if registry else 0
    checks_h = (sum(text_h(x, W - 0.4, 10.5) for x in checks) + 0.45) if checks else 0
    tenant_note = lines(r.get('tenantNote'))
    tenant_note_h = (sum(text_h(x, W - 0.4, 10) for x in tenant_note) + 0.15) if tenant_note else 0
    one = 0.4 + tenant_h + registry_h + checks_h + 0.5 <= AVAIL
    s = c.deck.body('권리 분석' if one else '권리 분석 · 임차인', notes=f'출처: {report.auction_site} 임차인현황 · 등기부현황. 대항력 판단은 경매 사이트 표기를 그대로 옮긴 것')
    y = Y0
    if head:
        add_text(s, X0, y, W, 0.34, [head], pt=11.5, bold=True, color=DARK, margin=0.02)
        y += 0.42
    if tenants:
        y += add_table(s, X0, y, tenant_w, content.TENANT_COLS, tenants, pt=9.5, center=(4,),
                       row_fill=lambda row: RED_BG if content.tenant_opposes(row) else None) + 0.15
    if not one and tenant_note and y + tenant_note_h < Y1:
        add_text(s, X0, y, W, tenant_note_h, tenant_note, pt=10, bullets=True, color=MUTED, space_after=2)
    if not one:
        s = c.deck.body('권리 분석 · 등기부 · 확인할 것', notes=f'출처: {report.auction_site} 등기부현황')
        y = Y0
    if registry:
        y += add_table(s, X0, y, registry_w, content.REGISTRY_COLS, registry, pt=9.5, num=(4,), center=(6,),
                       row_fill=lambda row: REGISTRY_FILL[content.registry_mark(row)]) + 0.2
    if checks:
        box = add_text(s, X0, y, W, min(checks_h, Y1 - y), [[('확인할 것', {'bold': True, 'color': DARK})]] + checks, pt=10.5, space_after=2)
        for p in list(box.text_frame.paragraphs)[1:]:
            set_bullet(p)


def floor_plans(c):
    """감정평가서 내부구조도 · 배치도 · 평면 — 본문 높이에 맞춰 나란히 놓고, 넓은 도면은 한 장을 혼자 쓴다"""
    plans = [(data, content.plan_caption(item), size) for item in c.report.appraisal_plans[:content.PLANS_MAX]
             for data in [c.image(item)] for size in [image_size(data)] if size]
    if not plans:
        return
    pages = content.plan_pages([size for _, _, size in plans], W, AVAIL - PLAN_CAPTION_ROOM, PLAN_GAP, PLAN_MIN_W)
    for n, page in enumerate(pages):
        s = c.deck.body(content.PLAN_TITLE + (f' ({n + 1}/{len(pages)})' if len(pages) > 1 else ''), notes=content.PLAN_NOTE)
        caption_h = max(text_h(plans[i][1], cell_w - 0.1, PLAN_CAPTION_PT) for i, cell_w in page) + 0.1
        picture_h = AVAIL - caption_h - 0.08
        x = X0 + (W - sum(cell_w for _, cell_w in page) - PLAN_GAP * (len(page) - 1)) / 2      # 한 줄을 가운데에
        for i, cell_w in page:
            data, text, _ = plans[i]
            add_pic(s, data, x, Y0, cell_w, picture_h)
            add_text(s, x, Y0 + picture_h + 0.08, cell_w, caption_h, [text], pt=PLAN_CAPTION_PT, color=MUTED, margin=0.02, align=PP_ALIGN.CENTER)
            x += cell_w + PLAN_GAP


# ── 감정평가서 · 사진 · 관리 ──
def appraisal(c):
    """감정평가서 사진(6장까지) + 감정평가서에서 옮긴 근거 표"""
    report = c.report
    photos = report.appraisal_photos
    if photos:
        s = c.deck.body('감정평가서 사진', notes=content.appraisal_photo_note(report))
        add_text(s, X0, Y0 - 0.05, W, 0.32, [content.appraisal_meta(report) + ' — ' + content.APPRAISAL_CAUTION], pt=10.5, color=MUTED, margin=0.02)
        photo_grid(s, photos[:6], c.base_dir, X0, Y0 + 0.32, W, AVAIL - 0.32, cols=3)
    tables = [{'title': x.get('title'), 'lead': x.get('lead'), 'cols': x['table'].get('cols'), 'rows': x['table'].get('rows'), 'num': x['table'].get('num')}
              for x in content.appraisal_tables(report)]
    if tables:
        stack_blocks(c.deck, '감정평가서 근거', tables, notes='출처: 감정평가서')


def field_photos(c):
    """현장 사진 — 한 장에 4장씩"""
    photos = c.report.photos
    pages = math.ceil(len(photos) / 4)
    for i in range(0, len(photos), 4):
        part = photos[i:i + 4]
        s = c.deck.body('현장 사진' + (f' ({i // 4 + 1}/{pages})' if len(photos) > 4 else ''), notes='단톡방 사진 · 촬영 시각')
        photo_grid(s, part, c.base_dir, X0, Y0, W, AVAIL, cols=2 if len(part) > 1 else 1)


def management(c):
    """점유 · 관리 확인 표. 현관 안내문 사진이 있고 표가 한 장에 들어가면 오른쪽에 나란히."""
    report = c.report
    if not content.has_management(report):
        return
    rows = content.management_rows(report)
    door = content.door_photo(report)
    table_w = 6.1 if door else W
    if not (door and table_height(None, rows, [1.45, table_w - 1.45], 11) <= AVAIL):
        c.deck.table_pages('점유 · 관리 확인', None, rows, widths=[1.6, W - 1.6], pt=11, first_col_fill=LIGHT, notes=content.MGMT_NOTE)
        return
    s = c.deck.body('점유 · 관리 확인', notes=content.MGMT_NOTE)
    add_table(s, X0, Y0, [1.45, table_w - 1.45], None, rows, pt=11, first_col_fill=LIGHT)
    door_x, door_w = X0 + table_w + 0.25, W - table_w - 0.25
    add_pic(s, c.image(door), door_x, Y0, door_w, AVAIL - 0.6)
    add_text(s, door_x, Y1 - 0.55, door_w, 0.55, [door.get('caption', '')], pt=9.5, color=MUTED, margin=0.02)


# ── 시세 ──
def market_maps(c):
    """지도 카드 한 종류(월세 · 전세 · 매매 · 경매)마다 — 지도 캡처가 있으면 지도 한 장, 없으면 사례 표"""
    report = c.report
    by_kind = report.markers_by_kind()
    for kind, title, headline_key in content.market_views(report):
        markers = by_kind.get(kind)
        if not markers:
            continue
        note = content.market_note(report, kind)
        if c.maps.get(kind):
            s = c.deck.body(title, notes=note + content.map_credit(kind))
            add_pic(s, c.maps[kind], X0, Y0, W, AVAIL)
        else:
            headline = content.market_headline(report, headline_key)
            c.deck.table_pages(title, ['위치 (건물)', '가격', '내용'], content.marker_detail_rows(markers), widths=[2.2, 1.8, W - 4.0], pt=10.5, notes=note,
                               before=lead_box(unmark(headline)) if has(headline) else None)


def market_summary(c):
    """시세 요약 — 숫자 칸 · 한 줄 결론 · 실거래 표(들어가는 것까지)"""
    market = c.report.market
    stats = market.get('stats') or []
    if not (stats or has(market.get('summary'))):
        return
    s = c.deck.body('시세 요약', notes='숫자 출처는 칸마다 표시')
    n = max(1, len(stats))
    tile_w = (W - 0.2 * (n - 1)) / n
    for i, stat in enumerate(stats):
        add_text(s, X0 + i * (tile_w + 0.2), Y0, tile_w, 1.45, [[(stat.get('value', ''), {'pt': 21, 'bold': True, 'color': DARK})], [(stat.get('label', ''), {'pt': 10, 'color': MUTED})]],
                 fill=LIGHT, shape=ROUNDED, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.CENTER, margin=0.1)
    y = Y0 + 1.65
    if has(market.get('summary')):
        summary_h = text_h(market['summary'], W, 13) + 0.1
        add_text(s, X0, y, W, summary_h, [market['summary']], pt=13, bold=True, color=DARK, margin=0.04)
        y += summary_h + 0.15
    for t in content.market_tables(c.report):
        widths = fit_widths(t['cols'], t['rows'], W, 10)
        if y + table_height(t['cols'], t['rows'], widths, 10) + 0.35 > Y1:
            break
        heading = [[(t.get('title', ''), {'bold': True, 'color': DARK})]] + ([[(t['note'], {'pt': 9, 'color': MUTED})]] if has(t.get('note')) else [])
        add_text(s, X0, y, W, 0.3, heading, pt=11, margin=0.02, space_after=0)
        y += 0.55 if has(t.get('note')) else 0.32
        y += add_table(s, X0, y, widths, t['cols'], t['rows'], pt=10, num=tuple(t.get('num') or ())) + 0.2


def auctions(c):
    """인근 낙찰사례 — 통계 요약 · 사례 목록 · 같은 단지 진행 중 경매 · 낙찰 기준점 표(장 제목이 같은 것끼리 한 묶음)"""
    deck, data = c.deck, c.report.auctions
    source = content.auction_source_note(data)
    summary = content.auction_summary(data)
    if summary:
        deck.table_pages(data.get('title') or '인근 낙찰사례', summary.get('cols'), summary.get('rows'), pt=10.5, before=lead_box(data.get('lead'), 10.5),
                         after=bullet_box(data.get('bullets'), 10.5), notes=source, widths=fit_widths(summary.get('cols'), summary.get('rows'), W, 10.5))
    cases = content.auction_cases(data)
    if cases:
        mark = content.auction_case_mark(cases)
        deck.table_pages(cases.get('title') or '인근 낙찰사례 목록', cases.get('cols'), cases.get('rows'), pt=9, head_pt=9, num=tuple(cases.get('num') or ()),
                         row_fill=lambda row: AUCTION_FILL[mark(row)], notes=content.auction_cases_note(data, cases),
                         after=bullet_box([cases['note']], 9.5, MUTED) if has(cases.get('note')) else None)
    ongoing = content.auction_ongoing(data)
    if ongoing:
        mark, rows = content.auction_case_mark(ongoing), content.auction_ongoing_rows(ongoing)
        deck.table_pages(ongoing.get('title') or content.ONGOING_TITLE, ongoing['cols'], rows, pt=9.5, head_pt=9.5, num=tuple(ongoing.get('num') or ()),
                         row_fill=lambda row: AUCTION_FILL[mark(row)], notes=content.auction_ongoing_note(data, ongoing),
                         widths=fit_widths_unbroken(ongoing['cols'], rows, W, 9.5),
                         before=lead_box(ongoing.get('lead'), 10.5), after=bullet_box([ongoing['note']], 9.5, MUTED) if has(ongoing.get('note')) else None)
    for title, tables in content.basis_groups(data):
        stack_blocks(deck, title, [basis_block(b) for b in tables], notes=source)


# ── 부동산 조사 ──
def brokers(c):
    """구분 장 · 의견 종합 표 · 현장 사례 표 · 중개사마다 질문 답 표 (임장보고서에 방문한 중개사가 있을 때만)"""
    report, deck = c.report, c.deck
    visited = report.visited_brokers
    if not visited:
        return
    deck.slide(L_SECTION, content.CHAPTER_BROKERS[0])
    deck.table_pages('방문 부동산 의견 종합', content.BROKER_SUMMARY_COLS, content.broker_summary_rows(visited), widths=[2.0, 1.9, 2.4, W - 6.3], pt=10.5,
                     first_col_fill=LIGHT, notes='중개사 조사 요약', after=bullet_box(report.broker_notes, 10.5))
    cases = content.field_case_rows(report)
    if cases:
        deck.table_pages('중개사 · 현장 사례', content.FIELD_CASE_COLS, cases, widths=[0.6, 2.4, 1.9, 1.7, W - 6.6], pt=9.5, center=(0,),
                         notes='중개사가 말한 거래 · 매물 · 직접 중개 사례')
    questions = content.broker_questions(report)
    for i, broker in enumerate(visited, 1):
        answers, skipped = content.broker_answers(broker, questions)
        deck.table_pages(f'부동산 조사 {i}. {broker.get("name", "")}', content.BROKER_ANSWER_COLS, answers or [['-', '답변 없음']], widths=[1.55, W - 1.55], pt=10,
                         first_col_fill=LIGHT, before=broker_intro_box(content.broker_intro(broker)), notes=content.broker_note(skipped))


def broker_intro_box(paras):
    """중개사 소개 상자 (그리는 함수, 높이) — 문단이 없으면 None"""
    if not paras:
        return None
    box_h = sum(text_h(p, W - 0.3, 10) for p in paras) + 0.24
    return (lambda slide, y: add_text(slide, X0, y, W, box_h, paras, pt=10, color=DARK, fill=LIGHT, shape=ROUNDED, margin=0.1, space_after=1), box_h + 0.12)


# ── 결론 ──
def conclusion_chapter(c):
    c.deck.slide(L_SECTION, content.CHAPTER_CONCLUSION[0])


def calc(c):
    """수익률 표 (넘치면 쪽을 나눈다) + 아래에 가정 메모"""
    cases = calc_cases(c.report.data)
    if not cases:
        return
    cols, rows = content.calc_table(cases)
    notes = content.calc_notes(c.report)
    n = len(cases)
    c.deck.table_pages('수익률 시뮬레이션', cols, rows, widths=[1.7] + [(W - 1.7) / n] * n, pt=10.5, num=tuple(range(1, n + 1)), first_col_fill=LIGHT,
                       notes='\n'.join([content.CALC_NOTE] + notes), row_fill=lambda row: YEL_BG if content.calc_highlight(row) else None,
                       after=bullet_box(notes, 9.5, MUTED))


def conclusion(c):
    """장점 · 단점 · 리스크 줄 셋(항목은 5개까지 나란히) + 결론 I · II 상자 둘"""
    co = c.report.conclusion
    s = c.deck.slide(L_CONCL, '물건 결론', notes=content.CONCLUSION_NOTE)
    y = Y0
    for label, tag, key in content.CONCLUSION_LISTS:
        items = lines(co.get(key))
        add_text(s, X0, y, W, 1.05, [''], fill=WHITE, line=LINE, shape=ROUNDED)
        add_text(s, X0 + 0.15, y + 0.12, 1.3, 0.8, [[(label, {'pt': 18, 'bold': True, 'color': CONCLUSION_COLOR[key]})], [(tag, {'pt': 10, 'color': MUTED})]],
                 anchor=MSO_ANCHOR.MIDDLE, margin=0.02)
        shown = items[:5] or [content.EMPTY_BY_AUTHOR]
        item_w = (W - 1.75) / len(shown)
        for j, text in enumerate(shown):
            add_text(s, X0 + 1.6 + j * item_w, y + 0.1, item_w - 0.1, 0.85, [text], pt=11.5, color=INK if items else MUTED, anchor=MSO_ANCHOR.MIDDLE,
                     align=PP_ALIGN.CENTER, fill=LIGHT if items else None, shape=ROUNDED, margin=0.06)
        y += 1.2
    for j, (label, key) in enumerate(content.CONCLUSION_SAYS):
        text = co.get(key)
        add_text(s, X0 + j * (W / 2 + 0.05), 5.0, W / 2 - 0.05, 1.85,
                 [[(label, {'pt': 14, 'bold': True, 'color': DARK})], [(text or content.EMPTY_BY_AUTHOR, {'pt': 13, 'color': INK if text else MUTED})]],
                 fill=WHITE, line=LINE, shape=ROUNDED, margin=0.18, anchor=MSO_ANCHOR.MIDDLE)


def ai_comment(c):
    """AI 코멘트 — 발표자가 마무리 전에 볼 검토 메모 (맨 끝. 안내 문구 · 발표자 노트는 붙이지 않는다)"""
    comment = c.comment
    if not comment:
        return
    questions = ['예상 질문 — ' + q for q in comment['questions']]
    c.deck.table_pages(COMMENT_TITLE, COMMENT_COLS, comment['rows'], widths=[0.9, 1.9, 3.5, W - 6.3], pt=10.5, first_col_fill=LIGHT,
                       before=lead_box(comment['summary']), after=bullet_box(questions, 10, MUTED))


SECTIONS = (cover, property_chapter, overview, location, region, building_age, zones, status, floor_plans, rights, appraisal, field_photos, management,
            market_maps, market_summary, auctions, brokers, conclusion_chapter, calc, conclusion, ai_comment)
