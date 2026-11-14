"""按 cutlist 重建主轨，产出新草稿文件夹（加密 + 登记）

用法：python build.py [project.json] [--name "新草稿名"]
"""
import copy, json, os, shutil, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

KEEP = ['draft_cover.jpg', 'draft_settings', 'draft.extra', 'draft_agency_config.json',
        'draft_agency_info.json', 'draft_virtual_store.json']


def nid():
    return str(uuid.uuid4()).upper()


def main():
    cfg = V.load_project()
    name = sys.argv[sys.argv.index('--name') + 1] if '--name' in sys.argv else cfg['name'] + ' 精剪'
    cut = json.load(open(V.path(cfg, 'cutlist.json'), encoding='utf-8'))

    src_dir = V.draft_dir(cfg, cfg['name'])
    d = V.read_json(cfg, os.path.join(src_dir, 'draft_content.json'))
    mats = d['materials']

    kinds = {}
    for k, v in mats.items():
        if isinstance(v, list):
            for x in v:
                if isinstance(x, dict) and 'id' in x:
                    kinds[x['id']] = k

    tpl = {}
    for s in V.main_segments(d):
        v = next((x for x in mats['videos'] if x['id'] == s.get('material_id')), None)
        if v and v.get('path'):
            tpl.setdefault(v['path'], s)

    new_segs, cursor, missing = [], 0, []
    for item in cut:
        path = item['path']
        t = tpl.get(path)
        if t is None:
            missing.append(path)
            continue
        seg = copy.deepcopy(t)
        seg['id'] = nid()

        vmat = copy.deepcopy(next(x for x in mats['videos'] if x['id'] == t['material_id']))
        vmat['id'] = nid()
        mats['videos'].append(vmat)
        seg['material_id'] = vmat['id']

        refs = []
        for r in seg.get('extra_material_refs', []):
            kind = kinds.get(r)
            obj = next((x for x in mats.get(kind, []) if x.get('id') == r), None) if kind else None
            if obj is None:
                continue
            c = copy.deepcopy(obj); c['id'] = nid()
            mats[kind].append(c)
            refs.append((kind, c['id']))
        seg['extra_material_refs'] = [r for _, r in refs]

        speed = float(item.get('speed', t.get('speed', 1.0) or 1.0))
        for kind, rid in refs:
            if kind == 'speeds':
                next(x for x in mats['speeds'] if x['id'] == rid)['speed'] = speed

        tin, tout = int(round(item['in'] * 1e6)), int(round(item['out'] * 1e6))
        seg['speed'] = speed
        seg['source_timerange'] = {'start': tin, 'duration': tout - tin}
        tgt = int(round((tout - tin) / speed))
        seg['target_timerange'] = {'start': cursor, 'duration': tgt}
        cursor += tgt
        new_segs.append(seg)

    if missing:
        print('!! 未找到素材模板:', sorted(set(missing))[:5], file=sys.stderr)

    d['tracks'][0]['segments'] = new_segs

    # BGM：沿用粗剪音轨，平铺覆盖全片（音量保持不变）
    bgm = next((t for t in d['tracks'][1:] if t['type'] == 'audio' and t['segments']), None)
    if bgm:
        base = bgm['segments'][0]
        amat = next(x for x in mats['audios'] if x['id'] == base['material_id'])
        full, vols = amat.get('duration', 0), base.get('volume', 0.21)
        segs, cur = [], 0
        while cur < cursor and full > 0:
            seg = copy.deepcopy(base); seg['id'] = nid()
            m2 = copy.deepcopy(amat); m2['id'] = nid(); mats['audios'].append(m2)
            seg['material_id'] = m2['id']
            rr = []
            for r in seg.get('extra_material_refs', []):
                kind = kinds.get(r)
                obj = next((x for x in mats.get(kind, []) if x.get('id') == r), None) if kind else None
                if obj is None:
                    continue
                c = copy.deepcopy(obj); c['id'] = nid(); mats[kind].append(c); rr.append(c['id'])
            seg['extra_material_refs'] = rr
            ln = min(full, cursor - cur)
            seg['source_timerange'] = {'start': 0, 'duration': ln}
            seg['target_timerange'] = {'start': cur, 'duration': ln}
            seg['volume'], seg['speed'] = vols, 1.0
            for rid in rr:
                o = next((x for x in mats['speeds'] if x['id'] == rid), None)
                if o:
                    o['speed'] = 1.0
            segs.append(seg); cur += ln
        bgm['segments'] = segs
        d['tracks'] = [d['tracks'][0], bgm]
    else:
        d['tracks'] = [d['tracks'][0]]

    d['duration'] = cursor

    # 落盘新草稿
    out = V.draft_dir(cfg, name)
    os.makedirs(os.path.join(out, 'Resources', 'overlay'), exist_ok=True)
    for n in KEEP:
        p = os.path.join(src_dir, n)
        if os.path.exists(p) and not os.path.exists(os.path.join(out, n)):
            (shutil.copytree if os.path.isdir(p) else shutil.copy2)(p, os.path.join(out, n))
    V.write_json(cfg, os.path.join(out, 'draft_content.json'), d)

    meta_p = os.path.join(out, 'draft_meta_info.json')
    meta = V.read_json(cfg, meta_p) if os.path.exists(meta_p) else {}
    meta.update({'draft_name': name, 'draft_fold_path': out.replace('\\', '/'),
                 'draft_root_path': cfg['draft_root'], 'draft_id': meta.get('draft_id', nid())})
    V.write_json(cfg, meta_p, meta)
    V.register(cfg, name)

    json.dump({'name': name, 'dir': out}, open(V.path(cfg, 'draft.json'), 'w', encoding='utf-8'),
              ensure_ascii=False)
    print(f'新草稿 → {name}')
    print(f'时长 {cursor/1e6:.2f}s = {V.tc(cursor/1e6, False)}，段数 {len(new_segs)}')


if __name__ == '__main__':
    main()
