#!/usr/bin/env python3
"""클로바노트 녹취 텍스트(부동산 여러 곳을 이어 붙인 것)를 부동산별로 나누고, 발언 시각 · 금액 언급을 정리한다.

사용법:
  python3 split_transcript.py 녹취.txt [--json transcript.json] [--md transcript.md]

입력 형식 (클로바노트 '텍스트 내보내기'를 이어 붙인 것):
  가나다공인중개사무소            ← 머리글 = 노트 제목(부동산 이름). 아래에 날짜 · 길이 줄이 있어도 된다
  참석자 1 00:00                  ← 말한 사람 + 시각
  네 몇 평이에요?
                                   ← 빈 줄로 발언 구분
  참석자 2 00:08
  가나동 123-45번지
  라마바부동산                    ← 다음 부동산 (앞에 빈 줄이 없어도 된다)
  참석자 1 00:06                  ← 시각이 되돌아감 = 새 노트
  ...

- 새 노트는 두 가지로 알아본다.
  · 발언 묶음 앞에 빈 줄로 떨어진 줄: 부동산 · 공인중개 · 사무소 같은 말이 있거나, 다음 발언 시각이 앞 발언보다 앞서면 머리글.
  · 시각이 되돌아감: 클로바노트는 한 노트 안에서 시각이 늘기만 하므로, 다음 발언 시각이 앞 발언보다 앞서면 빈 줄이
    없어도 거기서 새 노트다(카톡 · 메모장으로 복사하면 빈 줄이 사라지기도 한다). 이때 앞 발언 끝줄이 머리글로 보이면
    떼어 새 노트 이름으로 쓴다 — 머리글로 보는 줄: 문장으로 끝나지 않고(끝이 . ? ! , ~ 나 요 · 다 · 죠 · 까 · 네 같은
    끝말이 아님), 부동산 · 공인중개 · 사무소 같은 말이 있으면 30자 이하, 없으면 20자 이하. 끝에서 3줄까지 보고 그 안의
    부동산 이름 줄부터(아래 날짜 줄은 메모로), 없으면 마지막 한 줄. 발언 첫 줄은 떼지 않는다. 머리글로 볼 줄이 없으면
    이름을 "(머리글 없음 n)"(n = 노트 번호)으로 두고 나눈다 — 이름은 사용자에게 확인한다.
  · 시각이 되돌아가지 않으면 부동산 이름 줄이 나와도 발언으로 둔다(중개사가 다른 부동산 이름을 말한 것일 수 있다).
- 참석자 번호는 노트마다 새로 매겨져서 같은 사람도 번호가 다르다. 누가 중개사인지는 Claude가 내용으로 판단한다.
- 같은 내용이 두 번 붙은 노트(복사 실수)는 duplicateOf로 표시한다(발언 90% 이상 같으면).
- 금액 · 비율 언급("2억 2천", "1억 6~7천", "126%")을 시각과 함께 뽑는다. 받아쓰기 숫자는 틀리는 일이 많아서
  (예: "2002억 초반" → 2억 초반, "1억 850" → 1억 8,500) 고치지 않고 원문 그대로 둔다. Claude가 앞뒤 문맥으로 읽는다.

출력:
  --json 은 보고서 작성용 구조, --md 는 Claude가 읽는 촘촘한 정리본을 파일로 저장한다.
  --json · --md 중 하나라도 주면 화면에는 요약만 찍는다(부동산별 이름 · 발언 수 · 시간 · 금액 언급 수 · 중복 여부,
  저장한 파일 경로). 전문은 파일에서 읽는다 — 같은 내용을 두 번 읽지 않게. 둘 다 안 주면 정리본 전체를 화면에.

정리본 형식 (발언 · 시각 · 금액은 하나도 빼지 않고 형식만 줄인다. 말은 고치지 않는다):
  ## 1. 가나다공인중개사무소 · 발언 37 · 00:00~02:50 · 화자 1~3      ← 부동산 머리글 + 화자 범례
  금액: 1억 5천(00:20,01:35) 120%(00:59)        ← 금액별로 나온 시각을 묶음. 금액마다 괄호로 끝난다
  [00:20]1: 1억 5천 정도면 나가요.             ← [시각]화자: 발언. 화자 숫자 = 그 노트의 "참석자 N", 이름은 그대로
  중복 노트는 전문 대신 "→ n번 노트와 같음(100%)" 한 줄, 다른 발언이 있으면 그것만 싣는다.
"""
import difflib, json, re, sys

