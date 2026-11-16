#!/usr/bin/env python3
"""data.json에 바뀐 항목만 적은 patch를 합친다 (임장 후 data.json 전체를 다시 쓰지 않으려고).

사용법:
  python3 merge_data.py base.json patch.json -o merged.json      # 합치기 (-o 없으면 바뀐 곳만 보여 주고 파일은 안 씀)
  python3 merge_data.py --diff base.json new.json -o patch.json  # 두 자료의 차이를 patch로 (검증 · 측정용)

patch 규칙 (JSON Merge Patch(RFC 7386)에 배열 연산 세 개를 더한 것):
- 객체는 깊게 합친다. patch에 없는 키는 base 그대로.
- 값이 null이면 그 키를 지운다. (그래서 null 값 자체를 넣을 수는 없다)
- 그 밖의 값(문자열 · 숫자 · 불리언 · 배열)은 통째로 바꾼다.
- 배열 일부만 바꾸려면 배열 자리에 연산 객체를 쓴다 (키가 모두 $로 시작하는 객체):
    {"$set": {"3": 값}}   3번 원소 바꾸기. 값이 객체면 그 원소에 깊게 합친다 (null 키 지우기 · 안쪽 연산 객체도 그대로 통한다)
    {"$remove": [1, 4]}   1번 · 4번 원소 지우기
    {"$append": [...]}    끝에 붙이기 (붙이는 값은 적힌 그대로 들어간다)
  한 객체에 여러 연산을 같이 쓸 수 있고, 적용 순서는 $set → $remove → $append 로 고정이다.
  $set · $remove의 번호는 모두 **patch 적용 전 원래 배열** 기준이라, 순서를 따질 필요가 없다.
  같은 번호를 $set과 $remove에 함께 쓰면 오류다.
- base에 없는 키에 객체를 주면 빈 객체에, 연산 객체를 주면 빈 배열에 적용한다 (예: 없던 photos에 $append).
- 잘못된 patch(범위 밖 번호, 배열이 아닌 값에 연산 객체, 모르는 $ 연산, $와 일반 키 섞기 등)는
  한국어 오류 한 줄을 내고 종료 코드 2로 끝난다. 이때 출력 파일은 쓰지 않는다.
- 이미지 경로(src · card)는 손대지 않고 그대로 옮긴다. 경로를 patch 폴더 기준으로 맞춰 주는 건 build_all.py가 한다.

--diff는 위 연산만 써서 merge(base, patch) == new 가 되는 patch를 만들고, 실제로 합쳐 같은지 확인한다.
배열은 뒤에 붙기만 했으면 $append, 일부 원소만 바뀌었으면 $set($remove), 아니면 통째로 — 더 짧은 쪽을 고른다.
"""
import argparse, copy, difflib, json, os, sys

OPS = ('$set', '$remove', '$append')
MAX_VAL = 60


class PatchError(Exception):
    """잘못된 patch — 메시지는 한국어 한 줄."""


# ── 합치기 ──
def _join(path, key):
    return f'{path}.{key}' if path else str(key)


def _where(path):
    return path or '(맨 위)'


def is_ops(v):
    """연산 객체인지 — 키가 모두 $로 시작하는 비어 있지 않은 객체. $와 일반 키가 섞이면 오류."""
    if not isinstance(v, dict) or not v:
        return False
    dollar = [k for k in v if isinstance(k, str) and k.startswith('$')]
    if not dollar:
        return False
    if len(dollar) != len(v):
        raise PatchError(f'연산 객체에 일반 키를 섞을 수 없어요: {sorted(v)}')
    return True


def merge(base, patch):
    """base에 patch를 합친 새 값을 돌려준다 (base는 바꾸지 않는다)."""
    if not isinstance(patch, dict) or is_ops(patch):
        raise PatchError('patch 맨 위는 객체({ ... })여야 해요')
    return _merge_value(copy.deepcopy(base), patch, '', missing=False)


def _merge_value(base, patch, path, missing):
    if isinstance(patch, dict):
        try:
            ops = is_ops(patch)
        except PatchError as e:
            raise PatchError(f'{_where(path)}: {e}') from None
        if ops:
            if missing:
                base = []
            if not isinstance(base, list):
                raise PatchError(f'{_where(path)}: 배열이 아닌 값({_kind(base)})에 {"·".join(sorted(patch))} 연산을 썼어요')
            return _apply_ops(base, patch, path)
        return _merge_dict(base if (isinstance(base, dict) and not missing) else {}, patch, path)
    return copy.deepcopy(patch)


