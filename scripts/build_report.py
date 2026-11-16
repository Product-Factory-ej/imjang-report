#!/usr/bin/env python3
"""임장보고서 HTML 빌드.

사용법:
  python3 build_report.py data.json output.html [--template path/to/template.html] [--theme 이름] [--no-snapshot] [--map-provider vworld|naver|google]

- 기본 디자인은 토스 스타일 · 파랑이다 (assets/template.html). --theme toss는 옛 명령이 깨지지 않게 받아 두고 안내 한 줄만 낸다.
- --theme 이름: assets/theme-<이름>.css가 있으면 기본 디자인 위에 덧입힌다 (새 디자인을 시험할 때).
- --no-snapshot: 휴대폰 미리보기용 정적 화면을 넣지 않는다 (빠른 확인용). 카드 지도 겹침 검사도 이때 하므로 함께 빠진다.
- 지도 배경: 환경변수 VWORLD_KEY(브이월드) 또는 NAVER_MAP_CLIENT_ID · NAVER_MAP_CLIENT_SECRET(네이버)이 있으면
  지도마다 그림을 받아 넣는다 (basemap.py). 없거나 실패하면 그림 없이 — 보고서 화면이 브라우저에서 브이월드 타일을 바로 불러온다. 빌드는 실패하지 않는다.
  --map-provider로 제공자를 고를 수 있다 (google이면 그림을 받지 않는다).

- data.json 안의 "src" / "card" 값이 로컬 이미지 경로이면 리사이즈(긴 변 1400px) 후 JPEG data URI로 넣는다.
- 결과는 인터넷 없이 열리는 단일 HTML 파일 (폰트만 CDN, 없으면 시스템 산세리프).
"""
import base64, io, json, os, sys, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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


def raw_uri(path, base_dir):
    """지도 배경 그림은 줄이거나 다시 압축하지 않고 그대로 넣는다 (핀 위치가 그림 크기에 맞춰져 있다)."""
    p = path if os.path.isabs(path) else os.path.join(base_dir, path)
    if not os.path.exists(p):
        print(f'[경고] 지도 그림 없음: {path}', file=sys.stderr)
        return None
    with open(p, 'rb') as f:
        b = f.read()
    mime = 'image/png' if b[:4] == b'\x89PNG' else 'image/jpeg'
    return f'data:{mime};base64,' + base64.b64encode(b).decode()


def embed_images(node, base_dir):
    if isinstance(node, dict):
        if ('zoom' in node and 'center' in node and 'w' in node and 'h' in node
                and isinstance(node.get('src'), str) and not node['src'].startswith('data:')):
            node['src'] = raw_uri(node['src'], base_dir)       # 지도 배경 그림 (map.bg · region.age · region.zones) — 지도 객체(map)는 w · h가 없다
            return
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
    force = args[args.index('--map-provider') + 1] if '--map-provider' in args else None
    html_of = lambda d: make_html(d, tpl, args)
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(html_of(data))
    map_line = fill_maps(out_path, data, html_of, force)
    age_line = fill_age(out_path, data, html_of, force)
    zone_line = fill_zones(out_path, data, html_of, force)
    if '--no-snapshot' not in args:
        prerender(out_path)
    if map_line:
        print(map_line)
    if age_line:
        print(age_line)
    if zone_line:
        print(zone_line)
    print(f'완료: {out_path} ({os.path.getsize(out_path)/1024:.0f} KB)')


THEME_NOTE = [False]     # 지도 그림을 넣으며 HTML을 두 번 만들 때 테마 안내가 두 번 나오지 않게


def make_html(data, tpl, args):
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
        elif THEME_NOTE[0]:
            pass
        elif name == 'toss':  # 토스 스타일은 이제 기본 디자인 — 옛 명령도 그대로 돌게
            print('토스 스타일이 기본이 됐어요 — 옵션 없이도 같아요')
        else:
            print(f'[경고] 테마 파일 없음: {tp} — 기본 디자인으로 만들어요', file=sys.stderr)
        THEME_NOTE[0] = True
    return html.replace('/*__DATA__*/', payload)


def has_lat(data):
    A = data.get('auction') or {}
    return bool(A.get('lat')) or any(((u or {}).get('auction') or {}).get('lat') for u in data.get('units') or [])


def has_bg(data):
    return any(isinstance(((data.get(k) or {}).get('map') or {}).get('bg'), dict) for k in ('location', 'region', 'market'))


def open_page(p, path, width=1280):
    import shutil
    exe = next((shutil.which(x) for x in ('google-chrome', 'chromium', 'chromium-browser') if shutil.which(x)), None)
    b = p.chromium.launch(executable_path=exe, args=['--no-sandbox']) if exe else p.chromium.launch()
    pg = b.new_page(viewport={'width': width, 'height': 900})
    pg.route('**/*', lambda r: r.abort() if r.request.url.startswith('http') else r.continue_())
    pg.goto('file://' + os.path.abspath(path), wait_until='domcontentloaded')
    return b, pg


