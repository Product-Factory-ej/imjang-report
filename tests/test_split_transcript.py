"""split_transcript.py 테스트 — 지어낸 가짜 녹취만 쓴다(실제 녹취를 넣지 않는다).

실행: python -m unittest discover -s tests -p "test_split_transcript.py" -v
"""
import json, os, re, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'scripts', 'split_transcript.py')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import split_transcript as st  # noqa: E402

# 가짜 녹취: 부동산 3곳(이름 화자 · h:mm:ss 포함) + 1번 노트를 복사해 붙인 중복 노트
FAKE = """가나다공인중개사무소
2026.01.05 · 3분

참석자 1 00:00
안녕하세요 여기 빌라 전세 얼마쯤 해요?

참석자 2 00:12
네 투룸이면 2억 2천 정도요. 아 예 많이 받아야 2억 3천.

참석자 1 00:40
공시가 126% 하면 더 나오지 않나요?

참석자 2 01:05
그건 1억 6~7천 매매 사례고 지금은 3천만 원 정도 빠졌어요.

라마바부동산
참석자 1 00:03
매매는 얼마예요?

김중개 00:09
1억 9천~2억 사이요.
최근에 2억 2천도 하나 있었고요.

참석자 1 00:31
네

사아자부동산중개법인
참석자 1 0:00:05
여기 오래 하셨어요?

참석자 3 1:02:03
네 한 2억 2천에 나간 게 있어요.

가나다공인중개사무소
참석자 1 00:00
안녕하세요 여기 빌라 전세 얼마쯤 해요?

참석자 2 00:12
네 투룸이면 2억 2천 정도요. 아 예 많이 받아야 2억 3천.

참석자 1 00:40
공시가 126% 하면 더 나오지 않나요?

참석자 2 01:05
그건 1억 6~7천 매매 사례고 지금은 3천만 원 정도 빠졌어요.
"""


def parse_digest(md):
    """정리본을 부동산별로 나눠 (발언 집합, (시각, 금액) 집합, 중복 원본 번호)를 돌려준다."""
    out = []
    for block in re.split(r'^## ', md, flags=re.M)[1:]:
        utt, amt = set(), set()
        for l in block.splitlines():
            m = re.match(r'^\[(\d{1,2}:\d{2}(?::\d{2})?)\]([^:]+): (.*)$', l)
            if m:
                utt.add((m.group(1), m.group(2), m.group(3)))
            if l.startswith('금액: '):
                for a, ts in re.findall(r'\s*([^()]+?)\(([\d:,]+)\)', l[4:]):
                    amt |= {(t, a.strip()) for t in ts.split(',')}
        dup = re.search(r'^→ (\d+)번 노트와 같음', block, re.M)
        out.append((utt, amt, int(dup.group(1)) - 1 if dup else None))
    return out


def run(*args, text=FAKE):
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, '녹취.txt')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(text)
        paths = {k: os.path.join(d, v) for k, v in (('--json', 't.json'), ('--md', 't.md')) if k in args}
        cmd = [sys.executable, SCRIPT, src] + [x for k in args for x in (k, paths[k])]
        p = subprocess.run(cmd, capture_output=True)
        files = {}
        for k, path in paths.items():
            with open(path, encoding='utf-8') as f:
                files[k] = f.read()
        return p.returncode, p.stdout.decode('utf-8'), p.stderr.decode('utf-8'), files


class SplitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sections, cls.skipped = st.split(FAKE)
        cls.md = st.digest(cls.sections)

    def test_headers(self):
        names = [s['name'] for s in self.sections]
        self.assertEqual(names, ['가나다공인중개사무소', '라마바부동산', '사아자부동산중개법인', '가나다공인중개사무소'])
        self.assertEqual(self.sections[0]['meta'], ['2026.01.05 · 3분'])
        self.assertEqual(self.skipped, [])

    def test_hms_time(self):
        s = self.sections[2]
        self.assertEqual((s['start'], s['end']), ('0:00:05', '1:02:03'))
        self.assertEqual(st.secs('1:02:03'), 3723)
        self.assertIn('[1:02:03]3: 네 한 2억 2천에 나간 게 있어요.', self.md)

    def test_named_speaker(self):
        s = self.sections[1]
        self.assertEqual(s['speakers'], ['김중개', '참석자 1'])
        self.assertEqual(s['utterances'][1]['text'], '1억 9천~2억 사이요. 최근에 2억 2천도 하나 있었고요.')
        self.assertIn('[00:09]김중개: 1억 9천~2억 사이요.', self.md)
        self.assertIn('· 화자 1·김중개', self.md)

    def test_short_label(self):
        self.assertEqual(st.short('참석자 12'), '12')
        self.assertEqual(st.short('김중개'), '김중개')
        self.assertEqual(st.legend(['참석자 1', '참석자 2', '참석자 3']), '화자 1~3')
        self.assertEqual(st.legend(['참석자 1', '참석자 3']), '화자 1·3')

    def test_amounts(self):
        got = [(a['time'], a['amount']) for a in self.sections[0]['amounts']]
        self.assertEqual(got, [('00:12', '2억 2천'), ('00:12', '2억 3천'), ('00:40', '126%'),
                               ('01:05', '1억 6~7천'), ('01:05', '3천만 원')])
        self.assertEqual([a['amount'] for a in self.sections[1]['amounts']], ['1억 9천~2억', '2억 2천'])
        self.assertIn('금액: 2억 2천(00:12) 2억 3천(00:12) 126%(00:40) 1억 6~7천(01:05) 3천만 원(01:05)', self.md)

    def test_duplicate(self):
        s = self.sections[3]
        self.assertEqual((s['duplicateOf'], s['similarity']), ('가나다공인중개사무소', 1.0))
        block = self.md.split('## 4. ')[1]
        self.assertIn('→ 1번 노트와 같음(100%)', block)
        self.assertNotIn('[00:', block)          # 전문을 다시 싣지 않는다
        self.assertNotIn('금액:', block)

    def test_duplicate_with_extra(self):
        extra = FAKE + '\n참석자 1 01:30\n이건 나중에 더한 말이에요 5천만 원.\n'
        sections, _ = st.split(extra)
        self.assertIsNotNone(sections[3]['duplicateOf'])
        block = st.digest(sections).split('## 4. ')[1]
        self.assertIn('다른 발언 1개:', block)
        self.assertIn('[01:30]1: 이건 나중에 더한 말이에요 5천만 원.', block)
        self.assertIn('금액: 5천만 원(01:30)', block)
        self.assertNotIn('[00:12]', block)

    def test_digest_keeps_everything(self):
        parsed = parse_digest(self.md)
        self.assertEqual(len(parsed), len(self.sections))
        for i, s in enumerate(self.sections):
            utt, amt, src = parsed[i]
            if s['duplicateOf']:
                self.assertIsNotNone(src)
                have = {(t, x) for t, _, x in utt | parsed[src][0]}
                for u in s['utterances']:
                    self.assertIn((u['time'], u['text']), have)
                amt = amt | parsed[src][1]
            else:
                for u in s['utterances']:   # 말은 고치지 않는다("네", "아 예" 포함)
                    self.assertIn((u['time'], st.short(u['speaker']), u['text']), utt)
            for a in s['amounts']:
                self.assertIn((a['time'], a['amount']), amt)


NO_BLANK = """가나다공인중개사무소
참석자 1 00:00
안녕하세요 전세 얼마예요?

참석자 2 00:08
2억 2천 정도요.
라마바부동산
참석자 1 00:06
매매는 얼마예요?
"""


def brief(sections):
    return [(s['name'], s['meta'], [(u['speaker'], u['time'], u['text']) for u in s['utterances']]) for s in sections]


