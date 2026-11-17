#!/usr/bin/env python3
"""자료(data.json 또는 이전 보고서 HTML) [+ patch] → 보고서 HTML [+ 발표 슬라이드] 를 명령 하나로.

사용법:
  python3 build_all.py data.json --out 보고서.html [--slides 발표.pptx]                     # 임장 전
  python3 build_all.py 물건추천.html --patch patch.json --out 임장보고서.html --slides 발표.pptx  # 임장 후 한 번에
  python3 build_all.py data.json --patch patch.json --out 임장보고서.html --slides 발표.pptx      # 같은 일, 자료 파일에서
  python3 build_all.py 임장보고서.html --slides 발표.pptx                                   # 편집 모드에서 저장한 HTML → 슬라이드만
  python3 build_all.py 임장보고서.html --deck <덱 폴더>                                     # 같은 일, Claude 슬라이드 아티팩트 파일로 (build_deck.py)
  python3 build_all.py 임장보고서.html --deck <덱 폴더> --comment ai_comment.json            # 맨 끝에 AI 코멘트 장(발표자용 검토 메모) — --slides에도 같다

옵션:
  --patch patch.json      바뀐 항목만 적은 patch (규칙은 merge_data.py 맨 위 설명)
  --save-data merged.json 합친 자료를 파일로도 남긴다 (HTML에서 꺼낸 사진은 merged_img/ 폴더에 풀린다)
  --template t.html · --no-snapshot · --theme 이름  → build_report.py로 넘긴다
                                                     (디자인은 토스 스타일이 기본 — --theme은 assets/theme-<이름>.css를 시험할 때만)
  --map-provider vworld|naver|google                 → build_report.py로 넘긴다 (지도 배경 그림 제공자 — 기본은 키가 있는 것, google이면 그림 없음)
  --slides-template s.pptx · --no-maps               → build_slides.py로 넘긴다
  --deck <덱 폴더> [--deck-work <작업 폴더>]          → build_deck.py로 넘긴다 (--no-maps도 같이) — 올릴 그림 · 다음 할 일은 그 출력에 나온다

- 입력이 HTML이면 안의 자료를 꺼내고 사진은 임시 폴더에 풀었다가 다시 넣는다 (용량이 두 번 커지지 않게).
- 이미지 경로(src · card): data.json 안의 것은 data.json 폴더 기준, patch 안의 것은 **patch 파일 폴더 기준**(또는 절대 경로).
- 생성 시각(meta.generatedAt): 입력이 HTML이거나 --patch가 있으면 새로 찍는다 (patch가 직접 주면 그 값).
  data.json만 주면 지금처럼 파일 그대로. --save-data로 남기는 자료에는 넣지 않는다.
- 지도 캡처가 실패하면 --no-maps로 한 번 더 만든다 (지도 자리에 사례 표).
- 지도 배경 그림(브이월드 · 네이버)은 build_report.py가 받는다. 이전 보고서에서 다시 만들 때 지도 상태가 같으면 다시 받지 않는다.
- 실제 일은 build_report.py · build_slides.py · build_deck.py가 하고, 이 스크립트는 순서대로 부르고 출력을 짧게 줄인다.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from extract_data import NoReportData, extract  # noqa: E402  — HTML 자료 꺼내기는 extract_data.py 한 곳에만
from merge_data import PatchError, changes, clip, load_json, merge  # noqa: E402

IMG_EXT = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.heic', '.heif')   # build_report.py와 같게
SUMMARY_LINES = 10
WARN_LINES = 6


class StepError(Exception):
    """어느 단계에서 왜 실패했는지 — 한국어 한 줄."""


def is_img(k, v):
    return k in ('src', 'card') and isinstance(v, str) and not v.startswith('data:') and v.lower().endswith(IMG_EXT)


def map_images(node, fn):
    """src · card 이미지 경로를 fn(경로)로 바꾼다 (연산 객체 $append · $set 안까지)."""
    if isinstance(node, dict):
        for k, v in node.items():
            if is_img(k, v):
                node[k] = fn(v)
            else:
                map_images(v, fn)
    elif isinstance(node, list):
        for x in node:
            map_images(x, fn)


def absolutize(node, base_dir):
    map_images(node, lambda p: p if os.path.isabs(p) else os.path.normpath(os.path.join(base_dir, p)))


def relativize(node, to_dir):
    def rel(p):
        try:
            return os.path.relpath(p, to_dir).replace('\\', '/')
        except ValueError:          # Windows에서 드라이브가 다르면 절대 경로 그대로
            return p
    map_images(node, rel)


def run(step, script, args):
    """하위 스크립트를 부르고 (표준출력, 경고 줄들)을 돌려준다. 실패하면 StepError."""
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    p = subprocess.run([sys.executable, os.path.join(HERE, script)] + args, capture_output=True, env=env)
    out = p.stdout.decode('utf-8', 'replace')
    err = p.stderr.decode('utf-8', 'replace')
    if p.returncode != 0:
        raise StepError(f'{step}: {reason(err + chr(10) + out, p.returncode)}')
    warns = [l.strip() for l in err.splitlines() if l.strip().startswith('[')]
    return out, warns


def reason(text, code, width=160):
    """하위 스크립트 출력에서 실패 이유 한 줄 — 'XxxError: …' 줄을 먼저, 없으면 글자가 있는 마지막 줄."""
    lines = [l.strip(' ║╔╗╚╝═│─\t') for l in text.splitlines()]
    lines = [l for l in lines if l]
    pick = next((l for l in reversed(lines) if re.match(r'^[\w.]*(Error|Exception)\b', l)), None) or (lines[-1] if lines else f'종료 코드 {code}')
    return pick if len(pick) <= width else pick[:width] + '…'


def drop_generated(data):
    meta = data.get('meta') if isinstance(data, dict) else None
    if isinstance(meta, dict):
        meta.pop('generatedAt', None)


def kb(path):
    return f'{os.path.getsize(path) / 1024:,.0f} KB'


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description='자료 [+ patch] → 보고서 HTML [+ 발표 슬라이드] 한 번에')
    ap.add_argument('input', help='data.json 또는 이전 보고서 .html')
    ap.add_argument('--patch', help='바뀐 항목만 적은 patch.json')
    ap.add_argument('--out', help='만들 보고서 HTML')
    ap.add_argument('--slides', help='만들 발표 슬라이드 .pptx')
    ap.add_argument('--deck', help='Claude 슬라이드 아티팩트 파일을 만들 덱 폴더 (build_deck.py)')
    ap.add_argument('--deck-work', help='덱에 올릴 그림 · 주소를 두는 작업 폴더 (기본: <덱 폴더>/_work)')
    ap.add_argument('--comment', help='AI 코멘트 파일(ai_comment.json) — 슬라이드 맨 끝에 발표자용 검토 메모 장 (--slides · --deck과 함께)')
    ap.add_argument('--save-data', help='합친 자료를 남길 .json')
    ap.add_argument('--theme', help='assets/theme-<이름>.css를 덧입혀 시험 (토스 스타일은 이미 기본 — --theme toss는 안내만)')
    ap.add_argument('--template')
    ap.add_argument('--no-snapshot', action='store_true')
    ap.add_argument('--slides-template')
    ap.add_argument('--no-maps', action='store_true')
    ap.add_argument('--map-provider', choices=['vworld', 'naver', 'google'])
    a = ap.parse_args()

    warns, tmp = [], None
    try:
        src = a.input
        if not os.path.exists(src):
            raise StepError(f'입력 파일이 없어요: {src}')
        is_html = src.lower().endswith(('.html', '.htm'))
        if not is_html and not src.lower().endswith('.json'):
            raise StepError(f'입력은 .json 또는 .html이어야 해요: {src}')
        for opt, path in (('--patch', a.patch), ('--template', a.template), ('--slides-template', a.slides_template), ('--comment', a.comment)):
            if path and not os.path.exists(path):
                raise StepError(f'{opt} 파일이 없어요: {path}')
        if not (a.out or a.slides or a.deck or a.save_data):
            raise StepError('할 일이 없어요 — --out(보고서) · --slides(슬라이드) · --deck(슬라이드 아티팩트) · --save-data 중 하나는 주세요')
        cm_opts = []
        if a.comment:
            if not (a.slides or a.deck):
                raise StepError('--comment는 슬라이드에 붙는 장이에요 — --slides나 --deck과 함께 주세요')
            from slide_data import load_comment        # 꼴이 틀리면 보고서 · 지도 캡처를 하기 전에 멈춘다
            try:
                load_comment(a.comment)
            except ValueError as e:
                raise StepError(f'AI 코멘트: {e}') from None
            cm_opts = ['--comment', a.comment]
        tmp = tempfile.mkdtemp(prefix='imjang_build_')

        # 1) 슬라이드만 다시 (HTML 그대로)
        report_html = None
        if is_html and not (a.patch or a.out or a.save_data):
            report_html = src
        else:
            # 2) 자료 읽기
            data_file = None                       # build_report에 그대로 넘길 원래 파일 (json + patch 없음일 때)
            if is_html:
                img_dir = (os.path.splitext(os.path.abspath(a.save_data))[0] + '_img') if a.save_data else os.path.join(tmp, 'img')
                try:
                    data, n_img = extract(src, img_dir)        # rel_to 없음 → 사진 경로는 절대 경로
                except NoReportData as e:
                    raise StepError(f'자료 꺼내기: {e} ({src})') from None
                print(f'자료 꺼냄: {os.path.basename(src)} · 사진 {n_img}장')
            else:
                try:
                    data = load_json(src, '자료')
                except PatchError as e:
                    raise StepError(f'자료 읽기: {e}') from None
                absolutize(data, os.path.dirname(os.path.abspath(src)))
                if not a.patch:
                    data_file = src

            # 생성 시각: HTML에서 다시 만들거나 patch가 있으면 새로 찍는다 (build_report가 비어 있으면 지금 시각을 넣는다).
            # patch가 meta.generatedAt을 직접 주면 그 값이 남는다. data.json만이면 파일을 그대로 넘기니 해당 없음.
            if is_html or a.patch:
                drop_generated(data)

            # 3) patch 합치기
            if a.patch:
                try:
                    patch = load_json(a.patch, 'patch')
                    absolutize(patch, os.path.dirname(os.path.abspath(a.patch)))
                    merged = merge(data, patch)
                except PatchError as e:
                    raise StepError(f'patch 합치기: {e}') from None
                ch = changes(data, merged)
                print(f'patch 적용: 바뀐 곳 {len(ch)}곳')
                for line in clip(ch, SUMMARY_LINES):
                    print('  ' + line)
                data, data_file = merged, None

            if data_file is None:
                data_file = os.path.join(tmp, 'data.json')
                with open(data_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False)

            # 4) 합친 자료 남기기
            if a.save_data:
                saved = json.loads(json.dumps(data))
                drop_generated(saved)                # 다음 빌드가 옛 시각을 물려받지 않게
                relativize(saved, os.path.dirname(os.path.abspath(a.save_data)))
                with open(a.save_data, 'w', encoding='utf-8') as f:
                    json.dump(saved, f, ensure_ascii=False, indent=2)
                print(f'자료: {a.save_data}')

            # 5) 보고서
            if a.out or a.slides or a.deck:
                report_html = a.out or os.path.join(tmp, 'report.html')
                opts = []
                if a.template:
                    opts += ['--template', a.template]
                if a.theme:
                    opts += ['--theme', a.theme]
                if a.map_provider:
                    opts += ['--map-provider', a.map_provider]
                if a.no_snapshot or not a.out:      # 슬라이드용 임시 보고서는 미리보기 화면이 필요 없다
                    opts += ['--no-snapshot']
                out, w = run('보고서 만들기(build_report)', 'build_report.py', [data_file, report_html] + opts)
                warns += w
                for line in out.splitlines():
                    if line.startswith(('지도 그림:', '건물 노후도:', '정비구역:')):
                        print(line)
                if a.out:
                    print(f'보고서: {a.out} ({kb(a.out)})')

        # 6) 슬라이드
        if a.slides:
            opts = ['--template', a.slides_template] if a.slides_template else []
            try:
                out, w = run('슬라이드 만들기(build_slides)', 'build_slides.py', [report_html, a.slides] + opts + cm_opts + (['--no-maps'] if a.no_maps else []))
            except StepError as e:
                if a.no_maps:
                    raise
                out, w = run('슬라이드 만들기(build_slides, 지도 없이)', 'build_slides.py', [report_html, a.slides] + opts + cm_opts + ['--no-maps'])
                w.insert(0, f'[안내] 지도 캡처가 안 돼서 지도 없이 다시 만들었어요 — 지도 자리에 사례 표 ({e})')
            warns += w
            m = re.search(r'슬라이드 (\d+)장 · 지도 캡처 (.+)$', out.strip().splitlines()[-1] if out.strip() else '')
            info = f' · {m.group(1)}장 · 지도 캡처 ' + ('없음' if m.group(2) == '없음' else f'{len(m.group(2).split(", "))}장 ({m.group(2)})') if m else ''
            print(f'슬라이드: {a.slides} ({kb(a.slides)}){info}')
            for line in out.splitlines():
                if line.startswith('AI 코멘트:'):
                    print(line)

        # 7) 슬라이드 아티팩트 파일
        if a.deck:
            opts = ['--out', a.deck] + (['--work', a.deck_work] if a.deck_work else []) + cm_opts
            try:
                out, w = run('슬라이드 아티팩트 만들기(build_deck)', 'build_deck.py', [report_html] + opts + (['--no-maps'] if a.no_maps else []))
            except StepError as e:
                if a.no_maps:
                    raise
                out, w = run('슬라이드 아티팩트 만들기(build_deck, 지도 없이)', 'build_deck.py', [report_html] + opts + ['--no-maps'])
                w.insert(0, f'[안내] 지도 캡처가 안 돼서 지도 없이 다시 만들었어요 — 지도 자리에 사례 표 ({e})')
            warns += w
            for line in out.splitlines():           # 덱 폴더 · 장 수 · 올릴 그림 목록 — 다음 할 일이라 줄이지 않는다
                print(('슬라이드 아티팩트: ' + line[len('완료: '):]) if line.startswith('완료: ') else line)
    except StepError as e:
        print(f'[실패] {e}', file=sys.stderr)
        sys.exit(1)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)

    rank = lambda l: 0 if '[경고]' in l and ('지도' in l or '브이월드' in l) else (1 if '[경고]' in l else 2)
    seen = sorted(dict.fromkeys(warns), key=rank)       # 같은 등급 안에서는 나온 순서 그대로
    if seen:
        print(f'경고 {len(seen)}줄:' if any('[경고]' in l or '[실패]' in l for l in seen) else f'안내 {len(seen)}줄:')
        for line in clip(seen, WARN_LINES):
            print('  ' + line)


if __name__ == '__main__':
    main()