def fill_maps(path, data, html_of, force):
    """지도 배경 그림(브이월드 · 네이버)을 받아 보고서를 다시 쓴다. 출력할 한 줄(없으면 None)을 돌려준다.
    키가 없거나 실패해도 예외를 내지 않는다 — 그 지도는 그림 없이 남고, 보고서를 브라우저로 열 때 브이월드 타일을 불러온다. 키는 어디에도 쓰지 않는다."""
    import basemap
    if force == 'google' or not has_lat(data):
        return None
    prov = basemap.pick(force)
    if prov is None:
        if force in ('vworld', 'naver'):
            print(f'[안내] {basemap.NAME[force]} 지도 키가 없어 지도 그림을 넣지 않았어요 — {basemap.LIVE}', file=sys.stderr)
        elif has_bg(data):
            print('[안내] 지도 키가 없어 지도 그림을 새로 받지 않았어요 (있던 그림은 그대로)', file=sys.stderr)
        else:
            print(f'[안내] 지도 키가 없어 지도 그림을 넣지 않았어요 — {basemap.LIVE}', file=sys.stderr)
        return None
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(f'[안내] playwright가 없어 {basemap.NAME[prov.name]} 지도 그림을 넣지 못했어요 — {basemap.LIVE}', file=sys.stderr)
        return None
    try:
        with sync_playwright() as p:
            b, pg = open_page(p, path)
            plan = pg.evaluate('window.__mapPlan ? window.__mapPlan() : []')
            b.close()
    except Exception as e:
        print(f'[안내] 지도 계획을 꺼내지 못했어요 ({prov.mask(e)[:120]}) — {basemap.LIVE}', file=sys.stderr)
        return None
    if not plan:
        return None
    try:
        got, kept, failed, warns = basemap.fill(data, plan, prov)
    except Exception as e:      # 어떤 경우에도 지도 때문에 빌드를 멈추지 않는다 (키는 가린다)
        print(f'[경고] 지도 그림을 넣지 못했어요({prov.mask(type(e).__name__ + ": " + str(e))[:120]}) — {basemap.LIVE}', file=sys.stderr)
        return None
    for w in warns:
        print(w, file=sys.stderr)
    if got or failed or len(plan) != kept:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html_of(data))
    n = basemap.NAME[prov.name]
    return f'지도 그림: {n} {got}장 받음' + (f' · {kept}장 그대로' if kept else '') + (f' · {failed}장은 그림 없이(브라우저로 열 때 불러와요)' if failed else '')


def fill_extra(mod, label, path, data, html_of, force):
    """브이월드 자료로 그리는 카드(건물 노후도 · 정비구역)를 넣고 보고서를 다시 쓴다. 출력할 한 줄(없으면 None). 예외를 내지 않는다.
    접속 불가 · 시간 초과 · 키 거절이 이미 났으면(basemap.is_down) 같은 경고를 또 내지 않고 건너뛴다."""
    import basemap
    if force == 'google' or basemap.is_down() or not mod.wanted(data) or not has_lat(data):
        return None
    prov = basemap.pick('vworld' if force in (None, 'vworld') else force)
    if prov is None or prov.name != 'vworld':
        return None
    try:
        line, warns = mod.fill(data, prov)
    except Exception as e:      # 어떤 경우에도 빌드를 멈추지 않는다 (키는 가린다)
        line, warns = None, [f'[경고] {label}를 만들지 못했어요({prov.mask(type(e).__name__ + ": " + str(e))[:120]}) — 빼고 만들었어요']
    for w in warns:
        print(w, file=sys.stderr)
    if line:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(html_of(data))
    return line


def fill_age(path, data, html_of, force):
    """빌라 · 근린주택: 건물 노후도 지도(building_age.py)."""
    import building_age
    return fill_extra(building_age, '건물 노후도 지도', path, data, html_of, force)


def fill_zones(path, data, html_of, force):
    """모든 유형: 주변 정비구역 지도(redev_zones.py)."""
    import redev_zones
    return fill_extra(redev_zones, '정비구역 지도', path, data, html_of, force)


def prerender(path):
    """스크립트를 못 돌리는 뷰어(아이폰 파일 앱, 메신저 미리보기 등)에서도 내용이 보이도록
    헤드리스 브라우저로 보고서 화면을 한 번 그려 HTML 안에 넣는다. 브라우저가 없으면 건너뛴다."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('[정보] playwright 없음 — 미리보기용 정적 화면을 넣지 못했어요 (브라우저에서는 정상 동작)', file=sys.stderr); return
    try:
        with sync_playwright() as p:
            b, pg = open_page(p, path, 1280)
            # 카드 지도: 카드끼리 겹침 · 지도 밖 넘침이 있으면 지도마다 경고 한 줄 (PC 1280 화면 기준)
            for w in pg.evaluate('window.__cardCheck ? window.__cardCheck() : []'):
                print(w, file=sys.stderr)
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
