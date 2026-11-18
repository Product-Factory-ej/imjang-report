#!/usr/bin/env python3
"""슬라이드 아티팩트의 장 — 보고서 한 부분마다 함수 하나. SECTIONS에 적힌 순서대로 덱에 들어간다.

장을 더하거나 순서를 바꿀 때: 함수를 하나 쓰고 SECTIONS에 넣는다. 장에 들어갈 내용(표의 줄 · 문장)은 slide_content.py에서
받아 오고(build_slides.py와 같이 쓴다), 여기서는 그것을 1920×1080 화면에 어떻게 놓을지만 정한다.
"""
import math

import slide_content as content
from deck_assets import fit_box, photo_chunks, photo_row
from deck_layout import (BODY_H, BW, COLGAP, GAP, ROW_GRAY, ROW_RED, ROW_YELLOW, T_LEAD, T_TBL, Block, Break, Bullets, Table, callout,
                         caption, column, esc, n_lines, row, subheading)
from slide_data import COMMENT_COLS, COMMENT_Q, COMMENT_TITLE, calc_cases, first_clause, has, img_bytes, lines, unmark

STAT_PX = 48                                        # 시세 요약 숫자 칸의 글자 크기 (.num)
REGISTRY_ROW = {'base': ROW_YELLOW, 'assumed': ROW_RED, None: None}
AUCTION_ROW = {'self': ROW_YELLOW, 'gray': ROW_GRAY, None: None}
PLAN_MIN_W = 440                                    # 좁은 도면 칸의 최소 폭 — 설명 글이 들어가게
PLAN_CAPTION_ROOM = 2 * T_TBL * 1.25 + 20           # 장을 나눌 때 그림 아래 설명 글 자리로 잡아 두는 높이 (두 줄 + 사이)


class DeckContext:
    """장 함수들이 같이 쓰는 것 — 보고서, 그림 기준 폴더, 그림 모음, 지도 캡처, 만들고 있는 덱, AI 코멘트."""

    def __init__(self, report, base_dir, assets, maps, deck, comment=None):
        self.report, self.base_dir, self.assets, self.maps, self.deck, self.comment = report, base_dir, assets, maps, deck, comment
        self.title = content.presentation_title(report)
        self.chapters = content.chapters(report)
        self.sections = {}                          # deck.json의 sections — 구분 장마다 한 묶음

    def picture(self, item, role):
        """보고서의 그림 항목 → 올릴 그림(Pic). 항목이나 그림이 없으면 None"""
        return self.assets.add(role, img_bytes(item.get('src'), self.base_dir)) if item else None

    def divider(self, sid, chapter):
        """구분 장 (차례 번호 · 이름 · 설명)"""
        name, desc = chapter
        number = self.chapters.index(chapter) + 1
        self.deck.add(sid, None, f'<p class="eyebrow">{number:02d}</p>\n<h1 class="big">{esc(name)}</h1>\n<p class="sub">{esc(desc)}</p>', cls='div')
        self.sections[sid] = {'description': f'{name} — {desc}', 'start': sid}


# ── 표지 · 목차 ──
def cover(c):
    report, auction = c.report, c.report.auction
    sub = ' · '.join(str(x) for x in [auction.get('caseNo'), auction.get('address')] if has(x))
    date, who = content.presentation_date(report), ', '.join(content.authors(report))
    body = '<p class="eyebrow">레벨업 스터디</p>\n' + f'<h1 class="big">{esc(c.title)}</h1>\n'
    if sub:
        body += f'<p class="sub">{esc(sub)}</p>\n'
    if date or who:
        body += f'<p class="who">{esc(" · ".join(x for x in [date, who] if x))}</p>\n'
    c.deck.add('cover', None, body, notes='보고서에서 만든 발표 자료예요. 글 · 표는 화면에서 바로 고칠 수 있어요.', cls='cover')
    if report.is_field:
        toc = ''.join(f'<div class="trow"><p class="tno">{i + 1:02d}</p><div class="col f"><p class="tt">{esc(name)}</p><p class="cap">{esc(desc)}</p></div></div>\n'
                      for i, (name, desc) in enumerate(c.chapters))
        c.deck.add('toc', '목차', toc)
    c.sections['intro'] = {'description': f'{c.title} — 표지' + (' · 목차' if report.is_field else ''), 'start': 'cover'}


