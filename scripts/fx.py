"""包装层：章节卡 / 逐句标签 / 暗场大字卡 / 按台词推镜 / 景别交替

  python fx.py moments        # 解析锚点 → moments.json（不渲染）
  python fx.py render         # 渲染动效（透明通道 ProRes 4444）
  python fx.py attach         # 写进新草稿的叠加轨
  python fx.py punch          # 按台词切一刀再推近
  python fx.py zoom           # 主轨景别交替
"""
import copy, hashlib, json, os, re, shutil, subprocess, sys, uuid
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


PARTICLES = '个了着啊吧呢嘛呀的得地是我你他她它们这那'


def _key(s):
    """标签文案归一化：只留字，去掉语气助词，用于判断「是不是同一句话」。"""
    k = re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', s or '')
    return ''.join(ch for ch in k if ch not in PARTICLES)


def resolve(cfg):
    """锚点文案 → 时间点，顺带按顺序轮换位置/尺寸，避免全片同一个版式。"""
    lines = srt_lines(cfg)
    used, out, seen = set(), [], set()
    pos = cfg.get('chip_positions') or [
        dict(x=96, y=470, align='left', size=1.00),
        dict(x=96, y=300, align='left', size=1.18),
        dict(x=96, y=560, align='left', size=1.00),
        dict(x=110, y=430, align='right', size=1.10),
        dict(x=96, y=250, align='left', size=1.15),
        dict(x=120, y=600, align='left', size=1.05),
        dict(x=130, y=360, align='right', size=1.20),
        dict(x=96, y=520, align='left', size=1.10),
        dict(x=150, y=410, align='right', size=1.14),
        dict(x=72, y=350, align='left', size=1.06),
        dict(x=96, y=620, align='left', size=1.02),
        dict(x=140, y=520, align='right', size=1.16),
        dict(x=72, y=600, align='right', size=1.08),
        dict(x=120, y=280, align='left', size=1.12),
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
        # chips 容错：at 没写就按顺序排开，缺 at 会渲染成 NaN 整帧失败
        for i, c in enumerate(p.get('chips') or []):
            c.setdefault('at', 0.15 + i * 0.85)
            c.setdefault('tone', 'w')
            c.setdefault('text', '')
        dur = DIM_FRAMES / FPS if p.get('kind') == 'dim' else CHIP_FRAMES / FPS
        start = round(max(0, t - LEAD), 2)
        keys = [x for x in (_key(c['text']) for c in (p.get('chips') or [])) if x]
        # 同一句话不重复打标签：重复标签只是噪音，不是密度
        if keys and all(k in seen for k in keys):
            print(f'  -- 重复标签跳过 {spec.get("id")} 「{"、".join(keys)}」', file=sys.stderr)
            continue
        # 同轨不许叠：撞上已有窗口就往后退，退不开(>1.02s)说明这句不值得单独占一条
        # 注意 out 不是时间序（x/y 系列是追加的），必须按区间找真正撞车的那条
        for _ in range(4):
            hit = next(((m['t'], m['t'] + m['dur']) for m in out
                        if start < m['t'] + m['dur'] - 0.01 and start + dur > m['t'] + 0.01), None)
            if not hit:
                break
            shift = round(hit[1] + 0.15 - start, 2)
            if shift > 1.02:
                print(f'  -- 时间挤掉 {spec.get("id")} t={start}（与 {hit[0]:.2f}-{hit[1]:.2f} 相撞，需后移 {shift}s）',
                      file=sys.stderr)
                start = None
                break
            start = round(hit[1] + 0.15, 2)
        if start is None:
            continue
        if p.get('kind') != 'dim':
            # 版式按 id 稳定分配：增删一条标签不会把全片版式重洗（按顺序取模会）
            h = int(hashlib.md5(spec['id'].encode()).hexdigest(), 16)
            p.update(pos[h % len(pos)])
            # 三块以上改成两列，竖排会把卡拉到字幕区
            n = len(p.get('chips') or [])
            if n >= 3:
                p['stack'] = 2
            rows = (n + 1) // 2 if p.get('stack') == 2 else max(1, n)
            sz = p.get('size', 1.0)
            need = rows * (104 * sz + 16) + (52 if p.get('eyebrow') else 0)
            p['y'] = int(min(p.get('y', 470), max(40, 700 - need)))   # 硬约束：不压底部字幕
        seen.update(keys)
        out.append({'id': spec['id'], 't': start, 'dur': dur,
                    'punch': spec.get('punch', False),
                    'punch_scale': spec.get('punch_scale', 1.18), 'props': p})
    json.dump(out, open(V.path(cfg, 'moments.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'标签 {len(out)} 处（推镜 {sum(1 for m in out if m["punch"])} 处）')
    return out


def _find_browser():
    """优先用本机已有的 Chromium（Playwright 的），避免 Remotion 去 Google 下载 Chrome。"""
    env = os.environ.get('REMOTION_BROWSER')
    if env and os.path.exists(env):
        return env
    roots = [os.environ.get('PLAYWRIGHT_BROWSERS_PATH') or '', r'D:\Software\ms-playwright',
             os.path.expandvars(r'%LOCALAPPDATA%\ms-playwright')]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root), reverse=True):
            if not name.startswith('chromium-'):
                continue
            for sub in ('chrome-win64', 'chrome-win'):
                p = os.path.join(root, name, sub, 'chrome.exe')
                if os.path.exists(p):
                    return p
    return None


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
    jobs = 1
    for a in sys.argv[1:]:
        if a.startswith('--jobs='):
            jobs = max(1, int(a.split('=', 1)[1]))

    def one(m):
        dst = os.path.join(out, m['id'] + '.mov')
        if os.path.exists(dst) and '--force' not in sys.argv:
            return m['id'], True, ''
        if os.path.exists(dst):
            os.remove(dst)          # 失败时别留下半截旧文件被当成成功
        comp = 'DimMoment' if m['props'].get('kind') == 'dim' else 'Moment'
        browser = _find_browser()
        cmd = ['npx', 'remotion', 'render', 'src/index.ts', comp, dst,
               '--codec=prores', '--prores-profile=4444', '--pixel-format=yuva444p10le',
               '--image-format=png', '--props=' + json.dumps(m['props'], ensure_ascii=False)]
        if browser:
            cmd.append('--browser-executable=' + browser)
        r = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, shell=True)
        ok = os.path.exists(dst) and os.path.getsize(dst) > 100_000
        return m['id'], ok, (r.stderr or '')[-300:]

    todo = [m for m in ms]
    if jobs <= 1:
        for m in todo:
            mid, ok, err = one(m)
            print(('  ok   ' if ok else '  FAIL ') + mid)
            if not ok:
                print(err, file=sys.stderr)
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            for mid, ok, err in ex.map(one, todo):
                print(('  ok   ' if ok else '  FAIL ') + mid, flush=True)
                if not ok:
                    print(err, file=sys.stderr)


def chapters(cfg):
    """渲章节卡（ChapterCard 合成）。theme 由 project.json 的 chapter_cards[].theme 传入。"""
    proj = os.path.join(V.SKILL_DIR, 'remotion')
    out = os.path.join(V.work(cfg), 'fx')
    os.makedirs(out, exist_ok=True)
    cards = cfg.get('chapter_cards') or []
    if not cards:
        print('  chapter_cards 为空，跳过')
        return
    for c in cards:
        dst = os.path.join(out, c['file'])
        if os.path.exists(dst) and '--force' not in sys.argv:
            print('  skip ' + c['file'])
            continue
        props = {k: c[k] for k in ('num', 'name', 'sub') if k in c}
        th = c.get('theme')
        if isinstance(th, dict):
            props['theme'] = th
        elif th:
            print('  !! theme 需要是对象（从 Root.tsx 的 THEMES 拷贝），收到 %r' % th, file=sys.stderr)
        cmd = ['npx', 'remotion', 'render', 'src/index.ts', 'ChapterCard', dst,
               '--codec=prores', '--prores-profile=4444', '--pixel-format=yuva444p10le',
               '--image-format=png', '--props=' + json.dumps(props, ensure_ascii=False)]
        b = _find_browser()
        if b:
            cmd.append('--browser-executable=' + b)
        r = subprocess.run(cmd, cwd=proj, capture_output=True, text=True, shell=True)
        ok = os.path.exists(dst) and os.path.getsize(dst) > 100_000
        print(('  ok   ' if ok else '  FAIL ') + c['file'])
        if not ok:
            print((r.stderr or '')[-400:], file=sys.stderr)


def _ov_ready(cfg, fn, ov_dir):
    """动效素材必须真在草稿目录里，且是最新渲染的那份。渲染产物在 work/fx。"""
    dst = os.path.join(ov_dir, fn)
    src = os.path.join(V.work(cfg), 'fx', fn)
    if os.path.exists(src) and (not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst)):
        os.makedirs(ov_dir, exist_ok=True)
        shutil.copyfile(src, dst)
        return dst
    return dst if os.path.exists(dst) else None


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
            p = _ov_ready(cfg, fn, ov_dir)
            if not p:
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


