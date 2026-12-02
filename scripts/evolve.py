#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""vlog-talkcraft 自进化机制。

三条命令构成闭环：
  digest   开工前注入经验（只出 active / 高置信，控制 token）
  record   收工记一次交付（可量化指标 + 用户反馈）
  learn    把这次学到的东西写成候选条目（带证据，不凭空总结）

辅助：promote / demote / list / stats / validate

数据都在 <skill>/evolution/ 下，随技能一起走，可 git diff 审阅。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVO = os.path.join(ROOT, "evolution")
LESSONS = os.path.join(EVO, "lessons.json")
RUNS = os.path.join(EVO, "runs.jsonl")
TASTE = os.path.join(EVO, "taste.md")

PROMOTE_HITS = 2          # 候选被第二次验证才升级
PROMOTE_CONF = 3
MAX_DIGEST = 12           # 注入上限，防止经验越积越吵
STALE_DAYS = 120          # 太久没被验证的 active 降权


def _today() -> str:
    return date.today().isoformat()


def _load_lessons() -> dict:
    if not os.path.exists(LESSONS):
        return {"version": 1, "lessons": []}
    with open(LESSONS, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_lessons(d: dict) -> None:
    os.makedirs(EVO, exist_ok=True)
    tmp = LESSONS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, LESSONS)


def _norm(text: str) -> str:
    return re.sub(r"[\s，。、；：！？,.;:!?（）()【】\[\]「」\"'`]", "", text).lower()


def _next_id(lessons: list) -> str:
    nums = [int(m.group(1)) for x in lessons if (m := re.match(r"L(\d+)$", x.get("id", "")))]
    return "L%03d" % (max(nums) + 1 if nums else 1)


def _days_since(iso: str) -> int:
    try:
        return (date.today() - date.fromisoformat(iso)).days
    except Exception:
        return 0


def cmd_learn(a) -> int:
    d = _load_lessons()
    lessons = d["lessons"]
    key = _norm(a.text)
    if not key:
        print("空内容，拒绝写入", file=sys.stderr)
        return 2

    # 同一结论重复出现 = 一次独立验证，hits+1，够数就升级
    for x in lessons:
        if _norm(x["text"]) == key and x["status"] != "superseded":
            x["hits"] = x.get("hits", 1) + 1
            x["last_seen"] = _today()
            x.setdefault("evidence", []).extend(a.evidence or [])
            x["evidence"] = x["evidence"][-6:]
            if x["status"] == "candidate" and x["hits"] >= PROMOTE_HITS and x["confidence"] >= PROMOTE_CONF:
                x["status"] = "active"
                x["promoted"] = _today()
            _save_lessons(d)
            print("命中已有条目 %s，hits=%d，status=%s" % (x["id"], x["hits"], x["status"]))
            return 0

    item = {
        "id": _next_id(lessons),
        "text": a.text.strip(),
        "tags": [t.strip() for t in (a.tags or "").split(",") if t.strip()],
        "confidence": max(1, min(5, a.confidence)),
        "hits": 1,
        "status": "candidate",
        "created": _today(),
        "last_seen": _today(),
        "evidence": (a.evidence or [])[-6:],
    }
    lessons.append(item)
    _save_lessons(d)
    print("新增候选 %s（confidence=%d，需要再被验证 %d 次才升级）" % (item["id"], item["confidence"], PROMOTE_HITS - 1))
    return 0


def cmd_promote(a) -> int:
    d = _load_lessons()
    for x in d["lessons"]:
        if x["id"] == a.id:
            x["status"] = "active"
            x["confidence"] = max(PROMOTE_CONF, x.get("confidence", 1))
            x["promoted"] = _today()
            x["last_seen"] = _today()
            _save_lessons(d)
            print("已升级 %s → active" % a.id)
            return 0
    print("找不到 %s" % a.id, file=sys.stderr)
    return 2


