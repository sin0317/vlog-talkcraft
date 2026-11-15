"""清理画面：把不该入镜的东西（内衣、杂物、路人、车牌）弄掉。

两条路，优先第一条：
  punch  重新构图——裁一个不含目标物的 16:9 窗口，再放大回原尺寸。
         画面变紧但干净，观众看不出后期痕迹。目标物在边缘时首选。
  blur   局部高斯模糊/马赛克。目标物在画面中央、裁不掉时用。
         一眼能看出是后期打码，只当兜底。

用法
  python clean.py scan                     # 给 project.json 里 cleans 涉及的素材出缩略图网格
  python clean.py apply                    # 按 cleans 生成干净素材，替换草稿里的引用
  python clean.py try "醒来身边没人.mp4" --at 32 --keep 0,0,0.78,0.78 --out t.png
                                          # 先出一张静帧看效果，再决定写不写进 cleans

project.json 写法（cleans 是列表）：
  "cleans": [
    {"source": "醒来身边没人.mp4", "mode": "punch", "keep": [0, 0, 0.78, 0.78]},
    {"source": "xxx.mp4", "mode": "blur", "rect": [0.78, 0.03, 1.0, 0.30], "from": 12.0, "to": 20.0}
  ]
  keep / rect 都是素材画面的归一化坐标 [x0, y0, x1, y1]。
  from/to 省略 = 整条素材。整条处理时原时间码不变，改起来最省事。

注：clean.py 必须在本片 build.py 之后、fx.py attach 之前跑；
    重跑 build.py 会重建草稿，清过的引用要再 apply 一次。
"""
import json, os, subprocess, sys, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

def nid():
    return str(uuid.uuid4()).upper()


CRF = '16'
PRESET = 'medium'


def _probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                        '-show_entries', 'stream=width,height,r_frame_rate',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    w, h, fr = r.stdout.strip().split(',')[:3]
    return int(w), int(h), fr


