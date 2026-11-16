"""build_all.py 생성 시각 · extract_data.extract 테스트 — 지어낸 가짜 자료만 쓴다.

실행: python -m unittest discover -s tests -p "test_build_all.py" -v
"""
import base64, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
sys.path.insert(0, SCRIPTS)
import extract_data as ed  # noqa: E402

OLD = '2000-01-01 00:00'
FAKE = {
    'meta': {'kind': '물건추천', 'type': '빌라', 'title': '가짜동 가짜빌라 101호', 'author': '테스트', 'generatedAt': OLD},
    'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000},
    'conclusion': {'c1': ''},
}
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
JPG_URI = 'data:image/jpeg;base64,' + base64.b64encode(b'\xff\xd8fake-jpeg\xff\xd9').decode()
PNG_URI = 'data:image/png;base64,' + base64.b64encode(PNG).decode()


def report_data(html_path):
    with open(html_path, encoding='utf-8') as f:
        html = f.read()
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1).replace('<\\/', '</'))


def fake_html(path, data):
    payload = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f'<html><body><script id="report-data" type="application/json">{payload}</script></body></html>')


class Tmp(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def p(self, *names):
        return os.path.join(self.d, *names)

    def write_json(self, name, obj):
        with open(self.p(name), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return self.p(name)


class TestGeneratedAt(Tmp):
    def build(self, *args):
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'build_all.py')] + list(args) + ['--no-snapshot'], capture_output=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8'))

    def gen(self, html):
        return report_data(html)['meta'].get('generatedAt')

    def test_json_only_keeps_file_as_is(self):
        self.build(self.write_json('data.json', FAKE), '--out', self.p('a.html'))
        self.assertEqual(self.gen(self.p('a.html')), OLD)

    def test_html_and_patch_gets_new_time(self):
        fake_html(self.p('old.html'), FAKE)
        patch = self.write_json('patch.json', {'conclusion': {'c1': '결론'}})
        self.build(self.p('old.html'), '--patch', patch, '--out', self.p('b.html'))
        g = self.gen(self.p('b.html'))
        self.assertNotEqual(g, OLD)
        self.assertRegex(g, r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$')
        self.assertEqual(report_data(self.p('b.html'))['conclusion']['c1'], '결론')

    def test_html_without_patch_gets_new_time(self):
        fake_html(self.p('old.html'), FAKE)
        self.build(self.p('old.html'), '--out', self.p('c.html'))
        self.assertNotEqual(self.gen(self.p('c.html')), OLD)

    def test_json_and_patch_gets_new_time(self):
        patch = self.write_json('patch.json', {'conclusion': {'c1': '결론'}})
        self.build(self.write_json('data.json', FAKE), '--patch', patch, '--out', self.p('d.html'))
        self.assertNotEqual(self.gen(self.p('d.html')), OLD)

    def test_patch_gives_time(self):
        fake_html(self.p('old.html'), FAKE)
        patch = self.write_json('patch.json', {'meta': {'generatedAt': '1999-12-31 23:59'}})
        self.build(self.p('old.html'), '--patch', patch, '--out', self.p('e.html'))
        self.assertEqual(self.gen(self.p('e.html')), '1999-12-31 23:59')

    def test_save_data_has_no_time(self):
        fake_html(self.p('old.html'), FAKE)
        patch = self.write_json('patch.json', {'meta': {'generatedAt': '1999-12-31 23:59'}})
        self.build(self.p('old.html'), '--patch', patch, '--save-data', self.p('saved.json'))
        with open(self.p('saved.json'), encoding='utf-8') as f:
            self.assertNotIn('generatedAt', json.load(f)['meta'])
        self.build(self.write_json('data.json', FAKE), '--save-data', self.p('saved2.json'))
        with open(self.p('saved2.json'), encoding='utf-8') as f:
            self.assertNotIn('generatedAt', json.load(f)['meta'])


class TestExtract(Tmp):
    DATA = {'meta': {'title': '</script> 들어간 제목'},
            'photos': [{'src': JPG_URI, 'caption': '사진'}, {'src': 'img/keep.jpg'}],
            'brokers': [{'name': 'x', 'card': PNG_URI}],
            'extraSections': [{'src': 'field', 'images': [{'src': JPG_URI}]}]}

    def test_no_img_dir(self):
        fake_html(self.p('r.html'), self.DATA)
        data, n = ed.extract(self.p('r.html'))
        self.assertEqual((data, n), (self.DATA, 0))

    def test_unpack_relative(self):
        fake_html(self.p('r.html'), self.DATA)
        img = self.p('out', 'img')
        data, n = ed.extract(self.p('r.html'), img, rel_to=self.p('out'))
        self.assertEqual(n, 3)
        self.assertEqual(data['photos'][0]['src'], os.path.join('img', 'img_001.jpg'))
        self.assertEqual(data['brokers'][0]['card'], os.path.join('img', 'img_002.png'))
        self.assertEqual(data['extraSections'][0]['images'][0]['src'], os.path.join('img', 'img_003.jpg'))
        self.assertEqual(data['photos'][1]['src'], 'img/keep.jpg')
        self.assertEqual(data['extraSections'][0]['src'], 'field')
        with open(os.path.join(img, 'img_002.png'), 'rb') as f:
            self.assertEqual(f.read(), PNG)

    def test_unpack_absolute(self):
        fake_html(self.p('r.html'), self.DATA)
        data, _ = ed.extract(self.p('r.html'), self.p('img'))
        self.assertTrue(os.path.isabs(data['photos'][0]['src']))
        self.assertTrue(os.path.exists(data['photos'][0]['src']))

    def test_no_block(self):
        with open(self.p('x.html'), 'w', encoding='utf-8') as f:
            f.write('<html>그냥 페이지</html>')
        with self.assertRaises(ed.NoReportData):
            ed.extract(self.p('x.html'))
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'extract_data.py'), self.p('x.html'), self.p('d.json')], capture_output=True, env=env)
        self.assertEqual(r.returncode, 2)
        self.assertIn('report-data 블록을 찾지 못했어요', r.stdout.decode('utf-8'))
        self.assertFalse(os.path.exists(self.p('d.json')))

    def test_cli(self):
        fake_html(self.p('r.html'), self.DATA)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'extract_data.py'), self.p('r.html'), self.p('d.json'), '--img-dir', self.p('img')],
                           capture_output=True)
        self.assertEqual(r.returncode, 0)
        out = r.stdout.decode('utf-8')        # PYTHONIOENCODING 없이도 UTF-8로 나온다
        self.assertIn('이미지 3개', out)
        self.assertIn('완료:', out)
        with open(self.p('d.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['photos'][0]['src'], os.path.join('img', 'img_001.jpg'))


if __name__ == '__main__':
    unittest.main()