SPEAKER = re.compile(r'^(참석자\s*\d+|[^\s\d:<][^\s:]{0,11})\s+(\d{1,2}:\d{2}(?::\d{2})?)\s*$')
OFFICE = re.compile(r'공인중개|부동산|중개사무소|사무소|컨설팅|중개법인')
TAG = re.compile(r'^\s*</?[A-Za-z_][^>]*>\s*$')     # 붙여넣기 표시 같은 꺾쇠 태그 줄은 무시
NUM = r'\d[\d,.]*'
RNG = rf'{NUM}(?:\s*~\s*{NUM}|\s+\d(?=\s*천))?'      # "6~7천", 받아쓰기의 "7 8천"(7~8천)
EOK = rf'{RNG}\s*억(?:\s*(?:{RNG}\s*천(?:\s*{NUM}(?!\s*[억천만\d]))?|{NUM}(?!\s*[억천만\d])|천))?(?:\s*만)?(?:\s*원)?'
AMOUNT = re.compile(
    rf'{EOK}(?:\s*~\s*{EOK})?'                       # "1억 9천~2억" 같은 범위는 하나로
    rf'|{NUM}\s*(?:%|퍼센트|프로)'
    rf'|{RNG}\s*(?:천만|천|백만|만)\s*원?')


def secs(t):
    p = [int(x) for x in t.split(':')]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def read(path):
    raw = open(path, 'rb').read()
    for enc in ('utf-8-sig', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode('utf-8', 'replace')


def paragraphs(text):
    out, cur = [], []
    for line in text.splitlines():
        if TAG.match(line):
            continue
        if line.strip():
            cur.append(line.strip())
        elif cur:
            out.append(cur); cur = []
    if cur:
        out.append(cur)
    return out


NO_HEAD = '(머리글 없음'      # 시각만 되돌아가고 머리글 줄이 없던 노트의 이름: "(머리글 없음 3)"
SENT_END = re.compile(r'(?:[.?!…~,]|[요다죠까네니지고게데야어아예음함해서나래군걸며면])$')


def header_like(line):
    """머리글로 볼 줄: 문장으로 끝나지 않고(. ? ! 나 요 · 다 · 죠 같은 끝말이 아님) 짧은 줄 —
    부동산 · 공인중개 · 사무소 같은 말이 있으면 30자까지, 없으면 20자까지."""
    return not SENT_END.search(line) and len(line) <= (30 if OFFICE.search(line) else 20)


def take_header(lines):
    """시각이 되돌아간 발언 바로 앞 발언의 끝줄들에서 머리글을 떼어 낸다(lines를 고친다). 없으면 None.
    끝에서부터 머리글처럼 보이는 줄을 3줄까지 보고(발언 첫 줄은 남김), 그 안에 부동산 이름 줄이 있으면
    거기부터(아래는 날짜 · 길이 같은 메모 줄), 없으면 마지막 한 줄을 머리글로 본다."""
    j = len(lines)
    while j > max(1, len(lines) - 3) and header_like(lines[j - 1]):
        j -= 1
    if j == len(lines):
        return None
    block = lines[j:]
    k = next((n for n, l in enumerate(block) if OFFICE.search(l)), len(block) - 1)
    head = block[k:]
    del lines[j + k:]
    return head


def split(text):
    sections, skipped = [], []

    def last_time():
        s = sections[-1] if sections else None
        return secs(s['utterances'][-1]['time']) if s and s['utterances'] else None

    def new_section(lines):
        sections.append({'name': lines[0], 'meta': lines[1:], 'utterances': []})

    lines_of = {}   # id(발언) → 그 발언을 이룬 원문 줄들 (시각이 되돌아갈 때 끝의 머리글 줄을 떼어 내려고)

    paras = paragraphs(text)
    for i, para in enumerate(paras):
        k = next((j for j, l in enumerate(para) if SPEAKER.match(l)), None)
        pre = para[:k] if k is not None else para
        if pre:
            # 다음 발언 시각 (이 문단 안이나 다음 문단 첫 줄)
            nxt = SPEAKER.match(para[k]) if k is not None else next((SPEAKER.match(p[0]) for p in paras[i + 1:i + 2] if SPEAKER.match(p[0])), None)
            lt = last_time()
            reset = nxt is not None and lt is not None and secs(nxt.group(2)) < lt
            if nxt is not None and (not sections or OFFICE.search(pre[0]) or reset):
                if sections and not sections[-1]['utterances']:
                    skipped.append(sections.pop()['name'])
                new_section(pre)
            elif sections and sections[-1]['utterances']:
                sections[-1]['utterances'][-1]['text'] += ' ' + ' '.join(pre)   # 빈 줄로 끊긴 긴 발언
                lines_of[id(sections[-1]['utterances'][-1])] += pre
            else:
                skipped.append(pre[0])
        if k is None:
            continue
        cur = None
        for l in para[k:]:
            m = SPEAKER.match(l)
            if m:
                if not sections:
                    new_section(['(제목 없음)'])
                lt = last_time()
                if lt is not None and secs(m.group(2)) < lt:
                    # 시각이 되돌아감 = 새 노트 (머리글 앞 빈 줄이 없어 머리글이 앞 발언 끝에 붙은 경우)
                    prev = sections[-1]['utterances'][-1]
                    head = take_header(lines_of[id(prev)])
                    if head:
                        prev['text'] = ' '.join(lines_of[id(prev)])
                    new_section(head or [f'{NO_HEAD} {len(sections) + 1})'])
                cur = {'speaker': re.sub(r'\s+', ' ', m.group(1)), 'time': m.group(2), 'text': ''}
                sections[-1]['utterances'].append(cur)
                lines_of[id(cur)] = []
            elif cur is not None:
                cur['text'] = (cur['text'] + ' ' + l).strip()
                lines_of[id(cur)].append(l)
    if sections and not sections[-1]['utterances']:
        skipped.append(sections.pop()['name'])

    for idx, s in enumerate(sections):
        us = s['utterances']
        s['start'], s['end'] = us[0]['time'], us[-1]['time']
        s['speakers'] = sorted({u['speaker'] for u in us}, key=lambda x: (len(x), x))
        s['amounts'] = []
        for u in us:
            for amt in dict.fromkeys(re.sub(r'\s+', ' ', m.group(0)).strip() for m in AMOUNT.finditer(u['text'])):  # 한 발언 안 같은 금액은 한 번
                s['amounts'].append({'time': u['time'], 'speaker': u['speaker'], 'amount': amt, 'text': u['text']})
        flat = re.sub(r'\s+', '', ' '.join(u['text'] for u in us))
        s['duplicateOf'], s['similarity'] = None, None
        for prev in sections[:idx]:
            pflat = re.sub(r'\s+', '', ' '.join(u['text'] for u in prev['utterances']))
            sm = difflib.SequenceMatcher(None, flat, pflat, autojunk=False)
            if sm.real_quick_ratio() >= 0.9 and sm.quick_ratio() >= 0.9 and sm.ratio() >= 0.9:
                s['duplicateOf'], s['similarity'] = prev['name'], round(sm.ratio(), 3)
                break
    return sections, skipped


def short(speaker):
    """정리본 이름표: "참석자 1" → "1", 이름은 그대로."""
    m = re.fullmatch(r'참석자\s*(\d+)', speaker)
    return m.group(1) if m else speaker


def legend(speakers):
    nums = sorted(int(short(x)) for x in speakers if short(x) != x)
    names = [x for x in speakers if short(x) == x]
    parts = []
    if nums:
        parts.append(f'{nums[0]}~{nums[-1]}' if len(nums) > 2 and nums == list(range(nums[0], nums[-1] + 1)) else '·'.join(map(str, nums)))
    return '화자 ' + '·'.join(parts + names)


def utter_key(u):
    return (u['time'], re.sub(r'\s+', '', u['text']))


def dup_source(sections, n):
    """중복 노트가 같은 원본 노트의 위치(0부터). duplicateOf는 이름만 갖고 있어 이름이 같은 노트가 여럿이면 가장 비슷한 것."""
    s = sections[n]
    cands = [i for i in range(n) if sections[i]['name'] == s['duplicateOf']]
    if len(cands) > 1:
        keys = [utter_key(u) for u in s['utterances']]
        cands.sort(key=lambda i: -difflib.SequenceMatcher(None, keys, [utter_key(u) for u in sections[i]['utterances']], autojunk=False).ratio())
    return cands[0] if cands else None


def amount_line(amounts):
    """금액별로 나온 시각을 묶는다: 2억 2천(00:35,00:38) 126%(00:59) — 금액마다 괄호로 끝난다"""
    times = {}
    for a in amounts:
        ts = times.setdefault(a['amount'], [])
        if a['time'] not in ts:
            ts.append(a['time'])
    return '금액: ' + ' '.join(f'{k}({",".join(v)})' for k, v in times.items())


def digest(sections):
    """Claude가 읽는 촘촘한 정리본. 발언 · 시각 · 금액은 하나도 빼지 않고 형식만 줄인다."""
    dup = sum(1 for s in sections if s['duplicateOf'])
    out = [f'# 녹취 정리 — {len(sections)}곳' + (f' (중복 의심 {dup}곳)' if dup else ''),
           '형식: [시각]화자: 발언 · 화자 숫자 = 노트별 "참석자 N" · 금액: 금액(시각,…)', '']
    for n, s in enumerate(sections):
        us = s['utterances']
        out.append(f'## {n + 1}. {s["name"]} · 발언 {len(us)} · {s["start"]}~{s["end"]} · {legend(s["speakers"])}')
        if s['meta']:
            out.append('메모: ' + ' / '.join(s['meta']))
        if s['duplicateOf']:
            src = dup_source(sections, n)
            same = f'{src + 1}번 노트' if src is not None else f'"{s["duplicateOf"]}" 노트'
            out.append(f'→ {same}와 같음({s["similarity"]:.0%}) — 붙여넣다 겹친 듯. 원본 확인')
            if src is not None:
                ref = [utter_key(u) for u in sections[src]['utterances']]
                sm = difflib.SequenceMatcher(None, [utter_key(u) for u in us], ref, autojunk=False)
                us = [u for tag, i1, i2, _, _ in sm.get_opcodes() if tag != 'equal' for u in us[i1:i2]]
            if us:
                out.append(f'다른 발언 {len(us)}개:')
        if us:
            amts = [a for a in s['amounts'] if any(a['time'] == u['time'] and a['text'] == u['text'] for u in us)]
            if amts:
                out.append(amount_line(amts))
            out += [f'[{u["time"]}]{short(u["speaker"])}: {u["text"]}' for u in us]
        out.append('')
    return '\n'.join(out)


def no_head(sections):
    """머리글 없이 시각만 되돌아가 나눈 노트 알림 한 줄 (없으면 빈 문자열)."""
    ns = [str(n + 1) for n, s in enumerate(sections) if s['name'].startswith(NO_HEAD)]
    return f'⚠ 머리글 없이 시각이 되돌아가 나눈 노트: {"·".join(ns)}번 — 부동산 이름을 사용자에게 확인하세요.' if ns else ''


def summary(sections, skipped, saved):
    """--md · --json 을 줬을 때 화면에 찍는 요약 (전문은 파일에만)."""
    total = sum(len(s['utterances']) for s in sections)
    out = [f'녹취 정리 — 부동산 {len(sections)}곳 · 발언 {total}개 · 금액 언급 {sum(len(s["amounts"]) for s in sections)}개']
    for n, s in enumerate(sections[:30]):
        line = f'{n + 1}. {s["name"][:30]} — 발언 {len(s["utterances"])} · {s["start"]}~{s["end"]} · 금액 {len(s["amounts"])}'
        if s['duplicateOf']:
            src = dup_source(sections, n)
            same = f'{src + 1}번 노트' if src is not None else f'"{s["duplicateOf"]}" 노트'
            line += f' · ⚠ 중복: {same}와 같음({s["similarity"]:.0%})'
        out.append(line)
    if len(sections) > 30:
        out.append(f'… 외 {len(sections) - 30}곳 (정리본 참고)')
    if skipped:
        out.append('발언이 없어 건너뛴 머리글: ' + ' · '.join(x[:30] for x in skipped))
    if no_head(sections):
        out.append(no_head(sections))
    out += [f'저장: {path} ({kind})' for kind, path in saved]
    out.append('발언 전문 · 금액 시각은 정리본 파일을 읽으세요.' if any(k == '정리본' for k, _ in saved) else '발언 전문은 JSON 파일에 있어요.')
    return '\n'.join(out)


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(1)
    opt = lambda k: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else None
    sections, skipped = split(read(a[0]))
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    if not sections:
        print('발언("참석자 1 00:00" 같은 줄)을 찾지 못했어요. 클로바노트 텍스트 내보내기 형식인지 확인하세요.', file=sys.stderr); sys.exit(2)
    md = digest(sections)
    saved = []
    if opt('--json'):
        with open(opt('--json'), 'w', encoding='utf-8') as f:
            json.dump({'sections': sections, 'skipped': skipped}, f, ensure_ascii=False, indent=1)
        saved.append(('JSON', opt('--json')))
    if opt('--md'):
        with open(opt('--md'), 'w', encoding='utf-8') as f:
            f.write(md)
        saved.append(('정리본', opt('--md')))
    if saved:   # 파일로 저장했으면 화면에는 요약만 — 같은 전문을 두 번 읽지 않게
        print(summary(sections, skipped, saved))
        return
    print(md)
    msg = f'\n부동산 {len(sections)}곳 · 발언 {sum(len(s["utterances"]) for s in sections)}개 · 금액 언급 {sum(len(s["amounts"]) for s in sections)}개'
    dups = [f'{s["name"]} = {s["duplicateOf"]}' for s in sections if s['duplicateOf']]
    if dups:
        msg += '\n중복 의심: ' + ' · '.join(dups)
    if skipped:
        msg += '\n발언이 없어 건너뛴 머리글: ' + ' · '.join(x[:30] for x in skipped)
    if no_head(sections):
        msg += '\n' + no_head(sections)
    print(msg, file=sys.stderr)


if __name__ == '__main__':
    main()
