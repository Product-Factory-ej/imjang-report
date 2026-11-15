#!/usr/bin/env python3
"""클로바노트 녹취 텍스트(부동산 여러 곳을 이어 붙인 것)를 부동산별로 나누고, 발언 시각 · 금액 언급을 정리한다.

사용법:
  python3 split_transcript.py 녹취.txt [--json transcript.json] [--md transcript.md]

입력 형식 (클로바노트 '텍스트 내보내기'를 이어 붙인 것):
  서울부동산공인중개사무소        ← 머리글 = 노트 제목(부동산 이름). 아래에 날짜 · 길이 줄이 있어도 된다
  참석자 1 00:00                  ← 말한 사람 + 시각
  네 몇 평이에요?
                                   ← 빈 줄로 발언 구분
  참석자 2 00:08
  화곡동 340-13번지
  성원부동산공인중개사무소        ← 다음 부동산
  참석자 1 00:06
  ...

- 머리글은 발언 묶음 앞에 따로 있는 줄이다. 부동산 · 공인중개 · 사무소 같은 말이 있거나, 다음 발언 시각이 00:00 근처로
  돌아가면 새 노트로 본다.
- 참석자 번호는 노트마다 새로 매겨져서 같은 사람도 번호가 다르다. 누가 중개사인지는 Claude가 내용으로 판단한다.
- 같은 내용이 두 번 붙은 노트(복사 실수)는 duplicateOf로 표시한다(발언 90% 이상 같으면).
- 금액 · 비율 언급("2억 2천", "1억 6~7천", "126%")을 시각과 함께 뽑는다. 받아쓰기 숫자는 틀리는 일이 많아서
  (예: "2002억 초반" → 2억 초반, "1억 850" → 1억 8,500) 고치지 않고 원문 그대로 둔다. Claude가 앞뒤 문맥으로 읽는다.

출력: 화면에는 부동산별 요약(발언 수 · 길이 · 금액 언급)과 [mm:ss]를 붙인 전문.
--json 은 보고서 작성용 구조, --md 는 화면 출력과 같은 정리본을 파일로 저장한다.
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


def split(text):
    sections, skipped = [], []

    def last_time():
        s = sections[-1] if sections else None
        return secs(s['utterances'][-1]['time']) if s and s['utterances'] else None

    def new_section(lines):
        sections.append({'name': lines[0], 'meta': lines[1:], 'utterances': []})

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
                cur = {'speaker': re.sub(r'\s+', ' ', m.group(1)), 'time': m.group(2), 'text': ''}
                sections[-1]['utterances'].append(cur)
            elif cur is not None:
                cur['text'] = (cur['text'] + ' ' + l).strip()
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


def digest(sections):
    dup = sum(1 for s in sections if s['duplicateOf'])
    out = [f'# 녹취 정리 — {len(sections)}곳' + (f' (중복 의심 {dup}곳)' if dup else ''), '']
    for n, s in enumerate(sections, 1):
        head = f'## {n}. {s["name"]}  (발언 {len(s["utterances"])}개 · {s["start"]}~{s["end"]} · {", ".join(s["speakers"])})'
        out.append(head)
        if s['meta']:
            out.append('메모: ' + ' / '.join(s['meta']))
        if s['duplicateOf']:
            out += [f'⚠ "{s["duplicateOf"]}" 노트와 내용이 같아요 (일치율 {s["similarity"]:.0%}) — 녹취를 붙여넣다 겹친 것 같아요. 원본을 다시 확인하세요.', '']
            continue
        if s['amounts']:
            out.append('금액 · 비율 언급:')
            out += [f'  [{a["time"]}] {a["speaker"]}: {a["amount"]}  ← "{a["text"][:70]}{"…" if len(a["text"]) > 70 else ""}"' for a in s['amounts']]
        out.append('전문:')
        out += [f'  [{u["time"]}] {u["speaker"]}: {u["text"]}' for u in s['utterances']]
        out.append('')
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
    if opt('--json'):
        with open(opt('--json'), 'w', encoding='utf-8') as f:
            json.dump({'sections': sections, 'skipped': skipped}, f, ensure_ascii=False, indent=1)
    if opt('--md'):
        with open(opt('--md'), 'w', encoding='utf-8') as f:
            f.write(md)
    print(md)
    msg = f'\n부동산 {len(sections)}곳 · 발언 {sum(len(s["utterances"]) for s in sections)}개 · 금액 언급 {sum(len(s["amounts"]) for s in sections)}개'
    dups = [f'{s["name"]} = {s["duplicateOf"]}' for s in sections if s['duplicateOf']]
    if dups:
        msg += '\n중복 의심: ' + ' · '.join(dups)
    if skipped:
        msg += '\n발언이 없어 건너뛴 머리글: ' + ' · '.join(x[:30] for x in skipped)
    print(msg, file=sys.stderr)


if __name__ == '__main__':
    main()