def _merge_dict(base, patch, path):
    out = dict(base)
    for k, v in patch.items():
        if v is None:
            out.pop(k, None)          # 없는 키를 지우라고 해도 조용히 넘어간다
        elif k in base:
            out[k] = _merge_value(base[k], v, _join(path, k), missing=False)
        else:
            out[k] = _merge_value(None, v, _join(path, k), missing=True)
    return out


def _index(k, n, path, op):
    s = str(k)
    if isinstance(k, bool) or not s.isdigit():
        raise PatchError(f'{_where(path)}: {op} 번호는 0 이상의 정수여야 해요 ({json.dumps(k, ensure_ascii=False)})')
    i = int(s)
    if i >= n:
        rng = f'0~{n - 1}' if n else '빈 배열'
        raise PatchError(f'{_where(path)}: {op} 번호 {i}가 범위 밖이에요 (원소 {n}개, {rng})')
    return i


def _apply_ops(arr, ops, path):
    for k in ops:
        if k not in OPS:
            raise PatchError(f'{_where(path)}: 모르는 연산 {k} (쓸 수 있는 것: $set · $remove · $append)')
    n = len(arr)
    out = list(arr)
    sets = ops.get('$set', {})
    if not isinstance(sets, dict):
        raise PatchError(f'{_where(path)}: $set은 {{"번호": 값}} 객체여야 해요')
    set_idx = set()
    for k, v in sets.items():
        i = _index(k, n, path, '$set')
        if v is None:
            raise PatchError(f'{_where(path)}: $set의 {i}번 값이 null이에요 — 원소를 지우려면 $remove를 쓰세요')
        out[i] = _merge_value(arr[i], v, f'{path}[{i}]', missing=False)
        set_idx.add(i)
    rem = ops.get('$remove', [])
    if not isinstance(rem, list):
        raise PatchError(f'{_where(path)}: $remove는 번호 배열이어야 해요 (예: [1, 4])')
    rem_idx = {_index(k, n, path, '$remove') for k in rem}
    both = sorted(set_idx & rem_idx)
    if both:
        raise PatchError(f'{_where(path)}: 같은 번호 {both}를 $set과 $remove에 함께 썼어요')
    out = [x for i, x in enumerate(out) if i not in rem_idx]
    app = ops.get('$append', [])
    if not isinstance(app, list):
        raise PatchError(f'{_where(path)}: $append는 배열이어야 해요 (예: [{{...}}])')
    out.extend(copy.deepcopy(app))
    return out


def _kind(v):
    return {dict: '객체', list: '배열', str: '문자열', bool: '불리언', type(None): 'null'}.get(type(v), '숫자')


# ── 같은지 (1과 1.0, 1과 true를 구별) ──
def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return type(a) is type(b) and a == b
    return type(a) is type(b) and a == b


# ── 차이 → patch ──
def _size(v):
    return len(json.dumps(v, ensure_ascii=False, separators=(',', ':')))


def diff(base, new):
    """merge(base, patch)가 new와 같아지는 patch를 만든다. 나타낼 수 없으면 PatchError."""
    if not isinstance(base, dict) or not isinstance(new, dict):
        raise PatchError('두 자료 모두 맨 위가 객체여야 해요')
    patch = _diff_dict(base, new)
    if not same(merge(base, patch), new):
        raise PatchError('patch로 나타낼 수 없는 값이 있어요 (객체 안의 null 값이나 $로 시작하는 키 등)')
    return patch


def _diff_dict(a, b):
    p = {}
    for k in a:
        if k not in b:
            p[k] = None
    for k, v in b.items():
        if k not in a:
            p[k] = copy.deepcopy(v)
        elif not same(a[k], v):
            p[k] = _diff_value(a[k], v)
    return p


def _diff_value(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return _diff_dict(a, b)
    if isinstance(a, list) and isinstance(b, list):
        return _diff_list(a, b)
    return copy.deepcopy(b)


def _ops_from_pairs(a, b, pairs):
    """pairs[j] = b[j]에 대응하는 a의 번호 (None이면 새 원소). 새 원소는 끝에만 있어야 한다."""
    k = 0
    while k < len(pairs) and pairs[k] is not None:
        k += 1
    if any(x is not None for x in pairs[k:]):
        return None
    ops, sets = {}, {}
    for j in range(k):
        i = pairs[j]
        if not same(a[i], b[j]):
            if b[j] is None:
                return None
            sets[str(i)] = _diff_value(a[i], b[j])
    kept = set(pairs[:k])
    rem = [i for i in range(len(a)) if i not in kept]
    if sets:
        ops['$set'] = sets
    if rem:
        ops['$remove'] = rem
    if k < len(b):
        ops['$append'] = copy.deepcopy(b[k:])
    return ops or None


def _diff_list(a, b):
    cands = [copy.deepcopy(b)]
    # 1) 위치 그대로 맞춰 보기 (같은 번호끼리 $set, 남는 것 $remove / $append)
    m = min(len(a), len(b))
    pos = list(range(m)) + [None] * (len(b) - m)
    c = _ops_from_pairs(a, b, pos)
    if c:
        cands.append(c)
    # 2) 같은 원소를 찾아 맞춰 보기 (가운데 원소를 지운 경우)
    ka = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in a]
    kb = [json.dumps(x, ensure_ascii=False, sort_keys=True) for x in b]
    pairs = [None] * len(b)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes():
        if tag in ('equal', 'replace'):
            for d in range(min(i2 - i1, j2 - j1)):
                pairs[j1 + d] = i1 + d
    if pairs != pos:
        c = _ops_from_pairs(a, b, pairs)
        if c:
            cands.append(c)
    return min(cands, key=_size)