def property_chapter(c):
    c.divider('sec-property', content.CHAPTER_PROPERTY)


# ── 물건 개요 ──
def overview(c):
    """왼쪽에 사건 정보 표(+ 매각 일정), 오른쪽에 사진 · 한 줄 요약. 사진도 요약도 없으면 표만."""
    report, deck = c.report, c.deck
    info, rounds = content.overview_rows(report), content.round_rows(report)
    note = content.overview_note(report)
    summary = report.auction.get('summary')
    photo_item = content.overview_photo(report)
    photo = c.picture(photo_item, 'photo')

    def rounds_table(width):
        return Table(content.ROUND_COLS, rounds, width=width, widths=[.14, .28, .34, .24], num=(2,), center=(0, 3),
                     row_cls=lambda r: ROW_YELLOW if content.round_in_progress(r) else None)

    if not (photo or has(summary)):
        if info or rounds:
            deck.flow('overview', '물건 개요', [Table(None, info, widths=[.2, .8], key=(0,)) if info else None, rounds_table(BW) if rounds else None], note)
        return
    left_w = 960
    right_w = BW - left_w - COLGAP
    right, summary_h = [], 0
    if has(summary):
        summary_box = callout(summary, right_w)
        summary_h = summary_box.h + 20
    if photo:
        text = photo_item.get('caption') or ''
        photo_h = int(max(220, min(right_w * 0.72, BODY_H - (38 if text else 0) - summary_h - 8)))
        right.append(Block(c.assets.tag(photo, right_w, photo_h, text or '물건 사진'), photo_h))
        if text:
            right.append(caption(text, right_w))
    if has(summary):
        right.append(summary_box)
    left = [Table(None, info, width=left_w, widths=[.2, .8], key=(0,))] if info else []
    rounds_later = None                             # 매각 일정이 왼쪽 칸에 안 들어가면 다음 장으로
    if rounds:
        table = rounds_table(left_w)
        if (left[0].h() if left else 0) + 20 + table.h() <= BODY_H:
            left.append(table)
        else:
            rounds_later = rounds_table(BW)
    deck.add('overview', '물건 개요', row(column(left, left_w).html, column(right).html), note)
    if rounds_later:
        deck.flow('overview-rounds', '물건 개요 · 매각 일정', [rounds_later], note)


# ── 입지 ──
def location(c):
    """왼쪽에 위치 지도(아래에 역 표가 들어가면 같이), 오른쪽에 요점. 지도가 없으면 역 표 · 요점만."""
    report, deck = c.report, c.deck
    stations, points = content.station_rows(report), content.location_points(report)
    map_pic = c.assets.add('map-location', c.maps.get('location'))
    note = content.location_note(report)

    def station_table(width):
        return Table(content.STATION_COLS, stations, width=width, widths=[.64, .36])

    if not map_pic:
        if stations or points:
            deck.flow('location', '물건 분석 · 입지', [station_table(BW) if stations else None, Bullets(points) if points else None], note)
        return
    w, h = fit_box(map_pic, 1000, BODY_H)
    right_w = BW - w - COLGAP
    left, right = [Block(c.assets.tag(map_pic, w, h, '본건 위치 지도', fit='contain'), h)], []
    if stations and h + 20 + station_table(w).h() <= BODY_H:
        left.append(station_table(w))
    elif stations:
        right.append(station_table(right_w))
    points_later = None                             # 요점이 오른쪽 칸에 안 들어가면 다음 장으로
    if points:
        bullets = Bullets(points, right_w)
        if sum(x.h() for x in right) + (20 if right else 0) + bullets.h() <= BODY_H:
            right.append(bullets)
        else:
            points_later = Bullets(points)
    deck.add('location', '물건 분석 · 입지', row(column(left, w).html, column(right).html) if right else column(left, w).html, note)
    if points_later:
        deck.flow('location-points', '물건 분석 · 입지 요점', [points_later], note)


