"""merge_data.py 테스트 — 지어낸 가짜 자료만 쓴다(실제 사건 자료를 넣지 않는다).

실행: python -m unittest discover -s tests -p "test_merge_data.py" -v
"""
import copy, json, os, random, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'scripts', 'merge_data.py')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import merge_data as md  # noqa: E402

BASE = {
    'meta': {'kind': '물건추천', 'type': '빌라', 'title': '가짜동 가짜빌라 101호', 'author': '테스트'},
    'auction': {'caseNo': '2099타경1', 'appraisal': 100000000, 'minPrice': 70000000,
                'rounds': [{'round': 1, 'price': 100000000, 'result': '유찰'}, {'round': 2, 'price': 70000000, 'result': '진행'}]},
    'market': {'stats': [{'label': 'a', 'value': '1억'}, {'label': 'b', 'value': '2억'}, {'label': 'c', 'value': '3억'}, {'label': 'd', 'value': '4억'}],
               'tables': [{'title': '전세', 'cols': ['층', '보증금'], 'rows': [['1', '1억'], ['2', '1.1억'], ['3', '1.2억']]}]},
    'calc': {'defaults': {'ltv': 0.8}, 'cases': [{'label': '최저가', 'bid': 70000000}]},
    'conclusion': {'pros': ['역 가까움'], 'c1': ''},
    'appraisal': {'images': [{'src': 'img/a1.jpg', 'caption': '외관'}]},
}


def mg(patch, base=None):
    return md.merge(BASE if base is None else base, patch)


class TestMerge(unittest.TestCase):
    def test_deep_merge_keeps_other_keys(self):
        out = mg({'meta': {'kind': '임장보고서'}})
        self.assertEqual(out['meta']['kind'], '임장보고서')
        self.assertEqual(out['meta']['title'], BASE['meta']['title'])
        self.assertEqual(out['auction'], BASE['auction'])

    def test_base_not_mutated(self):
        before = copy.deepcopy(BASE)
        mg({'meta': {'kind': 'x'}, 'market': {'stats': {'$set': {'0': {'value': 'y'}}, '$append': [{}]}}})
        self.assertEqual(BASE, before)

    def test_null_deletes_key(self):
        out = mg({'meta': {'author': None}, 'calc': None, 'nothing': None})
        self.assertNotIn('author', out['meta'])
        self.assertNotIn('calc', out)
        self.assertNotIn('nothing', out)

    def test_scalar_and_array_replace_whole(self):
        out = mg({'auction': {'minPrice': 56000000, 'rounds': [{'round': 3}]}, 'conclusion': {'pros': []}})
        self.assertEqual(out['auction']['minPrice'], 56000000)
        self.assertEqual(out['auction']['rounds'], [{'round': 3}])
        self.assertEqual(out['conclusion']['pros'], [])

    def test_new_key_dict(self):
        out = mg({'mgmt': {'answers': {'unpaid': '없음', 'fee': None}}})
        self.assertEqual(out['mgmt'], {'answers': {'unpaid': '없음'}})

    def test_append(self):
        out = mg({'conclusion': {'pros': {'$append': ['주차 여유', '신축']}}})
        self.assertEqual(out['conclusion']['pros'], ['역 가까움', '주차 여유', '신축'])

    def test_append_to_missing_key(self):
        out = mg({'photos': {'$append': [{'src': 'p.jpg'}]}})
        self.assertEqual(out['photos'], [{'src': 'p.jpg'}])

    def test_append_values_are_literal(self):
        out = mg({'photos': {'$append': [{'src': 'p.jpg', 'memo': None}]}})
        self.assertEqual(out['photos'], [{'src': 'p.jpg', 'memo': None}])

    def test_set_deep_merges_object(self):
        out = mg({'market': {'stats': {'$set': {'3': {'value': '4.5억'}}}}})
        self.assertEqual(out['market']['stats'][3], {'label': 'd', 'value': '4.5억'})
        self.assertEqual(out['market']['stats'][:3], BASE['market']['stats'][:3])

    def test_set_scalar_and_nested_ops(self):
        out = mg({'market': {'tables': {'$set': {'0': {'rows': {'$set': {'1': ['2', '1.15억']}, '$append': [['4', '1.3억']]}}}}}})
        self.assertEqual(out['market']['tables'][0]['rows'], [['1', '1억'], ['2', '1.15억'], ['3', '1.2억'], ['4', '1.3억']])
        out = mg({'conclusion': {'pros': {'$set': {'0': '역 3분'}}}})
        self.assertEqual(out['conclusion']['pros'], ['역 3분'])

    def test_set_null_key_inside_element(self):
        out = mg({'market': {'stats': {'$set': {'0': {'label': None}}}}})
        self.assertEqual(out['market']['stats'][0], {'value': '1억'})

    def test_remove(self):
        out = mg({'market': {'stats': {'$remove': [1, 3]}}})
        self.assertEqual([s['label'] for s in out['market']['stats']], ['a', 'c'])

    def test_order_set_remove_append_use_original_indexes(self):
        # $set 3번 · $remove 0, 1번 · $append — 번호는 모두 원래 배열 기준
        out = mg({'market': {'stats': {'$append': [{'label': 'e'}], '$remove': [0, 1], '$set': {'3': {'value': 'X'}}}}})
        self.assertEqual(out['market']['stats'], [{'label': 'c', 'value': '3억'}, {'label': 'd', 'value': 'X'}, {'label': 'e'}])


