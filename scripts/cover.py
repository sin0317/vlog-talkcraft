"""封面：一张竖版 3:4、一张横版 4:3，同一套版式

用法：
  python cover.py --frame "G:/insta/吃面.mp4" --at 7.3
  python cover.py --from-draft 12.5      # 从成片第 12.5 秒取帧
"""
import json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V


def grab_frame(cfg, src=None, at=None):
    """取一张底图。给 --from-draft 时按成片时间去主轨找源素材。"""
    out = os.path.join(V.work(cfg), 'cover_src.jpg')
    if src:
        cmd = ['ffmpeg', '-v', 'error', '-ss', str(at or 0), '-i', src, '-frames:v', '1', '-q:v', '2', out, '-y']
    else:
        draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
        d = V.read_json(cfg, os.path.join(V.draft_dir(cfg, draft['name']), 'draft_content.json'))
        mats = V.material_map(d)
        t = float(at or 0)
        seg = next((s for s in V.main_segments(d)
                    if s['target_timerange']['start'] / 1e6 <= t <
                    (s['target_timerange']['start'] + s['target_timerange']['duration']) / 1e6), None)
        if seg is None:
            sys.exit(f'成片里没有 {t}s 这个位置')
        p = mats[seg['material_id']]['path']
        off = t - seg['target_timerange']['start'] / 1e6
        st = seg['source_timerange']['start'] / 1e6 + off * (seg.get('speed', 1.0) or 1.0)
        cmd = ['ffmpeg', '-v', 'error', '-ss', f'{st:.2f}', '-i', p, '-frames:v', '1', '-q:v', '2', out, '-y']
    subprocess.run(cmd, check=True)
    return out


def main():
    cfg = V.load_project()
    args = sys.argv[1:]
    src = args[args.index('--frame') + 1] if '--frame' in args else None
    at = args[args.index('--at') + 1] if '--at' in args else (
        args[args.index('--from-draft') + 1] if '--from-draft' in args else None)

    img = grab_frame(cfg, src, at)
    proj = os.path.join(V.SKILL_DIR, 'remotion')
    pub = os.path.join(proj, 'public')
    os.makedirs(pub, exist_ok=True)
    base = 'cover_src.jpg'
    shutil.copy2(img, os.path.join(pub, base))

    c = cfg.get('cover', {})
    props = {'src': base, 'kicker': c.get('kicker', ''), 'line1': c.get('title', ''),
             'series': c.get('series', ''), 'foot': c.get('foot', ''),
             'focusY': c.get('focusY', 0.40)}
    outdir = V.work(cfg)
    for comp, ratio, size in (('Cover34', 'card', (1080, 1440)), ('Cover43', 'band', (1440, 1080))):
        p = dict(props); p['ratio'] = ratio
        dst = os.path.join(outdir, f'封面_{size[0]}x{size[1]}.png')
        subprocess.run(['npx', 'remotion', 'still', 'src/index.ts', comp, dst,
                        '--frame=0', '--props=' + json.dumps(p, ensure_ascii=False)],
                       cwd=proj, shell=True, check=True, capture_output=True)
        print('封面 →', dst)


if __name__ == '__main__':
    main()
