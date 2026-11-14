---
name: vlog-talkcraft
description: 把实拍 vlog 的剪映粗剪草稿做成精剪片——按语密度和故事线重排镜头、映射字幕、加章节卡/逐句标签/暗场大字卡/景别变化，最后出竖横两张封面。当用户给一个剪映粗剪草稿（+SRT）要求"精剪""包装""剪成几分钟""做封面"时使用。
---

# vlog-talkcraft

从 [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft) fork 出来的 **vlog 专用**版本。
保留它的卡片机制（108 张动效配方卡 + Remotion 渲染 + 透明通道叠加），
但砍掉"口播稿 → 配音 → 整片生成"那条链路，换成**实拍粗剪 → 精剪 + 包装**。

两者根本差别：video-talkcraft 从文案生成画面，vlog-talkcraft 从**已有素材**里做取舍。

---

## 输入 / 输出

**输入**
- 剪映粗剪草稿名（在剪映草稿列表里显示的名字）
- 粗剪时间轴上的 SRT（剪映 → 文本 → 智能字幕 → 导出）

**输出**
- 精剪草稿（新草稿，不动粗剪）
- `精剪字幕.srt`（已对齐新时间轴）
- `封面_1080x1440.png`（3:4 竖版）、`封面_1440x1080.png`（4:3 横版）

---

## 流程

所有命令在**工程目录**（放 project.json 的地方）执行。
`S=<skill根>/scripts`。

### 0. 体检环境
```bash
python $S/inspect.py --draft "粗剪草稿名" --srt "路径/粗剪.srt" --out .
```
产出 `inventory.json`（素材清单 + 每个素材的语密度）+ `project.json` 骨架。
先看素材占用排行——**占用高但语密度低的，就是要砍的地方**。

### 1. 定章节
手工编辑 `project.json` 的 `chapters`：有序、带目标时长和候选素材。

```json
"chapters": [
  {"name": "开场钩子", "target": 20, "files": ["假装刚进门.mp4", "到机场.mp4"]},
  {"name": "拆快递",   "target": 85, "files": ["快递开箱.mp4"]}
]
```
判断标准见 `references/方法论.md`。**不要按素材顺序平铺**——按故事线排，允许同一素材被拆到不同章节。

### 2. 选窗
```bash
python $S/plan.py
```
按 `target` 预算，在每个素材内部挑语密度最高的连续窗口（窗口起点对齐句子开头）。
产出 `cutlist.json` + `chapters.json`。

**必看一遍 `cutlist.json`**：自动选窗会切在故事中段。发现断裂就写 `manual` 覆盖：
```json
"manual": {"拆快递": [["快递开箱.mp4", 63.5, 78.0], ["快递开箱.mp4", 88.6, 100.8, 1.5]]}
```
（第 4 位是倍速，省略为 1.0）

### 3. 建精剪草稿
```bash
python $S/build.py --name "11月14日 精剪"
```
按 cutlist 重建主轨、沿用 BGM 平铺、写加密草稿并登记到剪映列表。

### 4. 字幕
```bash
python $S/srtmap.py
```
**必须走源素材时间中转**（不能按时间平移）：精剪删了大段，粗剪的每一秒在新轴上位置都不同。
剔除规则写在 project.json：`drop_text`（电视/广告词）、`keep_in_chapter`（某章只留特定句子）。

### 5. 包装
编辑 `project.json` 的 `moments` 和 `chapter_cards`，然后：
```bash
python $S/fx.py moments   # 锚点解析
python $S/fx.py render    # 渲透明动效（首次约 10 分钟 / 30 处）
python $S/fx.py attach    # 写入两条叠加轨
python $S/fx.py punch     # 按台词切推
python $S/fx.py zoom      # 景别交替
```
标签用**字幕原文做锚点**（`anchor`），不要写死时间——剪切一变时间就漂。
写法见 `references/包装手册.md`。

### 6. 封面
```bash
python $S/cover.py --from-draft 12.5      # 从成片某秒取帧
python $S/cover.py --frame "G:/insta/吃面.mp4" --at 7.3   # 或直接指定素材
```
文案在 `project.json` 的 `cover` 里。

### 7. 收尾
```bash
python $S/finish.py            # 体检：断点 / 缺失素材 / 字幕条数 / 封面
python $S/finish.py --bump "11月14日 精剪 v3"   # 体检通过再改版本号
```

---

## 硬规则（用户踩过的，别重犯）

1. **草稿名必须带版本号**（v2 / v3 …）。改名前先确认剪映已完全退出——否则目录被锁，改名直接 PermissionError。
2. **字幕文件名也带版本**。用户导错旧版字幕，表现就是"卡片和视频对不上"——字按旧轴走、画按新轴播。
3. **侧脸可以短暂出现，连续超过 3 秒就必须换掉**。换窗时保持窗口长度不变（只平移起点），否则总时长变化会让后面全部错位。
4. **不要用黑场当片头**。剪之前扫一遍素材的黑场区间（`ffmpeg signalstats` 看 YAVG）。
5. **标签不要全堆左下角**。`chip_positions` 里预设了 8 组位置/尺寸，轮换使用。
6. **封面用亮色底**，深色字。用户明确不要黑底。
7. **改 cutlist 后不要直接跑 plan.py**——它会重新生成、把手改全部覆盖。手工决定写进 `manual`。

---

## 目录

```
scripts/
  vlogcore.py   配置 / 加解密 / 读写草稿 / 索引
  inspect.py    粗剪体检 + 语密度
  plan.py       章节预算 + 选窗
  build.py      建精剪草稿
  srtmap.py     字幕映射
  fx.py         卡片 / 标签 / 推镜 / 景别
  cover.py      两版封面
  finish.py     体检 + 版本号
remotion/
  src/cards/    ChapterOverlay / Overlay / DimCard / Moment / Cover
  src/Root.tsx  ChapterCard · Moment · DimMoment · Cover34 · Cover43
references/
  方法论.md      怎么定章节、怎么选窗、怎么判断该删什么
  包装手册.md    卡片/标签/暗场/景别/封面的具体参数
  踩坑.md        剪映草稿操作的所有坑
```

## 依赖

- 剪映 8.x（草稿加密，读写走 `videoeditor.dll`，路径填在 project.json 的 `dji_dll`）
- Remotion 4.x + Node 18+（渲染动效与封面）
- ffmpeg（抽帧 / 探测 / 校验）

## 许可

卡片机制改编自 video-talkcraft（PolyForm Noncommercial 1.0.0）。
**个人/教育用途免费；商用需联系原作者授权**，或把卡片替换成自己重画的版本。