class TestErrors(unittest.TestCase):
    def bad(self, patch, *words):
        with self.assertRaises(md.PatchError) as cm:
            mg(patch)
        msg = str(cm.exception)
        self.assertNotIn('\n', msg)
        for w in words:
            self.assertIn(w, msg)

    def test_index_out_of_range(self):
        self.bad({'market': {'stats': {'$set': {'4': 'x'}}}}, 'market.stats', '범위 밖', '4')
        self.bad({'market': {'stats': {'$remove': [9]}}}, '범위 밖')
        self.bad({'photos': {'$set': {'0': 'x'}}}, '빈 배열')

    def test_bad_index(self):
        self.bad({'market': {'stats': {'$set': {'-1': 'x'}}}}, '정수')
        self.bad({'market': {'stats': {'$remove': ['a']}}}, '정수')
        self.bad({'market': {'stats': {'$remove': [True]}}}, '정수')

    def test_ops_on_non_array(self):
        self.bad({'meta': {'$append': ['x']}}, 'meta', '배열이 아닌')
        self.bad({'meta': {'title': {'$set': {'0': 'x'}}}}, 'meta.title', '배열이 아닌')

    def test_unknown_op(self):
        self.bad({'market': {'stats': {'$insert': [1]}}}, '모르는 연산', '$insert')

    def test_mixed_keys(self):
        self.bad({'market': {'stats': {'$append': [], 'label': 'x'}}}, '섞을 수 없어요')

    def test_wrong_shapes(self):
        self.bad({'market': {'stats': {'$append': {'a': 1}}}}, '$append')
        self.bad({'market': {'stats': {'$set': [1]}}}, '$set')
        self.bad({'market': {'stats': {'$remove': 1}}}, '$remove')
        self.bad({'market': {'stats': {'$set': {'0': None}}}}, '$remove')
        self.bad({'market': {'stats': {'$set': {'1': {'value': 'x'}}, '$remove': [1]}}}, '함께')

    def test_top_level_must_be_object(self):
        with self.assertRaises(md.PatchError):
            md.merge(BASE, [1, 2])


class TestSummary(unittest.TestCase):
    def test_paths_and_counts(self):
        out = mg({'brokers': [{}, {}, {}], 'market': {'stats': {'$set': {'3': {'value': '5억'}}}}, 'meta': {'author': None}})
        ch = md.changes(BASE, out)
        self.assertIn('brokers: 0 → 3개', ch)
        self.assertIn('market.stats[3].value: "4억" → "5억"', ch)
        self.assertIn('meta.author: 지움', ch)

    def test_long_and_data_uri_values_are_short(self):
        uri = 'data:image/jpeg;base64,' + 'A' * 5000
        out = mg({'appraisal': {'images': {'$set': {'0': {'src': uri}}}}, 'conclusion': {'c1': '가' * 500}})
        ch = md.changes(BASE, out)
        self.assertTrue(all(len(l) < 160 for l in ch), ch)
        self.assertFalse(any('AAAA' in l for l in ch))
        self.assertTrue(any('<이미지 data URI>' in l for l in ch))

    def test_clip(self):
        lines = [str(i) for i in range(100)]
        c = md.clip(lines, 40)
        self.assertEqual(len(c), 40)
        self.assertEqual(c[-1], '… 외 61곳')
        self.assertEqual(md.clip(lines[:5], 40), lines[:5])


