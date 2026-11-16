#!/usr/bin/env python3
"""이전에 만든 임장보고서 HTML에서 data.json을 꺼낸다 (물건추천 → 임장보고서 갱신, 재분석용).

사용법:
  python3 extract_data.py report.html data.json [--img-dir img]

--img-dir를 주면 data URI 이미지를 파일로 풀어 경로로 바꾼다 (다시 빌드할 때 용량이 두 번 커지지 않게).
"""
# 다른 스크립트에서는 extract(html_path, img_dir, rel_to)를 불러 쓴다 (build_all.py).
# 이 docstring은 사용법 안내로 그대로 출력되니 고치지 않는다.
import base64, json, os, re, sys


class NoReportData(ValueError):
    """HTML 안에 report-data 블록이 없다 — 이 스킬로 만든 보고서가 아니다."""


def extract(html_path, img_dir=None, rel_to=None):
    """보고서 HTML 안의 자료를 꺼내 (자료, 푼 이미지 수)를 돌려준다.

    img_dir를 주면 src · card의 data URI 이미지를 img_dir/img_001.<확장자> … 파일로 풀고 경로로 바꾼다.
    경로는 rel_to 폴더 기준 상대 경로, rel_to가 없으면 절대 경로.
    자료 블록이 없으면 NoReportData.
    """
    with open(html_path, encoding='utf-8') as f:
        html = f.read()
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        raise NoReportData('report-data 블록을 찾지 못했어요. 이 스킬로 만든 보고서가 맞는지 확인하세요.')
    data = json.loads(m.group(1).replace('<\\/', '</'))
    if not img_dir:
        return data, 0
    os.makedirs(img_dir, exist_ok=True)
    n = [0]

    def walk(node):
        if isinstance(node, dict):
            for k, v in list(node.items()):
                if k in ('src', 'card') and isinstance(v, str) and v.startswith('data:image/'):
                    ext = v.split(';')[0].split('/')[1].replace('jpeg', 'jpg')
                    n[0] += 1
                    fn = os.path.join(img_dir, f'img_{n[0]:03d}.{ext}')
                    with open(fn, 'wb') as f:
                        f.write(base64.b64decode(v.split(',', 1)[1]))
                    node[k] = os.path.relpath(fn, rel_to) if rel_to else os.path.abspath(fn)
                else:
                    walk(v)
        elif isinstance(node, list):
            for x in node:
                walk(x)
    walk(data)
    return data, n[0]


def main():
    for s in (sys.stdout, sys.stderr):      # Windows 콘솔(cp949)에서 한국어가 깨지지 않게
        try:
            s.reconfigure(encoding='utf-8')
        except AttributeError:
            pass
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    src, out = a[0], a[1]
    img_dir = a[a.index('--img-dir') + 1] if '--img-dir' in a else None
    try:
        data, n = extract(src, img_dir, rel_to=os.path.dirname(os.path.abspath(out)))
    except NoReportData as e:
        print(e); sys.exit(2)
    if img_dir:
        print(f'이미지 {n}개 → {img_dir}')
    json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'완료: {out}')


if __name__ == '__main__':
    main()