class TimeResetTest(unittest.TestCase):
    """머리글 앞에 빈 줄이 없어도 시각이 되돌아가면 새 노트."""

    def test_header_without_blank_line(self):
        sections, skipped = st.split(NO_BLANK)
        self.assertEqual(brief(sections), [
            ('가나다공인중개사무소', [], [('참석자 1', '00:00', '안녕하세요 전세 얼마예요?'), ('참석자 2', '00:08', '2억 2천 정도요.')]),
            ('라마바부동산', [], [('참석자 1', '00:06', '매매는 얼마예요?')])])
        self.assertEqual(skipped, [])
        self.assertEqual([a['amount'] for a in sections[0]['amounts']], ['2억 2천'])

    def test_same_as_blank_line_format(self):
        with_blank = NO_BLANK.replace('정도요.\n라마바', '정도요.\n\n라마바')
        self.assertEqual(st.split(with_blank), st.split(NO_BLANK))

    def test_header_with_meta_line(self):
        text = NO_BLANK.replace('라마바부동산\n', '라마바부동산\n2026.01.05 · 2분\n')
        sections, _ = st.split(text)
        self.assertEqual((sections[1]['name'], sections[1]['meta']), ('라마바부동산', ['2026.01.05 · 2분']))
        self.assertEqual(sections[0]['utterances'][-1]['text'], '2억 2천 정도요.')

    def test_reset_without_header(self):
        text = NO_BLANK.replace('라마바부동산\n', '')
        sections, _ = st.split(text)
        self.assertEqual([s['name'] for s in sections], ['가나다공인중개사무소', '(머리글 없음 2)'])
        self.assertEqual(sections[0]['utterances'][-1]['text'], '2억 2천 정도요.')
        self.assertEqual(sections[1]['utterances'][0]['text'], '매매는 얼마예요?')
        code, out, err, _ = run('--md', text=text)
        self.assertEqual(code, 0, err)
        self.assertIn('⚠ 머리글 없이 시각이 되돌아가 나눈 노트: 2번', out)

    def test_sentence_line_not_taken_as_header(self):
        text = NO_BLANK.replace('라마바부동산\n', '그 옆 부동산도 다 그래요.\n')
        sections, _ = st.split(text)
        self.assertEqual(sections[1]['name'], '(머리글 없음 2)')
        self.assertEqual(sections[0]['utterances'][-1]['text'], '2억 2천 정도요. 그 옆 부동산도 다 그래요.')

    def test_first_line_kept_in_utterance(self):
        text = NO_BLANK.replace('2억 2천 정도요.\n', '')   # 앞 발언이 "라마바부동산" 한 줄뿐 → 떼지 않는다
        sections, _ = st.split(text)
        self.assertEqual(sections[0]['utterances'][-1]['text'], '라마바부동산')
        self.assertEqual(sections[1]['name'], '(머리글 없음 2)')

    def test_office_name_inside_utterance_no_reset(self):
        text = NO_BLANK.replace('참석자 1 00:06', '참석자 1 00:15')
        sections, _ = st.split(text)
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]['utterances'][1]['text'], '2억 2천 정도요. 라마바부동산')

    def test_reset_hms(self):
        text = ('가나다공인중개사무소\n참석자 1 0:59:50\n오래 계셨네요\n\n참석자 2 1:00:10\n네 1억 5천이요.\n'
                '라마바부동산\n참석자 1 0:00:03\n여기는요?\n')
        sections, _ = st.split(text)
        self.assertEqual([(s['name'], s['start'], s['end']) for s in sections],
                         [('가나다공인중개사무소', '0:59:50', '1:00:10'), ('라마바부동산', '0:00:03', '0:00:03')])
        self.assertEqual(sections[0]['utterances'][-1]['text'], '네 1억 5천이요.')

    def test_blank_line_format_unchanged(self):
        sections, skipped = st.split(FAKE)
        self.assertEqual([(s['name'], len(s['utterances'])) for s in sections],
                         [('가나다공인중개사무소', 4), ('라마바부동산', 3), ('사아자부동산중개법인', 2), ('가나다공인중개사무소', 4)])
        self.assertEqual(skipped, [])


class CliTest(unittest.TestCase):
    def test_md_prints_summary_only(self):
        code, out, err, files = run('--md', '--json')
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertLessEqual(len(lines), 40)
        self.assertIn('녹취 정리 — 부동산 4곳 · 발언 13개 · 금액 언급 13개', lines[0])
        self.assertIn('4. 가나다공인중개사무소 — 발언 4 · 00:00~01:05 · 금액 5 · ⚠ 중복: 1번 노트와 같음(100%)', out)
        self.assertEqual(sum(1 for l in lines if l.startswith('저장: ')), 2)
        self.assertNotIn('안녕하세요', out)        # 전문은 화면에 다시 찍지 않는다
        self.assertEqual(err, '')
        self.assertIn('[00:00]1: 안녕하세요 여기 빌라 전세 얼마쯤 해요?', files['--md'])

    def test_many_sections_summary_capped(self):
        text = ''.join(f'{i}번부동산\n참석자 1 00:00\n{i}번째 노트 {i}억\n\n' for i in range(1, 46))
        code, out, err, _ = run('--md', text=text)
        self.assertEqual(code, 0, err)
        self.assertLessEqual(len(out.splitlines()), 40)
        self.assertIn('외 15곳', out)

    def test_no_option_prints_digest(self):
        code, out, err, _ = run()
        self.assertEqual(code, 0, err)
        self.assertEqual(out.replace('\r\n', '\n'), st.digest(st.split(FAKE)[0]) + '\n')
        self.assertIn('부동산 4곳 · 발언 13개 · 금액 언급 13개', err)

    def test_json_structure(self):
        code, _, err, files = run('--json')
        self.assertEqual(code, 0, err)
        d = json.loads(files['--json'])
        self.assertEqual(list(d), ['sections', 'skipped'])
        s = d['sections'][0]
        self.assertEqual(list(s), ['name', 'meta', 'utterances', 'start', 'end', 'speakers', 'amounts', 'duplicateOf', 'similarity'])
        self.assertEqual(list(s['utterances'][0]), ['speaker', 'time', 'text'])
        self.assertEqual(list(s['amounts'][0]), ['time', 'speaker', 'amount', 'text'])
        self.assertTrue(files['--json'].startswith('{\n "sections": [\n  {\n   "name": "가나다공인중개사무소"'))

    def test_no_utterances(self):
        code, out, err, _ = run(text='그냥 메모\n발언 없음\n')
        self.assertEqual(code, 2)
        self.assertIn('발언', err)


if __name__ == '__main__':
    unittest.main()