# ── 해당지역 ──
def region(c):
    """선정 이유 · 호재 표 · 메모. 감정평가서 문서 그림(위치도 등)이 있고 글이 한 장에 들어가면 오른쪽에 나란히."""
    report, deck = c.report, c.deck
    area = report.region
    if not content.region_has_content(area):
        return
    note = content.region_note(report)

    def blocks(width):
        return [callout(area['reason'], width) if has(area.get('reason')) else None,
                Table(content.ISSUE_COLS, content.issue_rows(area), width=width, widths=[.24, .76]) if has(area.get('issues')) else None,
                Bullets(area['notes'], width) if has(area.get('notes')) else None]

    docs = report.appraisal_location_docs
    doc = c.picture(docs[0], 'doc') if docs else None
    doc_text = f'감정평가서 {docs[0].get("caption", "")}'.strip() if docs else ''
    if doc:
        left_w = 1040
        right_w = BW - left_w - COLGAP
        left = column([b for b in blocks(left_w) if b is not None], left_w)
        if left.h <= BODY_H:
            w, h = fit_box(doc, right_w, BODY_H - 42)
            right = column([Block(c.assets.tag(doc, w, h, doc_text, fit='contain'), h), caption(doc_text, right_w)])
            deck.add('region', '해당지역 조사', row(left.html, right.html), note)
            return
    deck.flow('region', '해당지역 조사', blocks(BW), note)
    if doc:
        w, h = fit_box(doc, BW, BODY_H - 42)
        deck.add('region-doc', '해당지역 조사 · 감정평가서 자료', c.assets.tag(doc, w, h, doc_text, fit='contain') + f'\n<p class="cap">{esc(doc_text)}</p>', note)


def building_age(c):
    """건물 노후도 (빌라 · 근린주택 — 보고서 빌드가 그린 그림) + 오른쪽에 연식대별 비율"""
    age = c.report.age_map
    pic = c.assets.add('age', img_bytes(age['src'], c.base_dir)) if age else None
    if not pic:
        return
    head, total = content.age_summary(age)
    w, h = fit_box(pic, 1040, BODY_H)
    right_w = BW - w - COLGAP
    right = [callout(head, right_w)]
    for band in age['bands']:
        swatch = f'<div class="sw" style="background:#{content.band_color(band)}"></div>'
        right.append(Block(f'<div class="lg">{swatch}<p class="lt">{esc(content.band_label(band, total))}</p></div>', 34))
    right.append(caption('굵은 테두리 · 검은 고리가 본건', right_w))
    c.deck.add('age', '해당지역 – 건물 노후도', row(c.assets.tag(pic, w, h, '건물 노후도 지도', fit='contain'), column(right).html), content.age_note(age))


def zones(c):
    """주변 정비구역 (모든 유형 — 보고서 빌드가 브이월드 자료로 그린 그림) + 오른쪽에 가까운 구역 표(들어가는 만큼)"""
    area = c.report.zone_map
    pic = c.assets.add('zones', img_bytes(area['src'], c.base_dir)) if area else None
    if not pic:
        return
    head = callout(content.zones_headline(area))
    room = BODY_H - head.h - GAP
    w, h = fit_box(pic, 1000, room)
    table_w = BW - w - COLGAP
    rows = content.zone_rows(area)

    def table(count):
        return Table(content.ZONE_COLS, rows[:count], width=table_w, widths=[.14, .6, .26], num=(2,), center=(0,))

    def legend(count):
        cut = f' · 가까운 {count}곳만 표시' if count < len(rows) else ''
        return caption('빨간 점 = 본건 · 보라 = 정비 관련 구역 · 회색 = 존치관리구역(정비 제외)' + cut, table_w)

    count = len(rows)
    while count > 1 and table(count).h() + 20 + legend(count).h > room:
        count -= 1
    note = (area.get('basis') or '이 자료에 없는 구역도 있어요 — 구역 안인지는 토지이용계획, 진행 단계는 구청에서 확인.') + ' 빨간 점이 본건, 회색은 존치관리구역. ' + content.MAP_CREDIT
    body = head.html + '\n' + row(c.assets.tag(pic, w, h, '주변 정비구역 지도', fit='contain'), column([table(count), legend(count)]).html)
    c.deck.add('zones', '해당지역 – 정비구역', body, note)


