"""按章节预算选窗 → cutlist.json + chapters.json

核心约束：**切口必须落在句子边界**。
- 以字幕条（一句话）为最小单位，绝不切开一条字幕
- 窗口尾部多留 TAIL 秒，让最后一个字的气口走完
- 只有间隔超过 GAP 的两句之间才允许剪断

依据：剪在字中间会吃掉尾音和吸气（auto-editor 的 margin 问题），
留 0.15–0.35 秒既不拖沓也不突兀。

用法：python plan.py [project.json]
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V

GAP = 0.55     # 两句间隔小于此值视为同一口气，不剪
TAIL = 0.35    # 句尾留白：让最后一个字说完
PRE = 0.15     # 句首前置：不要把起音切没
MERGE = 1.10   # 两个窗口间隔小于此值就并成一个：自然停顿要留着，不然像机关枪


def phrases(file, inv):
    """把一句话一句话的单元并成"一口气"，返回 [(start, end)]。"""
    iv = inv['density'].get(file, [])
    if not iv:
        return []
    out = []
    for s, e, _ in iv:
        if out and s - out[-1][1] <= GAP:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def take(units, budget):
    """按时间顺序取整句，凑到预算。返回保留的 unit 下标。"""
    keep, used = [], 0.0
    for i, (s, e) in enumerate(units):
        ln = e - s
        if ln > budget * 0.65 and keep:
            continue
        if used + ln > budget * 1.06:
            continue
        keep.append(i); used += ln
        if used >= budget * 0.92:
            break
    if used < budget * 0.80:
        for i, (s, e) in enumerate(units):
            if i in keep:
                continue
            ln = e - s
            if used + ln > budget * 1.06:
                continue
            keep.append(i); used += ln
            if used >= budget * 0.92:
                break
    return sorted(set(keep))


def pick(chapter, inv, files_dur):
    budget = chapter['target']
    files = chapter.get('files') or [f['file'] for f in inv['sources']]
    order = {}
    for r in inv['rows']:
        k = os.path.basename(r['path'])
        order[k] = min(order.get(k, 1e9), r['tl_in'])
    files = sorted(files, key=lambda f: order.get(f, 1e9))

    speech = {f: sum(e - s for s, e in phrases(f, inv)) for f in files}
    tot = sum(speech.values()) or 1.0

    windows = []
    for f in files:
        units = phrases(f, inv)
        if not units:
            continue
        for i in take(units, budget * (speech[f] / tot)):
            s, e = units[i]
            windows.append({'file': f, 'in': round(max(0.0, s - PRE), 3),
                            'out': round(min(files_dur.get(f, 1e9), e + TAIL), 3)})

    windows.sort(key=lambda w: (order.get(w['file'], 1e9), w['in']))
    merged = []
    for w in windows:
        if merged and merged[-1]['file'] == w['file'] and w['in'] - merged[-1]['out'] <= MERGE:
            merged[-1]['out'] = w['out']
        else:
            merged.append(dict(w))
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
        manual = (cfg.get('manual') or {}).get(name)
        if manual:
            items = []
            for t in manual:
                if len(t) < 3:
                    raise SystemExit(f'{name}: manual 需要 [文件, 入点, 出点(, 倍速)]')
                p = t[0]
                if not os.path.isabs(p):
                    p = next((v for k, v in src_of.items() if k == t[0]), t[0])
                items.append({'path': p, 'in': float(t[1]), 'out': float(t[2]),
                              'speed': float(t[3]) if len(t) > 3 else 1.0})
        else:
            items = [{'path': src_of.get(w['file'], w['file']), 'in': w['in'],
                      'out': w['out'], 'speed': 1.0} for w in pick(ch, inv, files_dur)]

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