def _has_audio(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a',
                        '-show_entries', 'stream=index', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def _punch_filter(w, h, keep):
    """在 keep 区域内取一个最大的 16:9 窗口：短边由 keep 决定，另一边居中对齐。"""
    x0, y0, x1, y1 = keep
    kw, kh = (x1 - x0) * w, (y1 - y0) * h
    cw = min(kw, kh * 16 / 9)
    ch = cw * 9 / 16
    if ch > kh:
        ch = kh
        cw = ch * 16 / 9
    cx = int(x0 * w + (kw - cw) / 2)
    cy = int(y0 * h + (kh - ch) / 2)
    cw, ch = int(cw) // 2 * 2, int(ch) // 2 * 2
    return f'crop={cw}:{ch}:{cx}:{cy},scale={w}:{h}:flags=lanczos'


def _blur_filter(w, h, rect, sigma=20):
    x0, y0, x1, y1 = rect
    rw, rh = int((x1 - x0) * w) // 2 * 2, int((y1 - y0) * h) // 2 * 2
    rx, ry = int(x0 * w) // 2 * 2, int(y0 * h) // 2 * 2
    return (f'split[a][b];[b]crop={rw}:{rh}:{rx}:{ry},boxblur={sigma}:2[b2];'
            f'[a][b2]overlay={rx}:{ry}')


def _render(src, dst, spec):
    w, h, _ = _probe(src)
    if spec.get('mode') == 'blur':
        vf = _blur_filter(w, h, spec.get('rect') or [0.75, 0.0, 1.0, 0.3])
    else:
        vf = _punch_filter(w, h, spec.get('keep') or [0, 0, 0.8, 0.8])
    cmd = ['ffmpeg', '-y', '-v', 'error']
    if spec.get('from') is not None:
        cmd += ['-ss', str(spec['from'])]
    if spec.get('to') is not None:
        cmd += ['-to', str(spec['to'])]
    cmd += ['-i', src, '-vf', vf, '-c:v', 'libx264', '-crf', CRF, '-preset', PRESET,
            '-pix_fmt', 'yuv420p', '-r', '30']
    cmd += ['-c:a', 'copy'] if _has_audio(src) else ['-an']
    cmd += ['-movflags', '+faststart', dst]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if not os.path.exists(dst) or os.path.getsize(dst) < 10_000:
        print('  失败', os.path.basename(dst), r.stderr[-400:], file=sys.stderr)
        return False
    return True


def _find_main(cfg):
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    ddir = V.draft_dir(cfg, draft['name'])
    p = os.path.join(ddir, 'draft_content.json')
    return ddir, p, V.read_json(cfg, p)


def apply(cfg):
    specs = cfg.get('cleans') or []
    if not specs:
        print('project.json 里没有 cleans')
        return
    ddir, p, d = _find_main(cfg)
    out_dir = os.path.join(ddir, 'Resources', 'cleans')
    os.makedirs(out_dir, exist_ok=True)
    segs = V.main_segments(d)

    for i, spec in enumerate(specs):
        mats = {m['id']: m for m in d['materials']['videos']}
        src_path = None
        for s in segs:
            mp = mats[s['material_id']]['path']
            if os.path.basename(mp) == spec['source']:
                src_path = mp
                break
        if not src_path or not os.path.exists(src_path):
            print('  找不到素材', spec['source'], file=sys.stderr)
            continue
        stem = os.path.splitext(spec['source'])[0]
        dst = os.path.join(out_dir, f'{stem}_clean{i + 1}.mp4')
        if os.path.exists(dst) and '--force' not in sys.argv:
            print(f'  已有 {os.path.basename(dst)}（--force 重做）')
        elif not _render(src_path, dst, spec):
            continue
        else:
            print(f'  {spec["mode"]} → {os.path.basename(dst)}')

        dw, dh, _ = _probe(dst)
        new_id = None
        hit = 0
        for s in segs:
            mat = mats[s['material_id']]
            if os.path.basename(mat['path']) != spec['source']:
                continue
            st = s['source_timerange']['start'] / 1e6
            du = s['source_timerange']['duration'] / 1e6
            frm = spec.get('from') or 0.0
            to = spec.get('to') or 1e9
            if st + du <= frm + 1e-3 or st >= to - 1e-3:
                continue                      # 和本 spec 的区间不相干
            if st < frm - 1e-3 or st + du > to + 1e-3:
                print(f'   跳过一段 {st:.2f}-{st + du:.2f}：跨出了 {frm}-{to}，把区间放宽再跑',
                      file=sys.stderr)
                continue
            if new_id is None:
                nm = dict(mat)
                nm.update({'id': nid(), 'local_material_id': nid().lower(),
                           'path': dst.replace('\\', '/'),
                           'material_name': os.path.basename(dst),
                           'width': dw, 'height': dh,
                           'duration': int(du * 1e6) if not spec.get('from') else mat['duration']})
                d['materials']['videos'].append(nm)
                new_id = nm['id']
            s['material_id'] = new_id
            s['source_timerange'] = {'start': int(round((st - frm) * 1e6)),
                                     'duration': int(round(du * 1e6))}
            # 推近重构已经改过景别，别再叠一层 zoom 的 1.1x，否则人会怼到脸上
            if spec.get('mode') != 'blur':
                s['clip'] = dict(s.get('clip') or {})
                s['clip']['scale'] = {'x': 1.0, 'y': 1.0}
                if 'uniform_scale' in s:
                    s['uniform_scale'] = {'on': True, 'value': 1.0}
            hit += 1
        print(f'    替换 {hit} 段')

    V.write_json(cfg, p, d)
    print(f'  已写入 {d["name"]}：{len(specs)} 条清理')


def scan(cfg):
    """给 cleans 涉及（或指定）的素材出缩略图网格，人工过一遍。"""
    files = [s['source'] for s in (cfg.get('cleans') or [])]
    files += sys.argv[2:]
    if not files:
        print('用法：clean.py scan 素材1.mp4 素材2.mp4   # 或先写 cleans')
        return
    _, _, d = _find_main(cfg)
    mats = {m['id']: m for m in d['materials']['videos']}
    root = None
    for s in V.main_segments(d):
        root = os.path.dirname(mats[s['material_id']]['path'])
        break
    os.makedirs(V.path(cfg, 'scan'), exist_ok=True)
    for f in files:
        dst = V.path(cfg, f'scan/{os.path.splitext(f)[0]}.jpg')
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', os.path.join(root, f),
                        '-vf', 'fps=1/6,scale=300:-1,tile=6x6:margin=4:padding=4:color=white',
                        '-frames:v', '1', dst], capture_output=True)
        print('  ', dst if os.path.exists(dst) else '失败 ' + f)


def try_frame(cfg):
    """出一张静帧验效果，别盲写。"""
    args = sys.argv[2:]
    src = args[0]
    at, keep, rect, out = 0.0, None, None, 'try.png'
    for i, a in enumerate(args):
        if a == '--at':
            at = float(args[i + 1])
        elif a == '--keep':
            keep = [float(x) for x in args[i + 1].split(',')]
        elif a == '--rect':
            rect = [float(x) for x in args[i + 1].split(',')]
        elif a == '--out':
            out = args[i + 1]
    w, h, _ = _probe(src)
    vf = _blur_filter(w, h, rect) if rect else _punch_filter(w, h, keep or [0, 0, 0.8, 0.8])
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(at), '-i', src,
                    '-frames:v', '1', '-vf', f'{vf},scale=1280:-2', out], check=True)
    print('  →', out)


if __name__ == '__main__':
    cfg = V.load_project()
    mode = sys.argv[1] if len(sys.argv) > 1 else 'apply'
    {'apply': apply, 'scan': scan, 'try': try_frame}.get(mode, apply)(cfg)
