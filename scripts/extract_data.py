#!/usr/bin/env python3
"""이전에 만든 임장보고서 HTML에서 data.json을 꺼낸다 (물건추천 → 임장보고서 갱신, 재분석용).

사용법:
  python3 extract_data.py report.html data.json [--img-dir img]

--img-dir를 주면 data URI 이미지를 파일로 풀어 경로로 바꾼다 (다시 빌드할 때 용량이 두 번 커지지 않게).
"""
import base64, json, os, re, sys


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit(1)
    src, out = a[0], a[1]
    img_dir = a[a.index('--img-dir') + 1] if '--img-dir' in a else None
    html = open(src, encoding='utf-8').read()
    m = re.search(r'<script id="report-data" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        print('report-data 블록을 찾지 못했어요. 이 스킬로 만든 보고서가 맞는지 확인하세요.'); sys.exit(2)
    data = json.loads(m.group(1).replace('<\\/', '</'))
    if img_dir:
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
                        node[k] = os.path.relpath(fn, os.path.dirname(os.path.abspath(out)))
                    else:
                        walk(v)
            elif isinstance(node, list):
                for x in node:
                    walk(x)
        walk(data)
        print(f'이미지 {n[0]}개 → {img_dir}')
    json.dump(data, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print(f'완료: {out}')


if __name__ == '__main__':
    main()
