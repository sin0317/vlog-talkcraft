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
SNAP_MAX = 1.2   # 手工窗口最多补这么多秒；再长就切在句前，不留半句话


def units(file, inv):
    """字幕区间归一化：排序 + 并掉重叠。ASR 常输出相交的两条，不合并边界就有歧义。"""
    iv = sorted(inv['density'].get(file, []))
    out = []
    for s, e, _ in iv:
        if out and s <= out[-1][1] + GAP:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return [tuple(x) for x in out]


def phrases(file, inv):
    """把一句话一句话的单元并成"一口气"，返回 [(start, end)]。"""
    return units(file, inv)


def take(units, budget):
    """按时间顺序取整句，凑到预算。返回保留的 unit 下标。"""
    keep, used = [], 0.0
    for i, (s, e) in enumerate(units):
        ln = e - s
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

    # 每个窗口的 PRE+TAIL 是固定开销，窗口一多总量就虚胖。超预算就丢掉最短的窗口。
    def total(ws):
        return sum(w['out'] - w['in'] for w in ws)
    while len(merged) > 1 and total(merged) > budget * 1.10:
        merged.remove(min(merged, key=lambda w: w['out'] - w['in']))
    return merged


def snap(items, inv):
    """窗口边界吸附到句子边缘：只外扩、不内缩、不重排。

    手工窗口按画面挑，常切在句子中间。这里把边界补到最近的句沿，
    但绝不为了对齐句子而砍内容——多留零点几秒比丢半句话好。
    """
    out = []
    for it in items:
        fn = os.path.basename(it['path'])
        us = units(fn, inv)
        a, b = it['in'], it['out']
        for s, e in us:
            if s < a < e and (a - s) <= 3.0:
                a = s - PRE
            if s < b < e and (e - b) <= 3.0:
                b = e + TAIL
        out.append({**it, 'in': round(max(0.0, a), 3), 'out': round(max(b, a + 0.2), 3)})

    # 同一素材相邻两刀去重叠（顺序保持不变，只在两者之间开缝）
    for i in range(len(out) - 1):
        if out[i]['path'] == out[i + 1]['path'] and out[i]['out'] > out[i + 1]['in']:
            mid = round((out[i]['out'] + out[i + 1]['in']) / 2, 3)
            out[i]['out'] = out[i + 1]['in'] = mid
    return out


def enforce(cut, inv):
    """最后一道守门：任何窗口边界都不许落在一句话内部。

    前面几处逻辑都可能把边界推到句子中间（合并、去重叠、吸附），
    这里统一收口：落在句内的边界，挪到更近的那一侧句沿。
    """
    for c in cut:
        if (c.get('speed') or 1.0) > 1.05:
            continue
        fn = os.path.basename(c['path'])
        for a, b in units(fn, inv):
            # 只外扩、不内缩：宁可多留一点，也不为了对齐句子而砍掉内容
            if a < c['in'] < b and (c['in'] - a) <= 3.0:
                c['in'] = round(a - PRE, 3)
            if a < c['out'] < b and (b - c['out']) <= 3.0:
                c['out'] = round(b + TAIL, 3)
        c['in'] = max(0.0, c['in'])
        if c['out'] - c['in'] < 0.25:
            c['out'] = round(c['in'] + 0.25, 3)
    # 收重叠：只在同一素材的相邻两刀之间处理，且**不许改变章节顺序**
    for i in range(len(cut) - 1):
        if cut[i]['path'] == cut[i + 1]['path'] and cut[i]['out'] > cut[i + 1]['in']:
            mid = round((cut[i]['out'] + cut[i + 1]['in']) / 2, 3)
            cut[i]['out'] = cut[i + 1]['in'] = mid
    return cut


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
            if not ch.get('montage'):
                items = snap(items, inv)
        else:
            items = [{'path': src_of.get(w['file'], w['file']), 'in': w['in'],
                      'out': w['out'], 'speed': 1.0} for w in pick(ch, inv, files_dur)]

        got = sum((i['out'] - i['in']) / i['speed'] for i in items)
        cut += items
        marks.append({'name': name, 'first': len(cut) - len(items), 'count': len(items)})
        total += got
        print(f'{name:<16}{ch["target"]:7.1f}{got:8.1f}  {len(items)}')

    cut = enforce(cut, inv)
    cut = [c for c in cut if c['out'] - c['in'] > 0.15]
    json.dump(cut, open(V.path(cfg, 'cutlist.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    json.dump(marks, open(V.path(cfg, 'chapters.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'\n合计 {total:.1f}s = {V.tc(total, False)}｜{len(cut)} 个窗口')


if __name__ == '__main__':
    main()