def random_edit(rng, node, depth=0):
    """가짜 자료를 무작위로 바꾼다 (값 바꾸기 · 키 추가/삭제 · 배열 원소 바꾸기/지우기/붙이기/통째 교체)."""
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            r = rng.random()
            if r < 0.08:
                continue                                   # 키 삭제
            out[k] = random_edit(rng, v, depth + 1) if r < 0.6 else copy.deepcopy(v)
        if rng.random() < 0.2:
            out[f'새키{rng.randint(0, 99)}'] = rng.choice(['문자', 3, 2.5, True, [1, 2], {'x': '1'}])
        return out
    if isinstance(node, list):
        out = [random_edit(rng, x, depth + 1) if rng.random() < 0.3 else copy.deepcopy(x) for x in node]
        r = rng.random()
        if r < 0.2 and out:
            del out[rng.randrange(len(out))]
        elif r < 0.4:
            out += [{'label': f'추가{rng.randint(0, 9)}'}] * rng.randint(1, 3)
        elif r < 0.45:
            out = ['통째로', 1]
        return out
    if isinstance(node, str):
        return rng.choice([node, node + ' 수정', '', '다른 값'])
    if isinstance(node, bool):
        return not node
    if isinstance(node, (int, float)):
        return rng.choice([node, node + 1, float(node) / 2, '숫자→문자'])
    return node


class TestDiff(unittest.TestCase):
    def roundtrip(self, a, b):
        p = md.diff(a, b)
        self.assertTrue(md.same(md.merge(a, p), b), (p, b))
        return p

    def test_identical(self):
        self.assertEqual(md.diff(BASE, copy.deepcopy(BASE)), {})

    def test_append_is_used(self):
        b = copy.deepcopy(BASE)
        b['market']['stats'] += [{'label': 'e', 'value': '5억'}]
        p = self.roundtrip(BASE, b)
        self.assertEqual(p, {'market': {'stats': {'$append': [{'label': 'e', 'value': '5억'}]}}})

    def test_set_is_used(self):
        b = copy.deepcopy(BASE)
        b['market']['stats'][2]['value'] = '3.3억'
        p = self.roundtrip(BASE, b)
        self.assertEqual(p, {'market': {'stats': {'$set': {'2': {'value': '3.3억'}}}}})

    def test_remove_in_middle(self):
        b = copy.deepcopy(BASE)
        del b['market']['stats'][1]
        p = self.roundtrip(BASE, b)
        self.assertEqual(p, {'market': {'stats': {'$remove': [1]}}})

    def test_whole_replace_when_smaller(self):
        b = copy.deepcopy(BASE)
        b['conclusion']['pros'] = ['완전히 다른 것']
        p = self.roundtrip(BASE, b)
        self.assertEqual(p, {'conclusion': {'pros': ['완전히 다른 것']}})

    def test_key_delete_and_type_change(self):
        b = copy.deepcopy(BASE)
        del b['calc']
        b['auction']['appraisal'] = 100000000.0        # int → float도 다른 값
        b['meta']['type'] = 1
        self.roundtrip(BASE, b)

    def test_null_value_cannot_be_expressed(self):
        b = copy.deepcopy(BASE)
        b['meta']['author'] = None
        with self.assertRaises(md.PatchError):
            md.diff(BASE, b)

    def test_random_roundtrip(self):
        rng = random.Random(20261116)
        smaller = 0
        for _ in range(300):
            b = random_edit(rng, BASE)
            if not isinstance(b, dict):
                continue
            p = self.roundtrip(BASE, b)
            smaller += md._size(p) <= md._size(b)
        self.assertGreater(smaller, 250)        # 거의 늘 patch가 새 자료보다 작다


