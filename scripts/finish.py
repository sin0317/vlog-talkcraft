"""收尾：体检 + 版本号 + 交付清单

  python finish.py              # 只体检
  python finish.py --bump v3    # 体检后把草稿改名带版本号
"""
import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V


def _resolve(path, ddir):
    """剪映自己存过一次之后，草稿内素材会变成 ##_draftpath_placeholder_<id>_## 相对路径。"""
    if '##_draftpath_placeholder_' in path:
        return re.sub(r'##_draftpath_placeholder_[0-9A-Fa-f-]+_##', ddir.replace('\\', '/'), path)
    return path


def _drift(cfg, segs):
    """草稿实际时间轴 vs 计划时间轴（cutlist）的累计偏移。

    剪映打开草稿时会按帧边界重排每段时长，误差逐段累积，表现为
    「字幕/卡片越往后越偏」。这里只报数，不修；修要走 retime.py。
    返回 (最大偏移秒, 第几段, 是否可比)
    """
    cut_p = V.path(cfg, 'cutlist.json')
    if not os.path.exists(cut_p):
        return 0.0, 0, False
    cut = json.load(open(cut_p, encoding='utf-8'))
    if len(cut) != len(segs):
        return 0.0, 0, False          # 复合片段/手工增删，无法逐段比对
    plan, worst, at = 0.0, 0.0, 0
    for i, s in enumerate(segs):
        actual = s['target_timerange']['start'] / 1e6
        d = actual - plan
        if abs(d) > abs(worst):
            worst, at = d, i + 1
        plan += (cut[i]['out'] - cut[i]['in']) / cut[i].get('speed', 1.0)
    return worst, at, True


def check(cfg):
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    name = draft['name']
    ddir = V.draft_dir(cfg, name)
    d = V.read_json(cfg, os.path.join(ddir, 'draft_content.json'))
    mats = V.material_map(d)
    segs = V.main_segments(d)

    bad_gap, cur = 0, 0
    for s in segs:
        if s['target_timerange']['start'] != cur:
            bad_gap += 1
        cur = s['target_timerange']['start'] + s['target_timerange']['duration']

    # 只看视频轨：文本/贴纸素材没有 path，音频由视频素材自带
    miss = [mats[s['material_id']].get('path', '') for t in d['tracks'] if t['type'] == 'video'
            for s in t['segments']
            if not os.path.exists(_resolve(mats[s['material_id']].get('path', ''), ddir))]

    print(f'草稿 {name}')
    print(f'  时长 {V.tc(d["duration"]/1e6, False)}｜轨道 ' +
          ' / '.join(f'{t["type"]}{len(t["segments"])}' for t in d['tracks']))
    print(f'  主轨 {len(segs)} 段｜断点 {bad_gap}｜缺失素材 {len(miss)}')
    drift, at, ok = _drift(cfg, segs)
    if ok:
        flag = '✓' if abs(drift) < 0.3 else '✗ 会在片尾累积成字幕不同步'
        print(f'  时间轴漂移 {drift:+.2f}s（第 {at} 段）{flag}')
        if abs(drift) >= 0.3:
            print('    → 先完全退出剪映，跑 retime.py 再导出')
    else:
        print('  时间轴漂移：主轨与 cutlist 段数不一致（复合片段/手工编辑），无法核对')
    if miss:
        for m in miss[:5]:
            print('    ✗', m)
    srt = V.path(cfg, '精剪字幕.srt')
    if os.path.exists(srt):
        n = sum(1 for l in open(srt, encoding='utf-8') if ' --> ' in l)
        print(f'  字幕 {n} 条')
    for f in ('封面_1080x1440.png', '封面_1440x1080.png'):
        p = V.path(cfg, f)
        print(f'  {"✓" if os.path.exists(p) else "✗"} {f}')
    return bad_gap == 0 and not miss


def bump(cfg, new_name):
    if V.jianying_running():
        print('剪映正开着，无法改名（会被覆盖或锁目录）。请先完全退出。', file=sys.stderr)
        return 2
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    old = draft['name']
    old_dir, new_dir = V.draft_dir(cfg, old), V.draft_dir(cfg, new_name)
    if os.path.exists(new_dir):
        print('目标已存在:', new_dir, file=sys.stderr)
        return 3
    os.rename(old_dir, new_dir)

    # 草稿内的动效素材在 Resources/overlay 下，剪映会存成相对占位符；若仍是绝对路径则改写
    cp = os.path.join(new_dir, 'draft_content.json')
    d = V.read_json(cfg, cp)
    n = 0
    for v in d['materials'].get('videos', []):
        p = str(v.get('path', ''))
        if old_dir.replace('\\', '/') in p:
            v['path'] = p.replace(old_dir.replace('\\', '/'), new_dir.replace('\\', '/'))
            n += 1
    V.write_json(cfg, cp, d)

    mp = os.path.join(new_dir, 'draft_meta_info.json')
    if os.path.exists(mp):
        meta = V.read_json(cfg, mp)
        meta['draft_name'] = new_name
        meta['draft_fold_path'] = new_dir.replace('\\', '/')
        V.write_json(cfg, mp, meta)

    idx = cfg['index_path']
    if os.path.exists(idx):
        i = json.loads(open(idx, 'rb').read().decode('utf-8', 'ignore'))
        for x in i.get('all_draft_store', []):
            if os.path.normcase(x.get('draft_fold_path', '')) == os.path.normcase(old_dir):
                x.update({'draft_name': new_name, 'draft_fold_path': new_dir,
                          'draft_json_file': os.path.join(new_dir, 'draft_content.json'),
                          'draft_cover': os.path.join(new_dir, 'draft_cover.jpg')})
        open(idx, 'w', encoding='utf-8').write(json.dumps(i, ensure_ascii=False))

    draft['name'] = new_name
    json.dump(draft, open(V.path(cfg, 'draft.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print(f'改名 {old} → {new_name}（改写素材路径 {n} 处）')
    return 0


if __name__ == '__main__':
    cfg = V.load_project()
    ok = check(cfg)
    if '--bump' in sys.argv:
        sys.exit(bump(cfg, sys.argv[sys.argv.index('--bump') + 1]))
    sys.exit(0 if ok else 1)