# ── 물건 현황 · 권리 ──
def status(c):
    """건축물대장 + 매각물건현황"""
    report = c.report
    sale = report.sale_status
    building, extra, items = content.building_rows(report), content.status_extra_lines(report), content.sale_item_rows(report)
    blocks = [Table(None, building, widths=[.14, .36, .14, .36], key=(0, 2)) if building else None,
              Bullets(extra) if extra else None,
              Table(content.SALE_ITEM_COLS, items, num=(3,), center=(0,)) if items else None,
              Bullets(sale.get('position'), small=True) if has(sale.get('position')) else None,
              callout(sale['note'], cls='warn') if has(sale.get('note')) else None]
    if any(b is not None for b in blocks):
        c.deck.flow('status', '물건 현황', blocks, '건축물대장: 레벨업 MCP' + report.fetched + f' · 매각물건현황: {report.auction_site}')


def floor_plans(c):
    """감정평가서 내부구조도 · 배치도 · 평면 — 본문 높이에 맞춰 나란히 놓고, 넓은 도면은 한 장을 혼자 쓴다"""
    plans = [(pic, content.plan_caption(item)) for item in c.report.appraisal_plans[:content.PLANS_MAX] for pic in [c.picture(item, 'plan')] if pic]
    if not plans:
        return
    pages = content.plan_pages([(pic.w, pic.h) for pic, _ in plans], BW, BODY_H - PLAN_CAPTION_ROOM, COLGAP, PLAN_MIN_W)
    for n, page in enumerate(pages):
        cells = [(plans[i][0], plans[i][1], int(cell_w)) for i, cell_w in page]
        captions = [caption(text, cell_w) for _, text, cell_w in cells]
        picture_h = BODY_H - max(cap.h for cap in captions) - 20         # 칸 안에서 그림과 설명 글 사이가 20px
        columns = []
        for (pic, text, cell_w), cap in zip(cells, captions):
            w, h = fit_box(pic, cell_w, picture_h)
            columns.append(column([Block(c.assets.tag(pic, w, h, text, fit='contain'), h), cap], cell_w).html)
        title = content.PLAN_TITLE + (f' ({n + 1}/{len(pages)})' if len(pages) > 1 else '')
        c.deck.add('plans' if n == 0 else f'plans-{n + 1}', title, row(*columns), content.PLAN_NOTE)


def rights(c):
    report = c.report
    r = report.rights
    head, tenants, registry, checks = content.rights_headline(r), content.tenant_rows(r), content.registry_rows(r), lines(r.get('checks'))
    blocks = [caption(head, cls='key', keep=True) if head else None,
              Table(content.TENANT_COLS, tenants, center=(4,), row_cls=lambda row_: ROW_RED if content.tenant_opposes(row_) else None) if tenants else None,
              Bullets(r.get('tenantNote'), small=True) if has(r.get('tenantNote')) else None,
              Table(content.REGISTRY_COLS, registry, num=(4,), center=(0, 6), row_cls=lambda row_: REGISTRY_ROW[content.registry_mark(row_)]) if registry else None,
              subheading('확인할 것') if checks else None, Bullets(checks) if checks else None]
    if any(b is not None for b in blocks):
        c.deck.flow('rights', '권리 분석', blocks, f'출처: {report.auction_site} 임차인현황 · 등기부현황. 대항력 판단은 경매 사이트 표기를 그대로 옮긴 것. '
                                               '노란 줄 = 말소기준권리, 붉은 줄 = 대항력 있음 · 인수')


# ── 사진 ──
def photo_slides(c, sid, title, items, role, notes, lead_text=None):
    """사진 항목들을 한 장에 한 줄씩 (lead_text = 사진 위 설명 한 줄)"""
    pics = [(pic, content.photo_caption(item)) for item in items for pic in [c.picture(item, role)] if pic]
    chunks = photo_chunks(pics)
    for i, part in enumerate(chunks):
        lead = caption(lead_text) if lead_text else None
        avail = BODY_H - (lead.h + GAP if lead else 0)
        c.deck.add(sid if i == 0 else f'{sid}-{i + 1}', title + (f' ({i + 1}/{len(chunks)})' if len(chunks) > 1 else ''),
                   (lead.html + '\n' if lead else '') + photo_row(c.assets, part, avail, title), notes)


