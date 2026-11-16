"""토스 스타일 기본 디자인 · --theme 옵션 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_theme.py" -v
"""
import json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD = os.path.join(ROOT, 'scripts', 'build_report.py')
FAKE = {
    'meta': {'kind': '물건추천', 'type': '빌라', 'title': '가짜동 가짜빌라 101호', 'author': '테스트'},
    'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000},
    'conclusion': {'c1': ''},
}
NOTE = '토스 스타일이 기본이 됐어요 — 옵션 없이도 같아요'


def drop_time(html):
    """생성 시각(meta.generatedAt)만 빼고 비교한다."""
    return re.sub(r'"generatedAt": "[^"]*"', '"generatedAt": ""', html)


class TestTheme(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, 'data.json')
        with open(self.data, 'w', encoding='utf-8') as f:
            json.dump(FAKE, f, ensure_ascii=False)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def build(self, name, *opts):
        out = os.path.join(self.d, name)
        env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
        r = subprocess.run([sys.executable, BUILD, self.data, out, '--no-snapshot'] + list(opts), capture_output=True, env=env)
        with open(out, encoding='utf-8') as f:
            return r, f.read()

    def test_default_is_toss_without_theme_layer(self):
        r, html = self.build('a.html')
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8'))
        self.assertNotIn('--teal', html)          # 옛 청록 변수 이름이 남지 않았다
        self.assertNotIn('id="theme-', html)      # 덧입힌 테마 블록 없음 — 토스 스타일이 기본 스타일 자체
        self.assertIn('--brand:#3182f6', html)

    def test_theme_toss_is_accepted_with_one_note(self):
        r0, base = self.build('base.html')
        r, html = self.build('toss.html', '--theme', 'toss')
        out, err = r.stdout.decode('utf-8'), r.stderr.decode('utf-8')
        self.assertEqual(r.returncode, 0, err)
        self.assertEqual(err.strip(), '')                     # 오류 · 경고 없음
        self.assertEqual(out.count(NOTE), 1)                  # 안내 한 줄
        self.assertEqual([l for l in out.splitlines() if l.strip() and not l.startswith('완료:')], [NOTE])
        self.assertEqual(drop_time(html), drop_time(base))     # 옵션 없는 결과와 같은 HTML


if __name__ == '__main__':
    unittest.main()