# ── 바뀐 곳 요약 ──
def short(v):
    if isinstance(v, str):
        if v.startswith('data:'):
            return '<이미지 data URI>'
        s = v.replace('\r', '').replace('\n', '⏎')
        if len(s) > MAX_VAL:
            s = s[:MAX_VAL] + '…'
        return '"' + s + '"'
    if isinstance(v, list):
        return f'[{len(v)}개]'
    if isinstance(v, dict):
        return f'{{키 {len(v)}개}}'
    return json.dumps(v)


def changes(a, b, path=''):
    """a → b 에서 바뀐 경로를 한 줄씩."""
    out = []
    _changes(a, b, path, out)
    return out


def _changes(a, b, path, out):
    if same(a, b):
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if k not in b:
                out.append(f'{_join(path, k)}: 지움')
        for k, v in b.items():
            p = _join(path, k)
            if k not in a:
                out.append(f'{p}: 0 → {len(v)}개' if isinstance(v, list) else
                           f'{p}: 새로 (키 {len(v)}개)' if isinstance(v, dict) else f'{p}: (없음) → {short(v)}')
            else:
                _changes(a[k], v, p, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                _changes(x, y, f'{path}[{i}]', out)
        else:
            tail = ''
            if len(b) > len(a) and all(same(x, y) for x, y in zip(a, b)):
                tail = f' (뒤에 {len(b) - len(a)}개 추가)'
            out.append(f'{_where(path)}: {len(a)} → {len(b)}개{tail}')
    else:
        out.append(f'{_where(path)}: {short(a)} → {short(b)}')


def clip(lines, limit=40):
    if len(lines) <= limit:
        return lines
    return lines[:limit - 1] + [f'… 외 {len(lines) - limit + 1}곳']


# ── 파일 ──
def load_json(path, what):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except FileNotFoundError:
        raise PatchError(f'{what} 파일이 없어요: {path}') from None
    except json.JSONDecodeError as e:
        raise PatchError(f'{what} JSON을 읽지 못했어요: {path} ({e.lineno}줄 {e.colno}칸 — {e.msg})') from None


def dump_json(data, path):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='data.json + patch 합치기 / 두 자료의 차이를 patch로', add_help=True)
    ap.add_argument('--diff', action='store_true', help='base.json과 new.json의 차이를 patch로 만든다')
    ap.add_argument('base')
    ap.add_argument('other', help='patch.json (합치기) 또는 new.json (--diff)')
    ap.add_argument('-o', '--out', help='결과 파일 (합치기에서 생략하면 바뀐 곳만 보여 준다)')
    ap.add_argument('--max-lines', type=int, default=40, help='바뀐 곳 요약 최대 줄 수 (기본 40)')
    a = ap.parse_args()
    try:
        base = load_json(a.base, 'base')
        if a.diff:
            new = load_json(a.other, '새 자료')
            patch = diff(base, new)
            ps, ns = _size(patch), _size(new)
            print(f'patch: 바뀐 곳 {len(changes(base, new))}곳 · {ps:,}자 (새 자료 {ns:,}자의 {ps / ns * 100:.0f}%, 공백 뺀 기준) · 왕복 확인 같음')
            if a.out:
                dump_json(patch, a.out)
                print(f'완료: {a.out}')
            return
        patch = load_json(a.other, 'patch')
        merged = merge(base, patch)
    except PatchError as e:
        print(f'[오류] {e}', file=sys.stderr)
        sys.exit(2)
    ch = changes(base, merged)
    print(f'바뀐 곳 {len(ch)}곳' + (':' if ch else ' — patch가 아무것도 바꾸지 않아요'))
    for line in clip(ch, a.max_lines):
        print('  ' + line)
    if a.out:
        dump_json(merged, a.out)
        print(f'완료: {a.out}')
    else:
        print('(-o를 주지 않아 파일은 쓰지 않았어요)')


if __name__ == '__main__':
    main()