def appraisal(c):
    """감정평가서 사진(8장까지) + 감정평가서에서 옮긴 근거 표"""
    report = c.report
    photos = report.appraisal_photos
    if photos:
        meta = content.appraisal_meta(report)
        photo_slides(c, 'appraisal-photos', '감정평가서 사진', photos[:8], 'apr', content.appraisal_photo_note(report),
                     (meta + ' — ' if meta else '') + content.APPRAISAL_CAUTION)
    blocks = []
    for x in content.appraisal_tables(report):
        blocks += [subheading(x['title']) if has(x.get('title')) else None, callout(x['lead'], cls='info', keep=True) if has(x.get('lead')) else None,
                   Table(x['table'].get('cols'), x['table']['rows'], num=tuple(x['table'].get('num') or ()))]
    if blocks:
        c.deck.flow('appraisal-basis', '감정평가서 근거', blocks, '출처: 감정평가서')


def field_photos(c):
    if c.report.photos:
        photo_slides(c, 'photos', '현장 사진', c.report.photos, 'photo', '단톡방 사진 · 촬영 시각')


def management(c):
    """점유 · 관리 확인 표. 현관 안내문 사진이 있고 표가 한 장에 들어가면 오른쪽에 나란히."""
    report = c.report
    if not content.has_management(report):
        return
    rows = content.management_rows(report)
    door_item = content.door_photo(report)
    door = c.picture(door_item, 'photo')
    left_w = 1080
    table = Table(None, rows, width=left_w, widths=[.22, .78], key=(0,))
    if not (door and table.h() <= BODY_H):
        c.deck.flow('mgmt', '점유 · 관리 확인', [Table(None, rows, widths=[.18, .82], key=(0,))], content.MGMT_NOTE)
        return
    right_w = BW - left_w - COLGAP
    text = door_item.get('caption', '')
    text_block = caption(text, right_w) if text else None
    w, h = fit_box(door, right_w, BODY_H - (text_block.h + 20 if text_block else 0))
    right = [Block(c.assets.tag(door, w, h, text or '현관 안내문', fit='contain'), h)] + ([text_block] if text_block else [])
    c.deck.add('mgmt', '점유 · 관리 확인', row(column([table], left_w).html, column(right).html), content.MGMT_NOTE)


# ── 시세 ──
def market_maps(c):
    """지도 카드 한 종류(월세 · 전세 · 매매 · 경매)마다 한 장 — 지도 캡처가 있으면 지도 + 가격 표, 없으면 사례 표"""
    report = c.report
    by_kind = report.markers_by_kind()
    for kind, title, headline_key in content.market_views(report):
        markers = by_kind.get(kind)
        if not markers:
            continue
        note = content.market_note(report, kind)
        headline = unmark(content.market_headline(report, headline_key))
        map_pic = c.assets.add(f'map-{kind}', c.maps.get(kind))
        if map_pic:
            market_map_slide(c, kind, title, markers, headline, map_pic, note + content.map_credit(kind))
        else:
            market_table_slides(c, kind, title, markers, headline, note)


def market_map_slide(c, kind, title, markers, headline, map_pic, note):
    """왼쪽 지도, 오른쪽에 머리 문장 + 가격 표 — 표는 들어가는 줄까지만 넣고 나머지는 '외 n곳'"""
    w, h = fit_box(map_pic, 1120, BODY_H)
    right_w = BW - w - COLGAP
    right = [callout(headline, right_w)] if has(headline) else []
    used = sum(b.h for b in right) + (20 if right else 0)
    prices = [[content.marker_name(m), unmark(m.get('key', '')) or first_clause(m.get('note'))] for m in markers]

    def table(count):
        return Table(['위치 (건물)', '가격'], prices[:count], width=right_w, widths=[.5, .5])

    def rest(count):
        return caption(f'외 {len(prices) - count}곳은 지도 참고', right_w) if count < len(prices) else None

    count = len(prices)
    while count > 0 and used + table(count).h() + (20 + rest(count).h if rest(count) else 0) > BODY_H:
        count -= 1
    if count:
        right.append(table(count))
        if rest(count):
            right.append(rest(count))
    image = c.assets.tag(map_pic, w, h, title + ' 지도', fit='contain')
    c.deck.add(f'market-{kind}', title, row(image, column(right).html) if right else image, note)


