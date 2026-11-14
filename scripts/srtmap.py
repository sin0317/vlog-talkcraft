"""粗剪 SRT → 精剪 SRT（经源素材时间中转，保证字幕和画面对得上）

为什么不能直接按时间平移：精剪删掉了大段素材，粗剪时间轴上的每一秒
在新时间轴上的位置都不同。唯一可靠的做法是从粗剪段落解出"这句话在源素材的
哪个时刻"，再按新窗口反推新的时间码。

用法：python srtmap.py [project.json]
"""
import json, os, re, sys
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


def rough_windows(cfg):
    d = V.load(cfg['name'], cfg)
    mats = V.material_map(d)
    out = []
    for s in V.main_segments(d):
        p = mats.get(s.get('material_id'), {}).get('path')
        if not p:
            continue
        tr, sr = s['target_timerange'], s.get('source_timerange') or s['target_timerange']
        out.append({'path': p, 'tl_in': tr['start'] / 1e6, 'tl_out': (tr['start'] + tr['duration']) / 1e6,
                    'src_in': sr['start'] / 1e6, 'speed': s.get('speed', 1.0) or 1.0})
    return out


def new_windows(cfg):
    cut = json.load(open(V.path(cfg, 'cutlist.json'), encoding='utf-8'))
    ws, cur = [], 0.0
    for c in cut:
        sp = c.get('speed', 1.0) or 1.0
        ln = (c['out'] - c['in']) / sp
        ws.append({'path': c['path'], 'a': c['in'], 'b': c['out'], 'ns': cur, 'ne': cur + ln, 'sp': sp})
        cur += ln
    return ws, cur


def main():
    cfg = V.load_project()
    rough = rough_windows(cfg)
    new, total = new_windows(cfg)
    subs = parse_srt(cfg['srt_rough'])

    # 1) 粗剪时间 → 源素材区间
    parts = []
    for t0, t1, body in subs:
        for r in rough:
            if r['tl_out'] <= t0 or r['tl_in'] >= t1 or r['speed'] > 1.05:
                continue
            a, b = max(t0, r['tl_in']), min(t1, r['tl_out'])
            parts.append((r['path'], r['src_in'] + (a - r['tl_in']) * r['speed'],
                          r['src_in'] + (b - r['tl_in']) * r['speed'], body))

    # 2) 源素材区间 → 新时间轴
    out = []
    for p, sa, sb, body in parts:
        for w in new:
            if w['path'] != p or w['sp'] > 1.05:
                continue
            a, b = max(sa, w['a']), min(sb, w['b'])
            if b - a <= 0.10:
                continue
            out.append((w['ns'] + (a - w['a']) / w['sp'], w['ns'] + (b - w['a']) / w['sp'], body))
    out.sort()

    merged = []
    for st, en, body in out:
        if merged and body == merged[-1][2] and st - merged[-1][1] < 0.25:
            merged[-1] = (merged[-1][0], en, body)
        else:
            merged.append((st, en, body))

    # 3) 剔除：电视/短剧混入、广告词
    for k in cfg.get('drop_text', []):
        merged = [x for x in merged if k not in x[2]]

    # 4) 指定章节只保留匹配的句子（例如化妆快剪只留 "let's go"）
    for ch_name, rule in (cfg.get('keep_in_chapter') or {}).items():
        mk = next((m for m in json.load(open(V.path(cfg, 'chapters.json'), encoding='utf-8'))
                   if m['name'] == ch_name), None)
        if not mk:
            continue
        a = new[mk['first']]['ns']
        b = new[mk['first'] + mk['count'] - 1]['ne']
        kw = rule.get('keep_any', [])
        kept = []
        for x in merged:
            if a <= (x[0] + x[1]) / 2 <= b:
                if any(k.lower() in x[2].lower() for k in kw):
                    kept.append(x)
            else:
                kept.append(x)
        merged = kept

    merged = [x for x in merged if x[1] - x[0] >= 0.35]

    out_p = V.path(cfg, '精剪字幕.srt')
    with open(out_p, 'w', encoding='utf-8') as f:
        for i, (st, en, body) in enumerate(merged, 1):
            f.write(f'{i}\n{V.tc(st)} --> {V.tc(en)}\n{body}\n\n')
    print(f'字幕 {len(subs)} 条 → {len(merged)} 条，覆盖 {V.tc(total, False)}')
    print('→', out_p)


if __name__ == '__main__':
    main()
