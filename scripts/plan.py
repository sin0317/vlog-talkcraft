"""按章节预算选窗 → cutlist.json + chapters.json

原则：不是均匀缩水，是每段素材内部只留语密度最高的连续窗口，
窗口起点对齐句子开头（不切在半句话中间）；章节内总时长贴合预算。

用法：python plan.py [project.json]
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

GAP = 0.8      # 语音间隔小于此值视为同一段说话
PAD = 0.25     # 窗口前后各留一点气口


def runs_for(source_file, inv):
    """把语音字幕并成连续说话段。"""
    iv = inv['density'].get(source_file, [])
    if not iv:
        return []
    runs = []
    for s, e, _ in iv:
        if runs and s - runs[-1][1] <= GAP:
            runs[-1][1] = max(runs[-1][1], e)
        else:
            runs.append([s, e])
    return runs


def pick(chapter, inv, files_dur):
    """按粗剪里的出现顺序，从前往后铺窗口，而不是按说话段长度挑。

    vlog 的叙事顺序比"信息量最大的段落"重要：先有铺垫再有高潮，
    打乱了观众就看不懂。
    """
    budget = chapter['target']
    files = chapter.get('files') or [f['file'] for f in inv['sources']]
    # 每个文件在粗剪里的出场顺序
    order = {}
    for r in inv['rows']:
        k = os.path.basename(r['path'])
        order[k] = min(order.get(k, 1e9), r['tl_in'])

    cands = []
    for f in files:
        for s, e in runs_for(f, inv):
            cands.append({'file': f, 'in': max(0, s - PAD), 'out': e + PAD,
                          '_k': (order.get(f, 1e9), s)})
    cands.sort(key=lambda c: c['_k'])

    # 从前往后取，跳过极短的口水段；预算不够再回头补
    keep, used, skipped = [], 0.0, []
    for c in cands:
        ln = c['out'] - c['in']
        if used + ln > budget * 1.05:
            skipped.append(c)
            continue
        if ln < 1.2 and used > budget * 0.4:
            skipped.append(c)
            continue
        keep.append(c); used += ln
        if used >= budget * 0.95:
            break
    if used < budget * 0.85:
        for c in sorted(skipped, key=lambda x: (x['_k'])):
            ln = c['out'] - c['in']
            if used + ln > budget * 1.05:
                continue
            keep.append(c); used += ln
            if used >= budget * 0.95:
                break

    picked = sorted(keep, key=lambda c: c['_k'])
    merged = []
    for c in picked:
        if merged and merged[-1]['file'] == c['file'] and c['in'] - merged[-1]['out'] <= 1.2:
            merged[-1]['out'] = c['out']
        else:
            merged.append({'file': c['file'], 'in': c['in'], 'out': c['out']})

    total = sum(m['out'] - m['in'] for m in merged)
    if total < budget * 0.95 and merged:
        k = min(budget / max(total, 0.1), 1.5)
        for m in merged:
            m['out'] = min(files_dur.get(m['file'], 1e9), m['in'] + (m['out'] - m['in']) * k)
    return merged


def main():
    cfg = V.load_project(sys.argv[1] if len(sys.argv) > 1 else None)
    inv = json.load(open(V.path(cfg, 'inventory.json'), encoding='utf-8'))
    files_dur = {f['file']: max(r['src_out'] for r in inv['rows']
                               if os.path.basename(r['path']) == f['file'])
                 for f in inv['sources']}
    src_of = {f['file']: f['path'] for f in inv['sources']}

    cut, marks, total = [], [], 0.0
    print(f'{"章节":<16}{"预算":>7}{"实际":>8}  窗口')
    for ch in cfg['chapters']:
        name = ch['name']
        manual = cfg.get('manual', {}).get(name)
        if manual:
            items = []
            for t in manual:
                if len(t) == 2:
                    raise SystemExit(f'{name}: manual 需要 [文件, 入点, 出点(, 倍速)]')
                p = t[0]
                if not os.path.isabs(p):
                    p = next((v for k, v in src_of.items() if k == t[0]), t[0])
                items.append({'path': p, 'in': float(t[1]), 'out': float(t[2]),
                              'speed': float(t[3]) if len(t) > 3 else 1.0})
        else:
            items = [{'path': src_of.get(w['file'], w['file']), 'in': round(w['in'], 3),
                      'out': round(w['out'], 3), 'speed': 1.0}
                     for w in pick(ch, inv, files_dur)]

        got = sum((i['out'] - i['in']) / i['speed'] for i in items)
        cut += items
        marks.append({'name': name, 'first': len(cut) - len(items), 'count': len(items)})
        total += got
        print(f'{name:<16}{ch["target"]:7.1f}{got:8.1f}  {len(items)}')

    cut = [c for c in cut if c['out'] - c['in'] > 0.15]
    json.dump(cut, open(V.path(cfg, 'cutlist.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(marks, open(V.path(cfg, 'chapters.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'\n合计 {total:.1f}s = {V.tc(total, False)}｜{len(cut)} 个窗口')


if __name__ == '__main__':
    main()