def market_table_slides(c, kind, title, markers, headline, note):
    rows = content.marker_detail_rows(markers)
    if any(has(r[1]) for r in rows):
        table = Table(['위치 (건물)', '가격', '내용'], rows, widths=[.24, .2, .56])
    else:                                           # 가격 칸이 다 비었으면 그 칸을 뺀다
        table = Table(['위치 (건물)', '내용'], [[r[0], r[2]] for r in rows], widths=[.3, .7])
    c.deck.flow(f'market-{kind}', title, [callout(headline) if has(headline) else None, table], note)


def stat_tiles(stats):
    """숫자 칸 줄들 — 값이 모두 한 줄에 들어가는 배치(한 줄에 4칸까지, 안 되면 두 줄로)를 고른다"""
    tile_w = lambda per_row: (BW - GAP * (per_row - 1)) / per_row - 56
    one_line = lambda per_row: all(n_lines(s.get('value', ''), tile_w(per_row), STAT_PX, True) == 1 for s in stats)
    per_row = next((n for n in (len(stats), math.ceil(len(stats) / 2)) if 1 <= n <= 4 and one_line(n)), min(len(stats), 2) or 1)
    blocks = []
    for i in range(0, len(stats), per_row or 1):
        part = stats[i:i + per_row]
        w = tile_w(len(part))
        h = max(n_lines(s.get('value', ''), w, STAT_PX, True) * STAT_PX * 1.2 + 8 + n_lines(s.get('label', ''), w, T_TBL) * T_TBL * 1.25 for s in part) + 48
        tiles = '\n'.join(f'<div class="tile"><p class="num">{esc(s.get("value", ""))}</p><p class="cap">{esc(s.get("label", ""))}</p></div>' for s in part)
        blocks.append(Block('<div class="tiles">\n' + tiles + '\n</div>', h))
    return blocks


def market_summary(c):
    """시세 요약 — 숫자 칸 · 한 줄 결론 · 실거래 표"""
    market = c.report.market
    stats = [s for s in (market.get('stats') or []) if has(s.get('value')) or has(s.get('label'))]
    tables = content.market_tables(c.report)
    if not (stats or has(market.get('summary')) or tables):
        return
    blocks = stat_tiles(stats)
    if has(market.get('summary')):
        blocks.append(callout(market['summary']))
    for t in tables:
        blocks += [subheading(t['title']) if has(t.get('title')) else None, caption(t['note'], keep=True) if has(t.get('note')) else None,
                   Table(t.get('cols'), t['rows'], num=tuple(t.get('num') or ()))]
    c.deck.flow('market', '시세 요약', blocks, '숫자 출처는 칸마다 표시')


def auctions(c):
    """인근 낙찰사례 — 통계 요약 · 사례 목록 · 같은 단지 진행 중 경매 · 낙찰 기준점 표(장 제목이 같은 것끼리 한 묶음)"""
    deck, data = c.deck, c.report.auctions
    source = content.auction_source_note(data)
    summary = content.auction_summary(data)
    if summary:
        deck.flow('auctions', data.get('title') or '인근 낙찰사례',
                  [callout(data['lead'], cls='info', keep=True) if has(data.get('lead')) else None, Table(summary.get('cols'), summary['rows']),
                   Bullets(data['bullets']) if has(data.get('bullets')) else None], source)
    cases = content.auction_cases(data)
    if cases:
        mark = content.auction_case_mark(cases)
        deck.flow('auction-cases', cases.get('title') or '인근 낙찰사례 목록',
                  [Table(cases.get('cols'), cases['rows'], num=tuple(cases.get('num') or ()), row_cls=lambda r: AUCTION_ROW[mark(r)]),
                   Bullets([cases['note']], small=True) if has(cases.get('note')) else None],
                  content.auction_cases_note(data, cases))
    ongoing = content.auction_ongoing(data)
    if ongoing:
        mark = content.auction_case_mark(ongoing)
        deck.flow('auction-ongoing', ongoing.get('title') or content.ONGOING_TITLE,
                  [callout(ongoing['lead'], cls='info', keep=True) if has(ongoing.get('lead')) else None,
                   Table(ongoing['cols'], content.auction_ongoing_rows(ongoing), num=tuple(ongoing.get('num') or ()), row_cls=lambda r: AUCTION_ROW[mark(r)]),
                   Bullets([ongoing['note']], small=True) if has(ongoing.get('note')) else None],
                  content.auction_ongoing_note(data, ongoing))
    for i, (title, tables) in enumerate(content.basis_groups(data)):
        blocks = []
        for b in tables:
            short = tuple(j for j, width in enumerate(content.column_text_widths(b['cols'], b['rows'])) if width <= 18)     # 짧은 칸만 가운데 맞춤
            blocks += [subheading(b['title']) if has(b.get('title')) else None, callout(b['lead'], cls='info', keep=True) if has(b.get('lead')) else None,
                       Table(b['cols'], b['rows'], center=short), Bullets(b['bullets']) if has(b.get('bullets')) else None]
        deck.flow(f'auction-basis-{i + 1}', title, blocks, source)


