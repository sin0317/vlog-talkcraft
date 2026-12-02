#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""BGM：选曲 → 测速 → 按节拍排布。

  python music.py list --dir "D:/download"        # 列出候选曲（时长/大小）
  python music.py analyze "D:/download/x.mp3"     # BPM + 节拍点 + 时长 → work/music.json
  python music.py match --cutlist work/cutlist.json   # 按剪辑密度推荐 BPM 区间
  python music.py beats --every 2                  # 打印每 2 拍的时间点（贴章节卡/卡点用）

设计前提：剪映的音频轨由 build.py 从**粗剪草稿**沿用平铺。
所以选好曲子后，要在剪映里把它拖到粗剪草稿的音乐轨上，再跑 build.py。
本脚本只负责「选什么曲、卡在哪一拍」，不写草稿，避免动坏音轨。
"""
from __future__ import annotations

import argparse
import array
import json
import math
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vlogcore as V  # noqa: E402

AUDIO_EXT = (".mp3", ".m4a", ".wav", ".flac", ".aac", ".ogg", ".wma")


def _ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG_BIN", "ffmpeg")


def decode_mono(path: str, sr: int = 22050):
    """ffmpeg 解成单声道 s16，返回 (array('h'), sample_rate)。"""
    cmd = [_ffmpeg_bin(), "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
           "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg 解码失败：" + r.stderr.decode("utf-8", "ignore")[-200:])
    a = array.array("h")
    a.frombytes(r.stdout[: len(r.stdout) // 2 * 2])
    return a, sr


def duration_of(path: str) -> float:
    r = subprocess.run([_ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float((r.stdout or "0").strip() or 0)
    except ValueError:
        return 0.0


def _ffprobe_bin() -> str:
    return os.environ.get("FFPROBE_BIN", "ffprobe")


def analyze(path: str, sr: int = 22050) -> dict:
    samples, sr = decode_mono(path, sr)
    win, hop = 1024, 512
    if len(samples) < win * 8:
        raise RuntimeError("音频太短")
    env = []
    for i in range(0, len(samples) - win, hop):
        block = samples[i:i + win]
        s = 0
        for v in block[::4]:           # 抽样降开销
            s += v * v
        env.append(math.sqrt(s / max(1, len(block[::4]))))
    # 起音强度：正向差分 + 平滑
    onset = [max(0.0, env[i] - env[i - 1]) for i in range(1, len(env))]
    if not onset:
        raise RuntimeError("无法计算起音")
    fps = sr / hop
    med = sorted(onset)[len(onset) // 2] or 1e-9
    onset = [min(8.0, x / med) for x in onset]

    # 自相关估 BPM（60–180）
    lo, hi = int(fps * 60 / 180), int(fps * 60 / 60)
    best, best_lag = 0.0, lo
    for lag in range(lo, min(hi, len(onset) // 2)):
        c = 0.0
        for i in range(len(onset) - lag):
            c += onset[i] * onset[i + lag]
        c /= (len(onset) - lag)
        if c > best:
            best, best_lag = c, lag
    bpm = 60.0 * fps / best_lag

    # 节拍点：按 BPM 网格在起音上找局部峰
    beat = 60.0 / bpm
    beats, t = [], 0.0
    total = len(samples) / sr
    while t < total:
        i = int(t * fps)
        lo_i, hi_i = max(0, i - 3), min(len(onset), i + 4)
        if lo_i < hi_i and max(onset[lo_i:hi_i]) > 1.0:
            beats.append(round(t, 3))
        t += beat
    energy = sum(env) / len(env) if env else 0.0
    return {"file": path, "duration": round(total, 2), "bpm": round(bpm, 1),
            "beat_interval": round(beat, 4), "beats": beats[:4000],
            "onset_energy": round(energy, 1)}


def cmd_list(a) -> int:
    root = a.dir or os.path.expanduser("~")
    rows = []
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if fn.lower().endswith(AUDIO_EXT):
                p = os.path.join(dp, fn)
                rows.append((duration_of(p), p))
        if len(rows) > 400:
            break
    rows.sort(reverse=True)
    for d, p in rows[: a.limit]:
        m, s = divmod(int(d), 60)
        print("%d:%02d  %s" % (m, s, p))
    print("共 %d 个音频文件" % len(rows))
    return 0


def _cache_path() -> str:
    return os.path.join(os.getcwd(), "work", "music.json")


def cmd_analyze(a) -> int:
    info = analyze(a.file)
    p = _cache_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    prev = {}
    if os.path.exists(p):
        try:
            prev = json.load(open(p, encoding="utf-8"))
        except Exception:
            prev = {}
    prev[os.path.basename(a.file)] = info
    json.dump(prev, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("BPM %.1f｜时长 %d:%02d｜节拍点 %d 个 → %s" % (
        info["bpm"], *divmod(int(info["duration"]), 60), len(info["beats"]), p))
    return 0


def cmd_match(a) -> int:
    cut = json.load(open(a.cutlist, encoding="utf-8"))
    total = sum(i["out"] - i["in"] for i in cut) or 1
    avg = total / len(cut)
    print("平均镜长 %.1f 秒（%.1f 刀/分钟）" % (avg, len(cut) / (total / 60.0)))
    # 镜头落在整数小节上最自然：一拍 4 分音符，一小节 4 拍
    ideas = []
    for bars in (1, 2, 4, 8):
        bpm = 60.0 * bars * 4 / avg
        if 70 <= bpm <= 140:
            ideas.append((bars, bpm))
    if ideas:
        print("建议 BPM（让一个镜头 ≈ 整数小节）：" +
              "；".join("%d 小节→%.0f" % (b, m) for b, m in ideas))
    cache = _cache_path()
    if os.path.exists(cache):
        data = json.load(open(cache, encoding="utf-8"))
        if data:
            print("\n已测过的曲子：")
            for name, v in sorted(data.items(), key=lambda kv: kv[1]["bpm"]):
                ok = "✓" if ideas and any(abs(v["bpm"] - m) <= 6 for _, m in ideas) else " "
                print("  %s %.1f BPM  %d:%02d  %s" % (ok, v["bpm"], *divmod(int(v["duration"]), 60), name))
    return 0


def cmd_beats(a) -> int:
    cache = _cache_path()
    data = json.load(open(cache, encoding="utf-8"))
    if not data:
        print("先跑 analyze", file=sys.stderr)
        return 2
    key = a.file or next(iter(data))
    beats = data[key]["beats"][:: a.every]
    for b in beats[: a.limit]:
        print("%d:%05.2f" % divmod(b, 60))
    print("（%s，每 %d 拍一个点，共 %d 个）" % (key, a.every, len(beats)))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="vlog-talkcraft BGM 选曲与节拍")
    sub = p.add_subparsers(dest="cmd", required=True)

    l = sub.add_parser("list", help="列出目录里的音频")
    l.add_argument("--dir")
    l.add_argument("--limit", type=int, default=30)
    l.set_defaults(func=cmd_list)

    an = sub.add_parser("analyze", help="测 BPM 与节拍点")
    an.add_argument("file")
    an.set_defaults(func=cmd_analyze)

    m = sub.add_parser("match", help="按剪辑密度给 BPM 建议")
    m.add_argument("--cutlist", default="work/cutlist.json")
    m.set_defaults(func=cmd_match)

    b = sub.add_parser("beats", help="打印节拍点时间")
    b.add_argument("--file")
    b.add_argument("--every", type=int, default=2)
    b.add_argument("--limit", type=int, default=40)
    b.set_defaults(func=cmd_beats)

    a = p.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
