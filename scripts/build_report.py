#!/usr/bin/env python3
"""임장보고서 HTML 빌드.

사용법:
  python3 build_report.py data.json output.html [--template path/to/template.html] [--theme 이름] [--no-snapshot]

- 기본 디자인은 토스 스타일 · 파랑이다 (assets/template.html). --theme toss는 옛 명령이 깨지지 않게 받아 두고 안내 한 줄만 낸다.
- --theme 이름: assets/theme-<이름>.css가 있으면 기본 디자인 위에 덧입힌다 (새 디자인을 시험할 때).
- --no-snapshot: 휴대폰 미리보기용 정적 화면을 넣지 않는다 (빠른 확인용).

- data.json 안의 "src" / "card" 값이 로컬 이미지 경로이면 리사이즈(긴 변 1400px) 후 JPEG data URI로 넣는다.
- 결과는 인터넷 없이 열리는 단일 HTML 파일 (폰트만 CDN, 없으면 시스템 산세리프).
"""
import base64, io, json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_TPL = os.path.join(HERE, '..', 'assets', 'template.html')
MAX_SIDE = 1400
IMG_EXT = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.heic', '.heif')
HEIF_EXT = ('.heic', '.heif')  # 아이폰 기본 사진 형식 — 브라우저가 못 보여줘서 반드시 JPEG로 바꿔야 한다


def to_data_uri(path, base_dir):
    p = path if os.path.isabs(path) else os.path.join(base_dir, path)
    if not os.path.exists(p):
        print(f'[경고] 이미지 없음: {path}', file=sys.stderr)
        return None
    is_heif = p.lower().endswith(HEIF_EXT)
    try:
        from PIL import Image, ImageOps
        if is_heif:
            try:
                from pillow_heif import register_heif_opener
                register_heif_opener()
            except ImportError:
                print(f'[경고] HEIC 사진을 바꾸지 못해 뺐어요: {path}\n'
                      f'       pip install pillow-heif --break-system-packages 후 다시 빌드하거나, JPG로 다시 올려 주세요.', file=sys.stderr)
                return None
        im = Image.open(p)
        im = ImageOps.exif_transpose(im)
        if im.mode not in ('RGB', 'L'):
            bg = Image.new('RGB', im.size, 'white')
            bg.paste(im, mask=im.split()[-1] if im.mode in ('RGBA', 'LA') else None)
            im = bg
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=80, optimize=True)
        return 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:  # PIL 없음 또는 변환 실패 → 원본 그대로 (HEIC는 브라우저가 못 보여주니 넣지 않는다)
        if is_heif:
            print(f'[경고] HEIC 사진을 바꾸지 못해 뺐어요 ({e}): {path} — JPG로 다시 올려 주세요.', file=sys.stderr)
            return None
        print(f'[정보] 원본으로 삽입 ({e}): {path}', file=sys.stderr)
        ext = os.path.splitext(p)[1].lower().lstrip('.') or 'png'
        with open(p, 'rb') as f:
            return f'data:image/{"jpeg" if ext == "jpg" else ext};base64,' + base64.b64encode(f.read()).decode()


def embed_images(node, base_dir):
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if k in ('src', 'card') and isinstance(v, str) and not v.startswith('data:') and v.lower().endswith(IMG_EXT):
                uri = to_data_uri(v, base_dir)
                node[k] = uri
            else:
                embed_images(v, base_dir)
    elif isinstance(node, list):
        for x in node:
            embed_images(x, base_dir)