def cmd_demote(a) -> int:
    d = _load_lessons()
    for x in d["lessons"]:
        if x["id"] == a.id:
            x["status"] = "superseded"
            x["superseded_by"] = a.reason or ""
            x["last_seen"] = _today()
            _save_lessons(d)
            print("已停用 %s（保留记录，可追溯）" % a.id)
            return 0
    print("找不到 %s" % a.id, file=sys.stderr)
    return 2


def cmd_list(a) -> int:
    d = _load_lessons()
    rows = d["lessons"]
    if a.status:
        rows = [x for x in rows if x["status"] == a.status]
    if not rows:
        print("（空）")
        return 0
    for x in rows:
        print("%s [%s conf=%d hits=%d] %s" % (x["id"], x["status"], x["confidence"], x.get("hits", 1), x["text"][:90]))
        if x.get("tags"):
            print("    tags: %s | 最近验证: %s" % (",".join(x["tags"]), x.get("last_seen", "-")))
    return 0


def _taste_brief(text: str) -> str:
    """只取「## 已确认」段落里的实条目，去掉标题、引用、占位，控制注入体积。"""
    lines, out, on = text.splitlines(), [], False
    for ln in lines:
        s = ln.strip()
        if s.startswith("## 已确认"):
            on = True
            continue
        if on and s.startswith("## "):
            break
        if on and s and not s.startswith(">") and not s.startswith("（待") and s != "-":
            out.append(s)
    return "\n".join(out).strip()


def cmd_digest(a) -> int:
    taste = ""
    if os.path.exists(TASTE):
        with open(TASTE, "r", encoding="utf-8") as f:
            taste = _taste_brief(f.read())

    d = _load_lessons()
    active = [x for x in d["lessons"] if x["status"] == "active"]
    # 过期未验证的降权：排序时压后，不删除（可能仍是有效的长期偏好）
    active.sort(key=lambda x: (x.get("confidence", 1) - (1 if _days_since(x.get("last_seen", "")) > STALE_DAYS else 0),
                               x.get("last_seen", "")), reverse=True)
    picked = active[: a.max]

    out = []
    out.append("<!-- evolve digest %s | active=%d 注入=%d -->" % (_today(), len(active), len(picked)))
    if taste:
        out.append("### 用户口味（长期，最高优先）")
        out.append(taste)
    if picked:
        out.append("### 已确认经验（active）")
        for x in picked:
            out.append("- [%s] %s" % (x["id"], x["text"]))
    if a.show_candidates:
        cand = [x for x in d["lessons"] if x["status"] == "candidate"]
        if cand:
            out.append("### 待验证候选（可参考，不要当规则）")
            for x in cand[:6]:
                out.append("- [%s] %s" % (x["id"], x["text"]))
    print("\n".join(out))
    return 0


