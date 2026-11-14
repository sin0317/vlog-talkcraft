"""包装层：章节卡 / 逐句标签 / 暗场大字卡 / 按台词推镜 / 景别交替

  python fx.py moments        # 解析锚点 → moments.json（不渲染）
  python fx.py render         # 渲染动效（透明通道 ProRes 4444）
  python fx.py attach         # 写进新草稿的叠加轨
  python fx.py punch          # 按台词切一刀再推近
  python fx.py zoom           # 主轨景别交替
"""
import copy, json, os, re, subprocess, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

FPS = 30
CHIP_FRAMES, DIM_FRAMES = 100, 135
LEAD = 0.3          # 标签比台词早 0.3s 进


def nid():
    return str(uuid.uuid4()).upper()


def srt_lines(cfg):
    p = V.path(cfg, '精剪字幕.srt')
    txt = open(p, encoding='utf-8').read().replace('\r\n', '\n')
    out = []
    for b in re.split(r'\n\s*\n', txt.strip()):
        L = [l for l in b.split('\n') if l.strip()]
        if len(L) < 3:
            continue
        m = re.search(r'(\d+):(\d+):(\d+)[,.](\d+)', L[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000, ' '.join(L[2:]).strip()))
    return out


def resolve(cfg):
    """锚点文案 → 时间点，顺带按顺序轮换位置/尺寸，避免全片同一个版式。"""
    lines = srt_lines(cfg)
    used, out = set(), []
    pos = cfg.get('chip_positions') or [
        dict(x=96, y=470, align='left', size=1.00),
        dict(x=96, y=300, align='left', size=1.25),
        dict(x=96, y=560, align='left', size=0.85),
        dict(x=110, y=430, align='right', size=1.10),
        dict(x=96, y=250, align='left', size=1.15),
        dict(x=120, y=620, align='left', size=0.90),
        dict(x=130, y=360, align='right', size=1.20),
        dict(x=96, y=520, align='left', size=1.05),
    ]
    for spec in cfg.get('moments', []):
        anchor = spec.get('anchor', '')
        hits = [(i, t, s) for i, (t, s) in enumerate(lines) if anchor in s and i not in used]
        if not hits:
            print(f'  !! 锚点未命中 {spec.get("id")} 「{anchor}」', file=sys.stderr)
            continue
        i, t, _ = hits[0]
        used.add(i)
        p = {k: v for k, v in spec.items() if k not in ('id', 'anchor', 'punch', 'punch_scale')}
        dur = DIM_FRAMES / FPS if p.get('kind') == 'dim' else CHIP_FRAMES / FPS
        if p.get('kind') != 'dim':
            p.update(pos[len(out) % len(pos)])
        out.append({'id': spec['id'], 't': round(max(0, t - LEAD), 2), 'dur': dur,
                    'punch': spec.get('punch', False),
                    'punch_scale': spec.get('punch_scale', 1.18), 'props': p})
    json.dump(out, open(V.path(cfg, 'moments.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'标签 {len(out)} 处（推镜 {sum(1 for m in out if m["punch"])} 处）')
    return out


def render(cfg):
    ms = json.load(open(V.path(cfg, 'moments.json'), encoding='utf-8'))
    proj = os.path.join(V.SKILL_DIR, 'remotion')
    out = os.path.join(V.work(cfg), 'fx')
    os.makedirs(out, exist_ok=True)
    # 渲染前把共享依赖接进工程（只在第一次）
    nm = os.path.join(proj, 'node_modules')
    if not os.path.exists(nm):
        rt = os.path.join(V.SKILL_DIR, 'runtime', 'node_modules')
        if os.path.exists(rt):
            subprocess.run(['cmd', '/c', 'mklink', '/J', nm, rt], capture_output=True)
    for m in ms:
        dst = os.path.join(out, m['id'] + '.mov')
        if os.path.exists(dst) and '--force' not in sys.argv:
            continue
        comp = 'DimMoment' if m['props'].get('kind') == 'dim' else 'Moment'
        cmd = ['npx', 'remotion', 'render', 'src/index.ts', comp, f'../out/{m["id"]}.mov',
               '--codec=prores', '--prores-profile=4444', '--pixel-format=yuva444p10le',
               '--image-format=png', '--props=' + json.dumps(m['props'], ensure_ascii=False)]
        r = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, shell=True)
        print(('  ok   ' if os.path.exists(dst) else '  FAIL ') + m['id'])
        if not os.path.exists(dst):
            print(r.stderr[-300:], file=sys.stderr)


def attach(cfg):
    """章节卡 + 标签写成两条独立视频轨，素材放草稿内 Resources/overlay。"""
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    name = draft['name']
    ddir = V.draft_dir(cfg, name)
    ov_dir = os.path.join(ddir, 'Resources', 'overlay')
    os.makedirs(ov_dir, exist_ok=True)

    d = V.read_json(cfg, os.path.join(ddir, 'draft_content.json'))
    ms = json.load(open(V.path(cfg, 'moments.json'), encoding='utf-8'))
    marks = json.load(open(V.path(cfg, 'chapters.json'), encoding='utf-8'))
    segs = V.main_segments(d)
    tpl_seg, tpl_mat = copy.deepcopy(segs[0]), copy.deepcopy(d['materials']['videos'][0])

    def build(items, render_index, label):
        made = []
        for fn, start, dur in items:
            p = os.path.join(ov_dir, fn)
            if not os.path.exists(p):
                print('   缺素材', fn, file=sys.stderr)
                continue
            mat = copy.deepcopy(tpl_mat)
            mat.update({'id': nid(), 'local_material_id': nid().lower(), 'path': p.replace('\\', '/'),
                        'material_name': fn, 'duration': int(dur * 1e6),
                        'width': cfg['width'], 'height': cfg['height'], 'has_audio': False})
            d['materials']['videos'].append(mat)
            seg = copy.deepcopy(tpl_seg)
            seg.update({'id': nid(), 'material_id': mat['id'], 'speed': 1.0, 'volume': 1.0,
                        'render_index': render_index,
                        'source_timerange': {'start': 0, 'duration': int(dur * 1e6)},
                        'target_timerange': {'start': int(start * 1e6), 'duration': int(dur * 1e6)},
                        'common_keyframes': [], 'keyframe_refs': []})
            sp = copy.deepcopy(d['materials']['speeds'][0])
            sp['id'] = nid(); sp['speed'] = 1.0; sp['curve_speed'] = None
            d['materials']['speeds'].append(sp)
            seg['extra_material_refs'] = [sp['id']]
            made.append(seg)
        print(f'  {label}: {len(made)} 段')
        return {'attribute': 0, 'flag': 0, 'id': nid(), 'is_default_name': True,
                'name': '', 'type': 'video', 'segments': made}

    # 章节卡：比章节首段早一点开始，扫出时正好揭开新章节
    cards = []
    for spec in cfg.get('chapter_cards', []):
        mk = next((m for m in marks if m['name'] == spec['chapter']), None)
        if not mk:
            continue
        st = segs[mk['first']]['target_timerange']['start'] / 1e6 - spec.get('lead', 0.35)
        cards.append((spec['file'], max(0, st), spec.get('dur', 2.666667)))

    chips = [(m['id'] + '.mov', m['t'], m['dur']) for m in ms]
    # 撞上章节卡就让位
    fixed = []
    for fn, st, du in chips:
        for cf, cst, cdu in cards:
            if st < cst + cdu - 0.05 and st + du > cst + 0.05:
                st = round(cst + cdu + 0.2, 2)
        fixed.append((fn, st, du))

    tracks = [build(cards, 1, '章节卡轨'), build(fixed, 2, '逐句标签轨')]
    d['tracks'][1:1] = [t for t in tracks if t['segments']]
    V.write_json(cfg, os.path.join(ddir, 'draft_content.json'), d)
    print(f'  叠加轨写入 {name}')


def _iter_main(cfg):
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    ddir = V.draft_dir(cfg, draft['name'])
    p = os.path.join(ddir, 'draft_content.json')
    return ddir, p, V.read_json(cfg, p)


def punch(cfg):
    """按台词切一刀，后半段推近 —— 视觉上卡着那句话推镜，比匀速运镜更像剪辑的手。"""
    ddir, p, d = _iter_main(cfg)
    ms = json.load(open(V.path(cfg, 'moments.json'), encoding='utf-8'))
    hits = {round(m['t'], 2): m['punch_scale'] for m in ms if m['punch']}
    kinds = {}
    for k, arr in d['materials'].items():
        if isinstance(arr, list):
            for x in arr:
                if isinstance(x, dict) and 'id' in x:
                    kinds[x['id']] = k

    def scaled(seg, sc):
        seg = copy.deepcopy(seg)
        seg['clip'] = copy.deepcopy(seg.get('clip', {}))
        seg['clip']['scale'] = {'x': sc, 'y': sc}
        if 'uniform_scale' in seg:
            seg['uniform_scale'] = {'on': True, 'value': sc}
        return seg

    segs = V.main_segments(d)
    out, done = [], 0
    for s in segs:
        tr = s['target_timerange']
        a, b = tr['start'] / 1e6, (tr['start'] + tr['duration']) / 1e6
        cut = next((t for t in sorted(hits) if a + 0.4 <= t <= b - 0.4), None)
        if cut is None or (s.get('speed', 1.0) or 1.0) != 1.0:
            out.append(s)
            continue
        sc = hits[cut]
        # 切点贴着镜头首尾时整段推近，不切
        if cut - a < 1.2 or b - cut < 1.2:
            out.append(scaled(s, sc)); done += 1
            continue
        dt = int(round((cut - a) * 1e6))
        sr = s['source_timerange']
        first = copy.deepcopy(s); first['id'] = nid()
        first['source_timerange'] = {'start': sr['start'], 'duration': dt}
        first['target_timerange'] = {'start': tr['start'], 'duration': dt}
        second = scaled(s, sc); second['id'] = nid()
        second['source_timerange'] = {'start': sr['start'] + dt, 'duration': sr['duration'] - dt}
        second['target_timerange'] = {'start': tr['start'] + dt, 'duration': tr['duration'] - dt}
        refs = []
        for r in second.get('extra_material_refs', []):
            kind = kinds.get(r)
            obj = next((x for x in d['materials'].get(kind, []) if x.get('id') == r), None) if kind else None
            if obj is None:
                refs.append(r); continue
            c = copy.deepcopy(obj); c['id'] = nid(); d['materials'][kind].append(c); refs.append(c['id'])
        second['extra_material_refs'] = refs
        out += [first, second]; done += 1

    d['tracks'][0]['segments'] = out
    V.write_json(cfg, p, d)
    print(f'推镜 {done} 处 → 主轨 {len(out)} 段')


def zoom(cfg):
    """景别交替：相邻镜头在 1.00–1.16 之间变化，避免全片一个景别。"""
    ddir, p, d = _iter_main(cfg)
    pat = cfg.get('zoom_pattern') or [1.00, 1.10, 1.00, 1.14, 1.06, 1.00, 1.12, 1.00, 1.08, 1.16, 1.00, 1.10]
    segs = V.main_segments(d)
    n = 0
    for i, s in enumerate(segs):
        if (s.get('speed', 1.0) or 1.0) != 1.0 or s['target_timerange']['duration'] < 2_000_000:
            continue
        sc = pat[i % len(pat)]
        if sc == 1.0:
            continue
        s['clip'] = copy.deepcopy(s.get('clip', {}))
        s['clip']['scale'] = {'x': sc, 'y': sc}
        if 'uniform_scale' in s:
            s['uniform_scale'] = {'on': True, 'value': sc}
        n += 1
    V.write_json(cfg, p, d)
    print(f'景别变化 {n}/{len(segs)} 段')


if __name__ == '__main__':
    cfg = V.load_project()
    mode = sys.argv[1] if len(sys.argv) > 1 else 'moments'
    {'moments': resolve, 'render': render, 'attach': attach,
     'punch': punch, 'zoom': zoom}.get(mode, resolve)(cfg)
