"""粗剪 SRT → 精剪 SRT

三条原则：
1. **时间不能平移**——精剪删了大段素材，必须经源素材时间中转。
2. **不许静默丢字**——一句只要和保留窗口有交集就保留；映射后过短就撑到
   最短时长，而不是删掉。
3. **每句只出现一次**——一句话被切口分成两半时，取重叠更多的那半，
   文字保持完整（宁可字多停零点几秒，也不要丢字）。

最后产出《字幕覆盖报告.txt》，逐条说明哪些没进片子、为什么。

用法：python srtmap.py [project.json]
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

MIN_DUR = 0.30
MIN_HIT = 0.02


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


def apply_fix(body, fix, terms=None):
    """先套术语表（专有名词，全局替换），再套上下文改字（更保守）。"""
    for wrong, right in (terms or {}).items():
        body = body.replace(wrong, right)
    for wrong, right in (fix or {}).items():
        body = body.replace(wrong, right)
    return body


def main():
    cfg = V.load_project(sys.argv[1] if len(sys.argv) > 1 else None)
    rough = V.load(cfg['name'], cfg)
    mats = V.material_map(rough)
    rw = []
    for s in V.main_segments(rough):
        p = mats.get(s.get('material_id'), {}).get('path')
        if not p:
            continue
        tr, sr = s['target_timerange'], s.get('source_timerange') or s['target_timerange']
        rw.append({'path': p, 'tl_in': tr['start'] / 1e6, 'tl_out': (tr['start'] + tr['duration']) / 1e6,
                   'src_in': sr['start'] / 1e6, 'speed': s.get('speed', 1.0) or 1.0})

    cut = json.load(open(V.path(cfg, 'cutlist.json'), encoding='utf-8'))
    nw, cur = [], 0.0
    for c in cut:
        sp = c.get('speed', 1.0) or 1.0
        ln = (c['out'] - c['in']) / sp
        nw.append({'path': c['path'], 'a': c['in'], 'b': c['out'], 'ns': cur, 'ne': cur + ln, 'sp': sp})
        cur += ln

    fixp = V.path(cfg, 'corrections.json')
    fix = json.load(open(fixp, encoding='utf-8')) if os.path.exists(fixp) else {}

    terms = cfg.get('terms') or {}
    subs = parse_srt(cfg['srt_rough'])
    kept, lost, split = [], [], []

    for t0, t1, body in subs:
        body = apply_fix(body, fix, terms)
        pieces = []
        for r in rw:
            if r['tl_out'] <= t0 or r['tl_in'] >= t1 or r['speed'] > 1.05:
                continue
            a, b = max(t0, r['tl_in']), min(t1, r['tl_out'])
            sa = r['src_in'] + (a - r['tl_in']) * r['speed']
            sb = r['src_in'] + (b - r['tl_in']) * r['speed']
            for w in nw:
                if w['path'] != r['path'] or w['sp'] > 1.05:
                    continue
                x, y = max(sa, w['a']), min(sb, w['b'])
                if y - x <= MIN_HIT:
                    continue
                pieces.append({'s': w['ns'] + (x - w['a']) / w['sp'],
                               'e': w['ns'] + (y - w['a']) / w['sp'],
                               't': body, 'ov': y - x, 'need': sb - sa})
        if not pieces:
            lost.append((t0, body))
            continue
        pieces.sort(key=lambda p: -p['ov'])
        best = pieces[0]
        if best['ov'] < best['need'] - 0.05:
            split.append(body)
        kept.append(best)

    kept.sort(key=lambda x: x['s'])
    for i, m in enumerate(kept):
        if m['e'] - m['s'] < MIN_DUR:
            m['e'] = m['s'] + MIN_DUR
        if i + 1 < len(kept) and m['e'] > kept[i + 1]['s'] - 0.03:
            m['e'] = max(m['s'] + MIN_DUR, kept[i + 1]['s'] - 0.03)

    # 规则剔除（唯一允许丢的地方，全部记录）
    dropped = []
    for k in cfg.get('drop_text', []):
        rest = []
        for m in kept:
            if k in m['t']:
                dropped.append((f'drop_text:{k}', m))
            else:
                rest.append(m)
        kept = rest

    marks = json.load(open(V.path(cfg, 'chapters.json'), encoding='utf-8'))
    for ch_name, rule in (cfg.get('keep_in_chapter') or {}).items():
        mk = next((m for m in marks if m['name'] == ch_name), None)
        if not mk:
            continue
        a, b = nw[mk['first']]['ns'], nw[mk['first'] + mk['count'] - 1]['ne']
        rest = []
        for m in kept:
            mid = (m['s'] + m['e']) / 2
            if a <= mid <= b and not any(k.lower() in m['t'].lower() for k in rule.get('keep_any', [])):
                dropped.append((f'仅保留{ch_name}指定句', m))
            else:
                rest.append(m)
        kept = rest

    out_p = V.path(cfg, '精剪字幕.srt')
    with open(out_p, 'w', encoding='utf-8') as f:
        for i, m in enumerate(kept, 1):
            f.write(f'{i}\n{V.tc(m["s"])} --> {V.tc(m["e"])}\n{m["t"]}\n\n')

    rep = V.path(cfg, '字幕覆盖报告.txt')
    with open(rep, 'w', encoding='utf-8') as f:
        f.write(f'粗剪字幕 {len(subs)} 条\n进片 {len(kept)} 条\n')
        f.write(f'落在剪掉的素材里 {len(lost)} 条（正常）\n')
        f.write(f'被规则剔除 {len(dropped)} 条\n')
        f.write(f'被切口截断（文字保留、时间取长的一侧）{len(split)} 条\n')
        f.write('\n— 落在剪掉区 —\n')
        for t, b in lost:
            f.write(f'  {V.tc(t, False)}  {b}\n')
        if split:
            f.write('\n— 被截断 —\n' + ''.join(f'  {b}\n' for b in split))
        if dropped:
            f.write('\n— 规则剔除 —\n' + ''.join(f'  [{w}] {m["t"]}\n' for w, m in dropped))

    print(f'字幕 {len(subs)} 条 → 进片 {len(kept)}｜剪掉区 {len(lost)}｜截断 {len(split)}｜规则剔除 {len(dropped)}')
    print('→', out_p)
    print('→', rep)

    # 时间轴提醒：这里是按「计划时长」算的，剪映落草稿会把每段吸附到帧边界，
    # 倍速段误差逐段累积，12 分钟能差 1 秒以上 —— 必须再用 retime.py 校正一次。
    try:
        import retime as R
        pairs, plan = R.real_breaks(cfg)
        pairs = [p for p in pairs if p]
        if pairs:
            drift = R.warp(plan[-1]['pst'] + plan[-1]['pdu'], pairs) - (plan[-1]['pst'] + plan[-1]['pdu'])
            if abs(drift) > 0.08:
                print(f'⚠ 计划轴与草稿实际轴差 {drift:+.2f}s —— 跑 python retime.py 把字幕/标签搬过去')
    except Exception:
        pass


if __name__ == '__main__':
    main()