# ── 부동산 조사 ──
def brokers(c):
    """구분 장 · 의견 종합 표 · 현장 사례 표 · 중개사마다 질문 답 표 (임장보고서에 방문한 중개사가 있을 때만)"""
    report, deck = c.report, c.deck
    visited = report.visited_brokers
    if not visited:
        return
    c.divider('sec-brokers', content.CHAPTER_BROKERS)
    deck.flow('brokers', '방문 부동산 의견 종합',
              [Table(content.BROKER_SUMMARY_COLS, content.broker_summary_rows(visited), widths=[.2, .19, .24, .37], key=(0,)),
               Bullets(report.broker_notes) if has(report.broker_notes) else None], '중개사 조사 요약')
    cases = content.field_case_rows(report)
    if cases:
        deck.flow('field-cases', '중개사 · 현장 사례', [Table(content.FIELD_CASE_COLS, cases, center=(0,))], '중개사가 말한 거래 · 매물 · 직접 중개 사례')
    questions = content.broker_questions(report)
    for i, broker in enumerate(visited, 1):
        intro = content.broker_intro(broker)
        answers, skipped = content.broker_answers(broker, questions)
        deck.flow(f'broker-{i}', f'부동산 조사 {i}. {broker.get("name", "")}',
                  [callout('\n'.join(intro), cls='info', keep=True) if intro else None,
                   Table(content.BROKER_ANSWER_COLS, answers or [['-', '답변 없음']], widths=[.2, .8], key=(0,))], content.broker_note(skipped))


# ── 결론 ──
def conclusion_chapter(c):
    c.divider('sec-conclusion', content.CHAPTER_CONCLUSION)


def calc(c):
    """수익률 표 — 한 장에 다 들어가면 그대로, 아니면 좌우 두 표(Case 2개까지) → 위아래 두 장 → 줄 단위로 넘기기 순으로 시도"""
    deck = c.deck
    cases = calc_cases(c.report.data)
    if not cases:
        return
    cols, rows = content.calc_table(cases)
    notes = content.calc_notes(c.report)
    note = '\n'.join([content.CALC_NOTE + '. 노란 줄 = 실투자금 · 수익률'] + notes)
    n = len(cases)
    numbers = tuple(range(1, n + 1))
    highlight = lambda r: ROW_YELLOW if content.calc_highlight(r) else None

    def table(part, width, label_w):
        return Table(cols, part, width=width, widths=[label_w] + [(1 - label_w) / n] * n, num=numbers, key=(0,), row_cls=highlight)

    full = Table(cols, rows, widths=[.22] + [.78 / n] * n, num=numbers, key=(0,), row_cls=highlight)
    notes_block = Bullets(notes, small=True) if notes else None
    half = (BW - COLGAP) // 2
    cut = next((i for i, r in enumerate(rows) if r[0] == content.CALC_SPLIT_AT), math.ceil(len(rows) / 2))      # 매입 쪽 | 매도 · 수익률 쪽
    title = '수익률 시뮬레이션'
    if full.h() + (GAP + notes_block.h() if notes_block else 0) <= BODY_H:
        deck.flow('calc', title, [full, notes_block], note)
    elif n <= 2 and max(table(rows[:cut], half, .3).h(), table(rows[cut:], half, .3).h()) <= BODY_H:      # 좌우 두 표로 한 장에
        right = [table(rows[cut:], half, .3)]
        side_notes = Bullets(notes, half, small=True) if notes else None
        if side_notes and right[0].h() + 20 + side_notes.h() <= BODY_H:
            right.append(side_notes)
            side_notes = None
        deck.add('calc', title, row(column([table(rows[:cut], half, .3)], half).html, column(right, half).html), note)
        if side_notes:                              # 가정 메모가 오른쪽 칸에 안 들어가면 다음 장으로
            deck.flow('calc-notes', title + ' · 가정', [notes_block], note)
    elif 0 < cut < len(rows) and table(rows[:cut], BW, .22).h() <= BODY_H:
        deck.flow('calc', title, [table(rows[:cut], BW, .22), Break(), table(rows[cut:], BW, .22), notes_block], note)
    else:
        deck.flow('calc', title, [full, notes_block], note)


