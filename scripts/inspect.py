"""读粗剪草稿 → 资产清单 + 语密度 + project.json 骨架

用法：
  python inspect.py --draft "11月14日" --srt "D:/download/11月14日.srt" --out .
"""
import argparse, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V


def parse_srt(p):
    txt = open(p, encoding='utf-8-sig').read().replace('\r\n', '\n')
    out = []
    for b in re.split(r'\n\s*\n', txt.strip()):
        L = [l for l in b.split('\n') if l.strip()]
        if len(L) < 3:
            continue
        m = re.search(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)', L[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        out.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000,
                    g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                    ' '.join(L[2:]).strip()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--draft', required=True, help='粗剪草稿名（剪映草稿列表里显示的）')
    ap.add_argument('--srt', default=None, help='粗剪时间轴上的 SRT（剪映智能字幕导出）')
    ap.add_argument('--out', default='.', help='project.json 输出目录')
    a = ap.parse_args()

    cfg0 = {'draft_root': V.DEFAULT_ROOT, 'index_path': V.DEFAULT_IDX, 'dji_dll': None}
    # 允许在没有 project.json 的情况下先读 dll 路径
    guess = os.path.join(a.out, 'project.json')
    if os.path.exists(guess):
        cfg0 = json.load(open(guess, encoding='utf-8'))
        cfg0.setdefault('index_path', V.DEFAULT_IDX)
    if not cfg0.get('dji_dll'):
        cand = sorted((os.path.join(r, d, 'videoeditor.dll')
                       for r in [r'D:\Program Files\JianyingPro']
                       for d in (os.listdir(r) if os.path.isdir(r) else [])
                       if d.startswith('8.') or d.startswith('9.')), reverse=True)
        cand = [c for c in cand if os.path.exists(c)]
        if not cand:
            sys.exit('找不到 videoeditor.dll，请在 project.json 里填 dji_dll')
        cfg0['dji_dll'] = cand[0]

    d = V.load(a.draft, cfg0)
    mats = V.material_map(d)
    segs = V.main_segments(d)

    rows, total = [], 0.0
    for s in segs:
        v = mats.get(s.get('material_id'), {})
        p = v.get('path', '')
        if not p:
            continue
        tr, sr = s['target_timerange'], s.get('source_timerange') or s['target_timerange']
        dur = tr['duration'] / 1e6
        rows.append({'path': p, 'src_in': sr['start'] / 1e6,
                     'src_out': (sr['start'] + sr['duration']) / 1e6,
                     'tl_in': tr['start'] / 1e6, 'tl_out': (tr['start'] + tr['duration']) / 1e6,
                     'speed': s.get('speed', 1.0)})
        total += dur

    # 语密度：把粗剪时间轴的语音区间换算到源素材时间轴
    density = {}
    if a.srt:
        for t0, t1, body in parse_srt(a.srt):
            for r in rows:
                if r['tl_out'] <= t0 or r['tl_in'] >= t1 or r['speed'] > 1.05:
                    continue
                s0 = r['src_in'] + (max(t0, r['tl_in']) - r['tl_in']) * r['speed']
                s1 = r['src_in'] + (min(t1, r['tl_out']) - r['tl_in']) * r['speed']
                key = os.path.basename(r['path'])
                density.setdefault(key, []).append([round(s0, 2), round(s1, 2), body])
        for k in density:
            density[k].sort()

    files = {}
    for r in rows:
        k = os.path.basename(r['path'])
        f = files.setdefault(k, {'path': r['path'], 'used': 0.0, 'segments': 0})
        f['used'] += r['src_out'] - r['src_in']
        f['segments'] += 1

    inv = {
        'draft': a.draft,
        'duration': round(total, 2),
        'segments': len(rows),
        'sources': sorted(({'file': k, **v} for k, v in files.items()),
                          key=lambda x: -x['used']),
        'density': density,
        'rows': rows,
    }
    os.makedirs(os.path.join(a.out, 'work'), exist_ok=True)
    out = os.path.join(a.out, 'work', 'inventory.json')
    json.dump(inv, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    skel = os.path.join(a.out, 'project.json')
    if not os.path.exists(skel):
        json.dump({
            'name': a.draft,
            'draft_root': V.DEFAULT_ROOT,
            'index_path': V.DEFAULT_IDX,
            'dji_dll': cfg0['dji_dll'],
            'source_dir': os.path.dirname(rows[0]['path']) if rows else '',
            'srt_rough': a.srt or '',
            'fps': 30, 'width': 1920, 'height': 1080,
            'chapters': [], 'manual': {}, 'drop_text': [], 'keep_in_chapter': {},
            'brand': {'bg': '#F7EFE2', 'ink': '#1D1D1F', 'accent': '#C4622D'},
            'cover': {'title': '', 'series': '', 'kicker': '', 'foot': ''},
        }, open(skel, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    print(f'粗剪 {V.tc(total)}｜{len(rows)} 段｜{len(files)} 个素材')
    print(f'{"素材":<28}{"占用":>8}  段数')
    for f in sorted(files.items(), key=lambda x: -x[1]['used'])[:20]:
        print(f'{f[0]:<28}{f[1]["used"]:8.0f}s  {f[1]["segments"]}')
    print(f'\n→ {out}')
    print(f'→ {skel}（下一步手工填 chapters）')


if __name__ == '__main__':
    main()
