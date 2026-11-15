"""把字幕 / 标签 / 章节卡从「计划时间」搬到「草稿真实时间」。

为什么需要：plan.py 算出来的每段时长是理想值，剪映落草稿时会把每段吸附到帧边界，
倍速段尤其明显（计划 5.0 倍，实际可能落成 4.85 倍）。误差逐段累积，12 分钟的片子
到片尾能差 1 秒以上——字幕越往后越提前，看起来就是"字幕不同步"。

主轨是基准（它本身就是真实时间），这一步只改叠在它上面的东西：文本轨、标签轨、章节卡轨。

  python retime.py            # 按 cutlist 与草稿实际段落做校正
  python retime.py --dry      # 只报告偏移量，不写
"""
import json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V


def _norm(p):
    """草稿里的素材可能是 clean.py 生成的 _cleanN.mp4，路径比对时归一化。"""
    return re.sub(r'_clean\d+(?=\.\w+$)', '', os.path.basename(p or ''))


def plan_breaks(cfg):
    cut = json.load(open(V.path(cfg, 'cutlist.json'), encoding='utf-8'))
    out, cur = [], 0.0
    for c in cut:
        sp = c.get('speed', 1.0) or 1.0
        ln = (c['out'] - c['in']) / sp
        out.append({'path': _norm(c['path']), 'pin': c['in'], 'pst': cur, 'pdu': ln, 'sp': sp})
        cur += ln
    return out


def _clean_offsets(cfg):
    """clean.py 处理过的素材，源偏移是相对清理文件起点的，比对时要加回 from。"""
    out = {}
    for i, spec in enumerate(cfg.get('cleans') or []):
        stem = os.path.splitext(os.path.basename(spec['source']))[0]
        out[f'{stem}_clean{i + 1}.mp4'] = spec.get('from') or 0.0
    return out


def real_breaks(cfg):
    """按主轨实际段落，给每个计划项找出真实起点与真实时长（一段可能被 punch 拆成几段）。"""
    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    ddir = V.draft_dir(cfg, draft['name'])
    d = V.read_json(cfg, os.path.join(ddir, 'draft_content.json'))
    mats = V.material_map(d)
    segs = V.main_segments(d)
    coff = _clean_offsets(cfg)
    rows = []
    for s in segs:
        m = mats[s['material_id']]
        base = os.path.basename(m.get('path') or '')
        add = coff.get(base, 0.0)          # 清理文件的源偏移要换算回原素材时间
        rows.append({'path': _norm(base), 'src': s['source_timerange']['start'] / 1e6 + add,
                     'st': s['target_timerange']['start'] / 1e6,
                     'du': s['target_timerange']['duration'] / 1e6})
    plan = plan_breaks(cfg)
    out, i = [], 0
    for k, p in enumerate(plan):
        if i >= len(rows):
            break
        r = rows[i]
        if r['path'] != p['path'] or abs(r['src'] - p['pin']) > 1.2:
            # 对不上就整体平移一个计划项，尽量继续
            out.append(None)
            continue
        st, acc = r['st'], 0.0
        j = i
        while j < len(rows) and rows[j]['path'] == p['path'] and acc < p['pdu'] - 0.02 \
                and abs(rows[j]['src'] - (p['pin'] + acc)) < 1.2:
            acc += rows[j]['du']
            j += 1
        out.append({'pst': p['pst'], 'pdu': p['pdu'], 'st': st, 'du': acc})
        i = j
    return out, plan


def warp(t, pairs):
    """分段线性：计划时间 → 真实时间。段内按真实/计划时长比例缩放。"""
    if not pairs:
        return t
    if t <= pairs[0]['pst']:
        return t + (pairs[0]['st'] - pairs[0]['pst'])
    for a in pairs:
        if t <= a['pst'] + a['pdu'] + 1e-6:
            k = a['du'] / a['pdu'] if a['pdu'] else 1.0
            return a['st'] + (t - a['pst']) * k
    last = pairs[-1]
    return last['st'] + last['du'] + (t - last['pst'] - last['pdu'])