def conclusion(c):
    """장점 · 단점 · 리스크 카드 세 개 + 결론 I · II 카드 두 개 — 한 장에 안 들어가면 두 장으로"""
    co = c.report.conclusion
    card_w = (BW - GAP * 2) // 3 - 68
    cards, cards_h = [], 0
    for label, tag, key in content.CONCLUSION_LISTS:
        items = lines(co.get(key))
        bullets = Bullets(items, card_w + 48) if items else None
        inner = bullets.html if bullets else f'<p class="cap">{content.EMPTY_BY_AUTHOR}</p>'
        cards.append(f'<div class="card">\n<p class="tag">{tag}</p>\n<h3>{label}</h3>\n{inner}\n</div>')
        cards_h = max(cards_h, 29 + 36 + 28 + (bullets.h() if bullets else 30) + 60)
    say_w = (BW - GAP) // 2 - 68
    says, says_h = [], 0
    for label, key in content.CONCLUSION_SAYS:
        text = co.get(key)
        shown = text if has(text) else content.EMPTY_BY_AUTHOR
        says.append(f'<div class="card">\n<p class="tag">{label}</p>\n<p class="say{"" if has(text) else " mut"}">{esc(shown)}</p>\n</div>')
        says_h = max(says_h, 29 + 14 + n_lines(shown, say_w, T_LEAD, True) * T_LEAD * 1.4 + 60)
    cards_html = '<div class="prow">\n' + '\n'.join(cards) + '\n</div>'
    says_html = '<div class="prow">\n' + '\n'.join(says) + '\n</div>'
    if cards_h + GAP + says_h <= BODY_H:
        c.deck.add('conclusion', '물건 결론', cards_html + '\n' + says_html, content.CONCLUSION_NOTE)
    else:
        c.deck.add('conclusion-points', '물건 결론 · 장단점', cards_html, content.CONCLUSION_NOTE)
        c.deck.add('conclusion', '물건 결론', says_html, content.CONCLUSION_NOTE)


def ai_comment(c):
    """AI 코멘트 — 발표자가 마무리 전에 볼 검토 메모 (맨 끝. 안내 문구 · 발표자 노트는 붙이지 않는다)"""
    comment = c.comment
    if not comment:
        return
    blocks = [callout(comment['summary'], keep=True) if comment['summary'] else None,
              Table(COMMENT_COLS, comment['rows'], widths=[.08, .15, .385, .385], key=(0,)) if comment['rows'] else None]
    if comment['questions']:                         # 제목과 질문은 한 덩어리 — 쪽이 넘어가도 갈라지지 않게
        heading, questions = subheading(COMMENT_Q), Bullets(comment['questions'])
        blocks.append(Block(heading.html + '\n' + questions.html, heading.h + GAP + questions.h()))
    c.deck.flow('ai-comment', COMMENT_TITLE, blocks)
    c.sections['ai-comment'] = {'description': 'AI 코멘트 — 마무리 전에 볼 것', 'start': 'ai-comment'}


SECTIONS = (cover, property_chapter, overview, location, region, building_age, zones, status, floor_plans, rights, appraisal, field_photos, management,
            market_maps, market_summary, auctions, brokers, conclusion_chapter, calc, conclusion, ai_comment)