def sync(cfg):
    """把草稿里的标签轨对齐到 moments.json：改时间的改时间、少的补、多的删。

    反复调标签时用它，别重跑 attach —— attach 是插入新轨，跑两次就两条标签轨。
    """
    ddir, p, d = _iter_main(cfg)
    ms = json.load(open(V.path(cfg, 'moments.json'), encoding='utf-8'))
    want = {m['id']: m for m in ms}
    mats = {m['id']: m for m in d['materials']['videos']}

    # 标签轨 = 除主轨外段数最多的那条视频轨（章节卡只有几条）
    trk = None
    for t in d['tracks'][1:]:
        if t.get('type') != 'video':
            continue
        if trk is None or len(t['segments']) > len(trk['segments']):
            trk = t
    if not trk:
        print('草稿里没有叠加轨，先跑 attach', file=sys.stderr)
        return

    ov_dir = os.path.join(ddir, 'Resources', 'overlay')
    tpl_seg = copy.deepcopy(trk['segments'][0]) if trk['segments'] else None
    tpl_mat = copy.deepcopy(mats[trk['segments'][0]['material_id']]) if trk['segments'] else None
    if not tpl_seg:
        print('叠加轨是空的，先跑 attach', file=sys.stderr)
        return

    keep, drop = [], []
    seen = set()
    for s in trk['segments']:
        mat = mats.get(s['material_id'])
        stem = os.path.splitext(os.path.basename(mat['path']))[0] if mat else ''
        if stem in want:
            keep.append((stem, s))
            seen.add(stem)
        else:
            drop.append(s)

    for stem, s in keep:
        m = want[stem]
        # 重渲过的动效要换成新文件，别继续指旧路径
        fp = _ov_ready(cfg, stem + '.mov', ov_dir)
        if fp:
            mats[s['material_id']]['path'] = fp.replace('\\', '/')
        s['target_timerange'] = {'start': int(round(m['t'] * 1e6)), 'duration': int(round(m['dur'] * 1e6))}
        s['source_timerange'] = {'start': 0, 'duration': int(round(m['dur'] * 1e6))}
        s['render_index'] = 2
        mat = mats[s['material_id']]
        mat['duration'] = int(round(m['dur'] * 1e6))

    added = 0
    for mid, m in want.items():
        if mid in seen:
            continue
        fp = _ov_ready(cfg, mid + '.mov', ov_dir)
        if not fp:
            print('   缺素材', mid + '.mov', file=sys.stderr)
            continue
        mat = copy.deepcopy(tpl_mat)
        mat.update({'id': nid(), 'local_material_id': nid().lower(),
                    'path': fp.replace('\\', '/'), 'material_name': mid + '.mov',
                    'duration': int(round(m['dur'] * 1e6))})
        d['materials']['videos'].append(mat)
        seg = copy.deepcopy(tpl_seg)
        seg.update({'id': nid(), 'material_id': mat['id'],
                    'source_timerange': {'start': 0, 'duration': int(round(m['dur'] * 1e6))},
                    'target_timerange': {'start': int(round(m['t'] * 1e6)),
                                         'duration': int(round(m['dur'] * 1e6))},
                    'render_index': 2})
        sp = copy.deepcopy(d['materials']['speeds'][0])
        sp['id'] = nid(); sp['speed'] = 1.0; sp['curve_speed'] = None
        d['materials']['speeds'].append(sp)
        seg['extra_material_refs'] = [sp['id']]
        trk['segments'].append(seg)
        added += 1

    # 删多余的段，顺带清掉没人引用的素材
    gone = {s['id'] for s in drop}
    orphans = {s['material_id'] for s in drop}
    trk['segments'] = [s for s in trk['segments'] if s['id'] not in gone]
    trk['segments'].sort(key=lambda s: s['target_timerange']['start'])
    used = {s['material_id'] for t in d['tracks'] for s in t['segments']}
    d['materials']['videos'] = [m for m in d['materials']['videos']
                                if m['id'] not in orphans or m['id'] in used]

    V.write_json(cfg, p, d)
    print(f'  标签轨对齐：保留 {len(keep)} 改时间，新增 {added}，删除 {len(drop)}')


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
    {'moments': resolve, 'render': render, 'chapters': chapters, 'attach': attach, 'sync': sync,
     'punch': punch, 'zoom': zoom}.get(mode, resolve)(cfg)