def _sig(d):
    """主轨指纹：同样的主轨说明已经校正过，别重复平移（会越校越偏）。"""
    import hashlib
    mats = V.material_map(d)
    h = hashlib.md5()
    for s in V.main_segments(d):
        tr = s['target_timerange']
        h.update(f"{tr['start']}:{tr['duration']}:{_norm(mats[s['material_id']].get('path'))}".encode())
    return h.hexdigest()


def main():
    cfg = V.load_project()
    pairs, plan = real_breaks(cfg)
    pairs = [p for p in pairs if p]
    if not pairs:
        sys.exit('读不到主轨，先 build.py')
    off_end = warp(plan[-1]['pst'] + plan[-1]['pdu'], pairs) - (plan[-1]['pst'] + plan[-1]['pdu'])
    print(f'计划总长 {plan[-1]["pst"] + plan[-1]["pdu"]:.2f}s，片尾偏移 {off_end:+.2f}s')

    draft = json.load(open(V.path(cfg, 'draft.json'), encoding='utf-8'))
    ddir = V.draft_dir(cfg, draft['name'])
    p = os.path.join(ddir, 'draft_content.json')
    d = V.read_json(cfg, p)

    mark = V.path(cfg, 'retime.json')
    sig = _sig(d)
    if os.path.exists(mark):
        old = json.load(open(mark, encoding='utf-8'))
        if old.get('sig') == sig and '--force' not in sys.argv:
            print('  这条时间轴已经校正过，跳过（要重跑加 --force）')
            return

    moved = 0
    biggest = 0.0
    for t in d['tracks']:
        if t['type'] == 'video' and t is d['tracks'][0]:
            continue                                    # 主轨是基准，不动
        if t['type'] == 'audio':
            continue                                    # BGM 铺满，偏一点听不出来
        for s in t['segments']:
            tr = s['target_timerange']
            old = tr['start'] / 1e6
            new = round(warp(old, pairs), 3)
            if abs(new - old) > 0.004:
                tr['start'] = int(round(new * 1e6))
                moved += 1
                biggest = max(biggest, abs(new - old))
    print(f'  {moved} 个片段被校正，最大偏移 {biggest:+.2f}s')

    if '--dry' in sys.argv:
        return
    V.write_json(cfg, p, d)

    # 字幕文件同步校正（文本内容一个字都不动，只改时间码）
    sp = V.path(cfg, '精剪字幕.srt')
    txt = open(sp, encoding='utf-8').read().replace('\r\n', '\n')
    if not os.path.exists(V.path(cfg, '精剪字幕.plan.srt')):
        open(V.path(cfg, '精剪字幕.plan.srt'), 'w', encoding='utf-8').write(txt)

    def fmt(x):
        x = max(0.0, x)
        return f'{int(x//3600):02d}:{int(x%3600//60):02d}:{int(x%60):02d},{int(round((x%1)*1000)):03d}'

    out = []
    for block in re.split(r'\n\s*\n', txt.strip()):
        L = block.split('\n')
        if len(L) < 3:
            continue
        m = re.search(r'(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)', L[1])
        if not m:
            continue
        g = list(map(int, m.groups()))
        a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
        b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
        body = '\n'.join(L[2:])
        out.append(f'{len(out) + 1}\n{fmt(warp(a, pairs))} --> {fmt(warp(b, pairs))}\n{body}')
    open(sp, 'w', encoding='utf-8').write('\n\n'.join(out) + '\n')
    print(f'  字幕重写 {len(out)} 条 → {os.path.basename(sp)}（原时间轴备份 精剪字幕.plan.srt）')
    json.dump({'sig': sig, 'off_end': round(off_end, 3)},
              open(mark, 'w', encoding='utf-8'), ensure_ascii=False)


if __name__ == '__main__':
    main()