class TestCli(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, name, obj):
        p = os.path.join(self.d, name)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False)
        return p

    def run_cli(self, *args):
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        r = subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True, env=env)
        return r.returncode, r.stdout.decode('utf-8'), r.stderr.decode('utf-8')

    def test_merge_and_diff_cli(self):
        base = self.write('base.json', BASE)
        new = copy.deepcopy(BASE)
        new['brokers'] = [{'name': f'부동산{i}'} for i in range(8)]
        new['market']['stats'][3]['value'] = '4.4억'
        newp = self.write('new.json', new)
        patch = os.path.join(self.d, 'patch.json')
        code, out, err = self.run_cli('--diff', base, newp, '-o', patch)
        self.assertEqual(code, 0, err)
        self.assertIn('왕복 확인 같음', out)
        merged = os.path.join(self.d, 'merged.json')
        code, out, err = self.run_cli(base, patch, '-o', merged)
        self.assertEqual(code, 0, err)
        self.assertIn('brokers: 0 → 8개', out)
        self.assertIn('market.stats[3].value: "4억" → "4.4억"', out)
        with open(merged, encoding='utf-8') as f:
            self.assertTrue(md.same(json.load(f), new))

    def test_bad_patch_writes_nothing(self):
        base = self.write('base.json', BASE)
        patch = self.write('patch.json', {'market': {'stats': {'$set': {'7': {}}}}})
        out = os.path.join(self.d, 'merged.json')
        code, stdout, err = self.run_cli(base, patch, '-o', out)
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn('범위 밖', err)
        self.assertFalse(os.path.exists(out))

    def test_broken_json(self):
        base = self.write('base.json', BASE)
        p = os.path.join(self.d, 'patch.json')
        with open(p, 'w', encoding='utf-8') as f:
            f.write('{"meta": {"kind": "임장보고서",}}')
        code, _, err = self.run_cli(base, p, '-o', os.path.join(self.d, 'm.json'))
        self.assertEqual(code, 2)
        self.assertIn('JSON을 읽지 못했어요', err)

    def test_summary_limit(self):
        base = self.write('base.json', {'a': {}})
        patch = self.write('patch.json', {'a': {f'k{i}': i for i in range(100)}})
        code, out, _ = self.run_cli(base, patch)
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertLessEqual(len(lines), 42)
        self.assertIn('… 외 61곳', out)


class TestBuildAllImages(unittest.TestCase):
    """build_all.py: patch 안 사진 경로는 patch 폴더 기준, 자료 안 경로는 자료 폴더 기준."""

    def test_patch_image_relative_to_patch_dir(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('PIL 없음')
        import re, shutil
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, 'data', 'img'))
            os.makedirs(os.path.join(d, 'patch', 'photos'))
            Image.new('RGB', (40, 30), 'red').save(os.path.join(d, 'data', 'img', 'a1.jpg'))
            Image.new('RGB', (40, 30), 'blue').save(os.path.join(d, 'patch', 'photos', 'p.jpg'))
            data = os.path.join(d, 'data', 'data.json')
            with open(data, 'w', encoding='utf-8') as f:
                json.dump(BASE, f, ensure_ascii=False)
            patch = os.path.join(d, 'patch', 'patch.json')
            with open(patch, 'w', encoding='utf-8') as f:
                json.dump({'meta': {'kind': '임장보고서'}, 'photos': {'$append': [{'src': 'photos/p.jpg', 'caption': '가짜'}]}}, f, ensure_ascii=False)
            out, saved = os.path.join(d, 'out.html'), os.path.join(d, 'merged.json')
            env = dict(os.environ, PYTHONIOENCODING='utf-8')
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_all.py'), data, '--patch', patch,
                                '--out', out, '--no-snapshot', '--save-data', saved], capture_output=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr.decode('utf-8'))
            with open(out, encoding='utf-8') as f:
                html = f.read()
            got = json.loads(re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S).group(1).replace('<\\/', '</'))
            self.assertTrue(got['photos'][0]['src'].startswith('data:image/'))
            self.assertTrue(got['appraisal']['images'][0]['src'].startswith('data:image/'))
            with open(saved, encoding='utf-8') as f:
                s = json.load(f)
            self.assertEqual(s['photos'][0]['src'], 'patch/photos/p.jpg')     # 남긴 자료는 그 파일 폴더 기준
            self.assertEqual(s['appraisal']['images'][0]['src'], 'data/img/a1.jpg')
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
