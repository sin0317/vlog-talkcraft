"""从草稿读字幕 / 从两次字幕学错字表

  python subs.py export --draft "11月14日 精剪 v5"     # 把草稿文本轨导出成 SRT
  python subs.py learn  --old a.srt --new b.srt        # 比对两次字幕，产出 corrections.json

为什么要 export：用户在剪映里直接改字幕，改完的版本才是对的。
skill 应该读草稿，而不是让他再导一次 SRT。
"""
import argparse, difflib, json, os, re, sys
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


def from_draft(cfg, name):
    d = V.load(name, cfg)
    texts = {t['id']: t for t in d['materials'].get('texts', [])}
    rows = []
    for tr in d['tracks']:
        if tr['type'] != 'text':
            continue
        for s in tr['segments']:
            t = texts.get(s.get('material_id'))
            if not t:
                continue
            try:
                body = json.loads(t.get('content', '')).get('text', '')
            except Exception:
                body = t.get('content', '')
            body = body.replace('\n', ' ').strip()
            if not body:
                continue
            tm = s['target_timerange']
            rows.append((tm['start'] / 1e6, (tm['start'] + tm['duration']) / 1e6, body))
    rows.sort()
    return rows


def learn(old, new):
    """按起始时间配对，取文本不同的，生成最小替换对。"""
    pairs = {}
    for t, _, body in old:
        pairs[round(t, 1)] = body
    fixes = {}
    for t, _, body in new:
        o = pairs.get(round(t, 1))
        if o is None or o == body:
            continue
        sm = difflib.SequenceMatcher(None, o, body)
        ops = sm.get_opcodes()
        for k, (tag, i1, i2, j1, j2) in enumerate(ops):
            if tag == 'equal':
                continue
            # 带上前后各 2 个相同字做上下文，否则「饭→房」会把"吃饭"也改掉
            lo_i, lo_j = i1, j1
            if k > 0 and ops[k - 1][0] == 'equal':
                d = min(2, i1 - ops[k - 1][1], j1 - ops[k - 1][3])
                lo_i, lo_j = i1 - d, j1 - d
            hi_i, hi_j = i2, j2
            if k + 1 < len(ops) and ops[k + 1][0] == 'equal':
                d = min(2, ops[k + 1][2] - i2, ops[k + 1][4] - j2)
                hi_i, hi_j = i2 + d, j2 + d
            wrong, right = o[lo_i:hi_i], body[lo_j:hi_j]
            if len(wrong) >= 2 and wrong.strip() and wrong != right:
                fixes[wrong] = right
    # 长的优先，短的若与长的冲突就丢掉
    out = {}
    for k in sorted(fixes, key=len, reverse=True):
        if any(k in kk and fixes[k] == fixes[kk] and k != kk for kk in out):
            continue
        out[k] = fixes[k]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['export', 'learn'])
    ap.add_argument('--draft')
    ap.add_argument('--old')
    ap.add_argument('--new')
    ap.add_argument('--project', default=None)
    a = ap.parse_args()

    cfg = V.load_project(a.project)

    if a.mode == 'export':
        rows = from_draft(cfg, a.draft or cfg['name'])
        p = V.path(cfg, '草稿字幕.srt')
        with open(p, 'w', encoding='utf-8') as f:
            for i, (s, e, b) in enumerate(rows, 1):
                f.write(f'{i}\n{V.tc(s)} --> {V.tc(e)}\n{b}\n\n')
        print(f'导出 {len(rows)} 条 → {p}')
        return

    old = parse_srt(a.old) if a.old else parse_srt(V.path(cfg, '精剪字幕.srt'))
    new = parse_srt(a.new) if a.new else parse_srt(V.path(cfg, '草稿字幕.srt'))
    fixes = learn(old, new)
    p = V.path(cfg, 'corrections.json')
    prev = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    prev.update(fixes)
    json.dump(prev, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'学到 {len(fixes)} 处改字，累计 {len(prev)} 条 → {p}')
    for k, v in list(fixes.items())[:15]:
        print(f'  「{k}」→「{v}」')


if __name__ == '__main__':
    main()