def cmd_record(a) -> int:
    os.makedirs(EVO, exist_ok=True)
    rec = {
        "run": a.run_id or datetime.now().strftime("%Y%m%d-%H%M"),
        "date": _today(),
        "project": a.project or "",
        "minutes": a.minutes,
        "shots": a.shots,
        "labels": a.labels,
        "retime_offset": a.retime_offset,
        "reworks": a.reworks,
        "rating": a.rating,
        "notes": a.notes or "",
    }
    if a.minutes and a.shots:
        rec["avg_shot_len"] = round(a.minutes * 60.0 / a.shots, 2)
    if a.minutes and a.labels:
        rec["labels_per_min"] = round(a.labels / a.minutes, 2)
    with open(RUNS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print("已记录 run=%s" % rec["run"])
    return 0


def _read_runs() -> list:
    if not os.path.exists(RUNS):
        return []
    out = []
    with open(RUNS, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def cmd_stats(a) -> int:
    runs = _read_runs()
    if not runs:
        print("还没有交付记录。每次收工跑 record，才能看出有没有变好。")
        return 0
    print("共 %d 次交付（最近 8 次）" % len(runs))
    print("%-16s %6s %6s %8s %8s %5s %4s" % ("run", "分钟", "镜头", "平均镜长", "标签/分", "返工", "评分"))
    for r in runs[-8:]:
        print("%-16s %6s %6s %8s %8s %5s %4s" % (
            r.get("run", "-")[:16], r.get("minutes", "-"), r.get("shots", "-"),
            r.get("avg_shot_len", "-"), r.get("labels_per_min", "-"),
            r.get("reworks", "-"), r.get("rating", "-")))
    rated = [r for r in runs if r.get("rating")]
    if len(rated) >= 2:
        half = len(rated) // 2
        early = sum(r["rating"] for r in rated[:half]) / half
        late = sum(r["rating"] for r in rated[half:]) / (len(rated) - half)
        print("\n评分趋势：前 %d 次均分 %.2f → 后 %d 次均分 %.2f（%s）" % (
            half, early, len(rated) - half, late, "变好" if late > early else "未改善"))
    rw = [r["reworks"] for r in runs if r.get("reworks") is not None]
    if len(rw) >= 2:
        print("返工轮次：最近 %s（历史均值 %.1f）" % (rw[-1], sum(rw) / len(rw)))
    return 0


def cmd_validate(a) -> int:
    d = _load_lessons()
    bad = 0
    ids = set()
    for x in d["lessons"]:
        for k in ("id", "text", "status", "confidence"):
            if k not in x:
                print("条目缺字段 %s: %s" % (k, x.get("id")), file=sys.stderr)
                bad += 1
        if x["id"] in ids:
            print("重复 id: %s" % x["id"], file=sys.stderr)
            bad += 1
        ids.add(x["id"])
        if x["status"] not in ("candidate", "active", "superseded"):
            print("非法 status: %s" % x["status"], file=sys.stderr)
            bad += 1
        if x["status"] != "superseded" and not x.get("evidence"):
            print("警告：%s 没有证据链（应是用户原话或 run id）" % x["id"], file=sys.stderr)
    print("校验完成：%d 条，问题 %d 个" % (len(d["lessons"]), bad))
    return 0 if bad == 0 else 1


def main() -> int:
    p = argparse.ArgumentParser(description="vlog-talkcraft 自进化")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("digest", help="开工前打印要注入的经验")
    g.add_argument("--max", type=int, default=MAX_DIGEST)
    g.add_argument("--show-candidates", action="store_true")
    g.set_defaults(func=cmd_digest)

    r = sub.add_parser("record", help="收工记录一次交付")
    r.add_argument("--run-id")
    r.add_argument("--project")
    r.add_argument("--minutes", type=float)
    r.add_argument("--shots", type=int)
    r.add_argument("--labels", type=int)
    r.add_argument("--retime-offset", type=float, dest="retime_offset")
    r.add_argument("--reworks", type=int)
    r.add_argument("--rating", type=int, choices=[1, 2, 3, 4, 5])
    r.add_argument("--notes")
    r.set_defaults(func=cmd_record)

    l = sub.add_parser("learn", help="写入候选经验（必须带证据）")
    l.add_argument("--text", required=True)
    l.add_argument("--tags")
    l.add_argument("--confidence", type=int, default=2)
    l.add_argument("--evidence", action="append")
    l.set_defaults(func=cmd_learn)

    pr = sub.add_parser("promote", help="手动升级为 active")
    pr.add_argument("id")
    pr.set_defaults(func=cmd_promote)

    de = sub.add_parser("demote", help="停用一条（保留记录）")
    de.add_argument("id")
    de.add_argument("--reason")
    de.set_defaults(func=cmd_demote)

    ls = sub.add_parser("list", help="列条目")
    ls.add_argument("--status", choices=["candidate", "active", "superseded"])
    ls.set_defaults(func=cmd_list)

    st = sub.add_parser("stats", help="看趋势")
    st.set_defaults(func=cmd_stats)

    va = sub.add_parser("validate", help="校验数据文件")
    va.set_defaults(func=cmd_validate)

    a = p.parse_args()
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