def main():
    for s in (sys.stdout, sys.stderr):      # Windows 콘솔(cp949)에서 한국어가 깨지지 않게
        try:
            s.reconfigure(encoding='utf-8')
        except AttributeError:
            pass
    args = sys.argv[1:]
    if len(args) < 2:
        print(__doc__); sys.exit(1)
    data_path, out_path = args[0], args[1]
    tpl = DEFAULT_TPL
    if '--template' in args:
        tpl = args[args.index('--template') + 1]
    with open(data_path, encoding='utf-8') as f:
        data = json.load(f)
    data.setdefault('meta', {}).setdefault('generatedAt', datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    embed_images(data, os.path.dirname(os.path.abspath(data_path)))
    with open(tpl, encoding='utf-8') as f:
        html = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    adir = os.path.dirname(os.path.abspath(tpl))
    for ph, fn in (('/*__LEAFLET_CSS__*/', 'leaflet.css'), ('/*__LEAFLET_JS__*/', 'leaflet.js')):
        fp = os.path.join(adir, fn)
        if ph in html and os.path.exists(fp):
            txt = open(fp, encoding='utf-8').read()
            if fn.endswith('.css'):  # 레이어 버튼 아이콘을 data URI로 내장
                for img in ('layers-2x.png', 'layers.png'):
                    ip = os.path.join(adir, img)
                    if os.path.exists(ip):
                        txt = txt.replace(f'images/{img}', 'data:image/png;base64,' + base64.b64encode(open(ip, 'rb').read()).decode())
            html = html.replace(ph, txt)
    if '--theme' in args:  # 예: --theme 이름 → assets/theme-<이름>.css를 덧입힌다
        name = args[args.index('--theme') + 1]
        tp = os.path.join(adir, f'theme-{name}.css')
        if os.path.exists(tp):
            html = html.replace('</head>', f'<style id="theme-{name}">' + open(tp, encoding='utf-8').read() + '</style>\n</head>', 1)
        elif name == 'toss':  # 토스 스타일은 이제 기본 디자인 — 옛 명령도 그대로 돌게
            print('토스 스타일이 기본이 됐어요 — 옵션 없이도 같아요')
        else:
            print(f'[경고] 테마 파일 없음: {tp} — 기본 디자인으로 만들어요', file=sys.stderr)
    html = html.replace('/*__DATA__*/', payload)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html)
    if '--no-snapshot' not in args:
        prerender(out_path)
    print(f'완료: {out_path} ({os.path.getsize(out_path)/1024:.0f} KB)')


def prerender(path):
    """스크립트를 못 돌리는 뷰어(아이폰 파일 앱, 메신저 미리보기 등)에서도 내용이 보이도록
    헤드리스 브라우저로 보고서 화면을 한 번 그려 HTML 안에 넣는다. 브라우저가 없으면 건너뛴다."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('[정보] playwright 없음 — 미리보기용 정적 화면을 넣지 못했어요 (브라우저에서는 정상 동작)', file=sys.stderr); return
    import shutil
    exe = next((shutil.which(x) for x in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(x)), None)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=exe, args=['--no-sandbox']) if exe else p.chromium.launch()
            pg = b.new_page()
            pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
            pg.goto('file://' + os.path.abspath(path), wait_until='domcontentloaded')
            snap = pg.evaluate('window.__staticHTML()')
            b.close()
    except Exception as e:
        print(f'[정보] 정적 화면 생성 실패 ({e}) — 브라우저에서는 정상 동작', file=sys.stderr); return
    snap = shrink_images(snap)
    html = open(path, encoding='utf-8').read()
    html = html.replace('<!--APP-->\n<!--/APP-->', '<!--APP-->' + snap + '<!--/APP-->', 1)
    open(path, 'w', encoding='utf-8').write(html)


SNAP_SIDE = 600


def shrink_images(snap):
    """정적 미리보기는 휴대폰 미리보기용이라 사진을 긴 변 600px로 줄여 넣는다.
    (원본 크기 사진은 이미 데이터 쪽에 한 번 들어 있어서, 그대로 두면 파일 크기가 두 배가 된다)"""
    try:
        from PIL import Image
    except ImportError:
        return snap
    import re
    cache = {}

    def small(m):
        uri = m.group(0)
        if uri not in cache:
            try:
                im = Image.open(io.BytesIO(base64.b64decode(uri.split(',', 1)[1])))
                if max(im.size) <= SNAP_SIDE:
                    cache[uri] = uri
                else:
                    im = im.convert('RGB')
                    im.thumbnail((SNAP_SIDE, SNAP_SIDE))
                    buf = io.BytesIO()
                    im.save(buf, 'JPEG', quality=70, optimize=True)
                    cache[uri] = 'data:image/jpeg;base64,' + base64.b64encode(buf.getvalue()).decode()
            except Exception:
                cache[uri] = uri
        return cache[uri]
    return re.sub(r'data:image/[a-z+]+;base64,[A-Za-z0-9+/=]+', small, snap)


if __name__ == '__main__':
    main()
