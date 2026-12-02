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

**字幕来源二选一**
1. 外部 SRT（粗剪阶段导出的，最常用）
2. **上一版草稿里的文本轨**——用户可能在剪映里直接改过错字，那才是准的。
   用 `subs.py export --draft "…v5"` 读出来，再用 `subs.py learn` 把改动变成
   `corrections.json`，下次自动纠正。不要让他重复导 SRT。

**输出**
- 精剪草稿（新草稿，不动粗剪）
- `精剪字幕.srt`（已对齐新时间轴）
- `封面_1080x1440.png`（3:4 竖版）、`封面_1440x1080.png`（4:3 横版）

---

## 自进化（每次必做，别跳过）

机制细节见 `evolution/README.md`。核心是三步闭环：**开工前注入，收工后沉淀**。

### 开工：读经验

```bash
python $S/evolve.py digest --show-candidates
```

把输出当本次默认值：`已确认经验` 直接应用，`候选` 只作参考、不当规则。
与下面「硬规则」冲突时**硬规则赢**——经验不能推翻用户已经拍过的东西。

### 收工：记一笔，最多写 3 条

```bash
python $S/evolve.py record --run-id "1202-a" --minutes 11.4 --shots 68 --labels 47 \
    --reworks 1 --rating 4 --notes "开场改了两版"
python $S/evolve.py learn --text "开场用 3 秒内的动作镜头，不要空镜" \
    --tags 开场,节奏 --confidence 3 --evidence "2026-12-02 用户：开头太闷"
python $S/evolve.py stats
```

- `rating` 是用户对成片的 1–5 分（交付时问一句就行）。没有分数就看不出「变好」，只有笔记变多不算进化
- `learn` 每条必须带 `evidence`（run id 或用户原话）。**没有证据的总结一律不许写**
- 同一条结论再次被验证会自动 `hits+1`，满 2 次升级 `active`、参与下次注入
- 一次最多 3 条；被推翻的用 `demote --id Lxxx --reason "..."` 停用，保留可追溯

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

### 1.5 选曲与节拍（先定音乐，再剪）

```bash
python $S/music.py list --dir "D:/music"            # 候选曲
python $S/music.py analyze "D:/music/xxx.mp3"       # BPM + 拍点 → work/music.json
python $S/music.py match --cutlist work/cutlist.json  # 按平均镜长给建议 BPM
python $S/music.py beats --every 4                  # 每小节的时间点
```

`match` 的判据是「一个镜头 ≈ 整数小节」：平均镜长 10 秒时，4 小节对应约 93 BPM。
**先定曲再选窗**——反过来的话镜头长度已成定局，只能硬凑卡点。

曲子定下来后，在剪映里把它拖到**粗剪草稿**的音乐轨上（整条平铺即可），
`build.py` 建精剪时会自动沿用并平铺；不要在精剪草稿里手动加 BGM，重建就丢。

### 2. 选窗
```bash
python $S/plan.py
```
按 `target` 预算，在每个素材内部挑语密度最高的连续窗口（窗口起点对齐句子开头）。
产出 `cutlist.json` + `chapters.json`。

选窗的三道保险：
1. 字幕区间先**归一化**（ASR 常输出时间相交的两条，不合并边界就有歧义）
2. 按整句取，`PRE`/`TAIL` 留气口；相邻窗口间隔 <1.1s 合并
3. `enforce()` 最后收口：任何窗口边界都不许落在一句话内部，只外扩不内缩

手工窗口（`manual`）会被自动**吸附到句沿**，但最多补 1.2–3 秒——
超过就宁可切在句前，也不把一句长话整段拖进来。快剪章节标 `"montage": true` 可跳过吸附。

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
python $S/subs.py export --draft "上一版草稿名"   # 读草稿里的字幕（可选，但推荐）
python $S/subs.py learn --old 旧字幕.srt --new work/草稿字幕.srt   # 学改字
python $S/srtmap.py
```
**必须走源素材时间中转**（不能按时间平移）：精剪删了大段，粗剪的每一秒在新轴上位置都不同。

**不许静默丢字**：一句只要和保留窗口有交集就保留；映射后过短就撑到 0.30 秒，
而不是删掉。每次都会产出 `字幕覆盖报告.txt`，把"落在剪掉区"和"被规则剔除"的
逐条列出来——交付前必须看一眼这个报告，确认没有该在的字不见了。

剔除规则写在 project.json：`drop_text`（电视/广告词）、`keep_in_chapter`（某章只留特定句子）。
这两条是唯一允许丢字的地方，且都进报告。

**两层纠错**（用户改过的字，下次自动带上）：
- `terms` —— 专有名词，全局替换。例：`{"饭卡":"房卡","湖南":"河南"}`。
  同一个错字在不同句子里写法不同时，只有术语表能兜住。
- `corrections.json` —— 上下文改字，由 `subs.py learn` 自动学，更保守。

### 4b. 入镜检查（必做，别等成片被平台/观众看见）
私密空间（酒店房间、更衣、洗手台）的镜头，背景里常有**不该出镜的东西**：衣架上的内衣、
晾着的内裤、药品、快递面单、门牌号、路人正脸。逐条扫，别指望"应该没拍到"。

```bash
python $S/clean.py scan 快递开箱.mp4 假装刚进门.mp4      # 每 6 秒一帧的缩略图网格，逐格看
python $S/clean.py try "醒来身边没人.mp4" --at 32 --keep 0,0,0.78,0.78 --out t.png
python $S/clean.py apply                               # 按 project.json 的 cleans 生成并替换
```

两个模式，**优先 punch**：

| 模式 | 做法 | 什么时候用 |
|---|---|---|
| `punch` | 在 `keep` 区域内取最大的 16:9 窗口裁出来，再放大回原尺寸 | 目标物在画面边缘（最常见）。画面变紧但干净，观众看不出后期 |
| `blur` | 对 `rect` 区域高斯模糊 | 目标物在画面中央、裁不掉。一眼能看出是打码，只当兜底 |

坐标都是素材画面的归一化值 `[x0,y0,x1,y1]`。省略 `from/to` = 整条素材（时间码不变，最省事）；
只清一段就写 `from/to`，脚本会自动改片段内的源偏移。

**顺序不能乱**：`build.py` → `clean.py apply` → `srtmap.py` / `fx.py attach`。
重跑 `build.py` 会重建草稿，清过的引用要再 `apply` 一次。
`punch` 会把该段 `scale` 重置成 1.0（素材本身已经放大了），别让它再叠一层景别变化。

### 4c. 时间轴校正（必做，不然字幕越往后越偏）
```bash
python $S/retime.py          # 计划轴 → 草稿真实轴
python $S/retime.py --dry    # 只报偏移量
```

`plan.py` 算的每段时长是**理想值**，剪映落草稿时会把每段吸附到帧边界——倍速段尤其明显，
计划的 5.0 倍实际可能落成 4.85 倍。误差逐段累积，实测这条片子：

| 片内位置 | 01:00 | 05:00 | 09:00 | 11:40 |
|---|---|---|---|---|
| 偏移 | +0.17s | +0.56s | +1.04s | +1.33s |

不校正的表现就是用户说的「**字幕越往后越提前**」：开头还准，到中段差半秒，片尾差一秒多。
`retime.py` 按主轨真实段落建一张分段线性的时间映射，把**字幕文件 + 文本轨 + 标签轨 + 章节卡轨**
一起搬过去（主轨是基准，不动）。重复跑有指纹保护（`retime.json`），不会越校越偏。

顺序：`srtmap.py` 之后、`fx.py moments` 之前——标签锚在字幕文案上，字幕校正了标签才跟着对。

### 4d. 导出前复核（剪映保存过一次之后再跑）

`retime.py` 比的是**草稿里的真实时间轴**。但 `build.py` 刚写完草稿时每段还是精确的微秒值，
这时跑 retime 只会得到 0 偏移——真正的帧对齐发生在**剪映打开并保存草稿之后**。

所以顺序必须是：

1. `build.py` → `srtmap.py` → `fx.py attach / punch / zoom`
2. **在剪映里打开草稿、保存一次、完全退出**
3. `retime.py`（这次才有偏移可校）→ `finish.py` 看「时间轴漂移」

`finish.py` 会直接报漂移量和出现位置。**超过 0.3 秒不许导出**，否则片尾就是
「字幕和声音差一两秒」。另外**不要把整片合成复合片段**：一旦合成，主轨变成一整段，
retime 与漂移检查全部失效，只能回退到合成前的副本。

### 5. 包装
编辑 `project.json` 的 `moments` 和 `chapter_cards`，然后：
```bash
python $S/fx.py moments              # 锚点解析（自带去重 / 防叠 / 稳定版式）
python $S/fx.py chapters             # 章节卡单独渲（render 不含章节卡！）
python $S/fx.py render --jobs=4      # 渲透明动效，4 路并行（47 处约 6 分钟）
python $S/fx.py attach               # 首次：写入两条叠加轨
python $S/fx.py punch                # 按台词切推
python $S/fx.py zoom                 # 景别交替
```

**反复调标签时用 `sync`，不要重跑 `attach`**：
```bash
python $S/fx.py render --force --jobs=4   # 改了版式就整批重渲
python $S/fx.py sync                      # 按 moments.json 对齐已有的标签轨
```
`attach` 是"插入新轨"，跑两次就变两条标签轨、标签全叠一遍；`sync` 只改时间、补缺、删多余。

标签用**字幕原文做锚点**（`anchor`），不要写死时间——剪切一变时间就漂。
写法见 `references/包装手册.md`。

`resolve()` 会自动做四件事，不用手调：
1. **同句去重**：文案归一化（去语气词）后重复的标签跳过——「拍视频」和「拍个视频」只留一条。重复标签是噪音，不算密度。
2. **同轨不叠**：撞上已有窗口就后移 ≤1.02 秒对齐到下一句；要挪更远说明这句不值得单独占一条，直接丢。
3. **版式按 id 稳定分配**：`md5(id) % 位置表`，增删一条标签不会把全片版式重洗。
4. **撞章节卡让位**：标签自动推到章节卡结束后 0.2 秒。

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

### 8. 进化（必做）

```bash
python $S/evolve.py record --run-id "<日期-序号>" --minutes <时长> --shots <镜头数> --labels <标签数> \
    --reworks <改了几轮> --rating <1-5> --notes "<用户原话摘要>"
python $S/evolve.py learn --text "<这次学到的、可复用的判断>" --tags <标签> --confidence 3 \
    --evidence "<run-id 或用户原话>"
python $S/evolve.py stats      # 看趋势：评分在涨、返工在降，才算真的变好
```

交付时顺带问一句「这条片打几分、哪里最想改」，把分数和原话分别写进 `record` / `learn`。
跳过这一步，这个 skill 就永远停在今天。

---

## 硬规则（用户踩过的，别重犯）

1. **草稿名必须带版本号**（v2 / v3 …）。改名前先确认剪映已完全退出——否则目录被锁，改名直接 PermissionError。
2. **字幕文件名也带版本**。用户导错旧版字幕，表现就是"卡片和视频对不上"——字按旧轴走、画按新轴播。
3. **切口必须落在句子边界**。以字幕条为最小单位，绝不切开一句话；窗口尾部留 0.35 秒让最后一个字说完，头部留 0.15 秒不要吃掉起音。`plan.py` 已强制，跑完可以用切口语义检查（窗口不得部分相交于任一字幕）。
4. **不许静默丢字**。映射后过短就撑时长，不删条；只允许 `drop_text` / `keep_in_chapter` 剔除，且全部写进覆盖报告。
5. **侧脸可以短暂出现，连续超过 3 秒就必须换掉**。换窗时保持窗口长度不变（只平移起点），否则总时长变化会让后面全部错位。
6. **不要用黑场当片头**。剪之前扫一遍素材的黑场区间（`ffmpeg signalstats` 看 YAVG）。
7. **标签不要全堆左下角**，也不要把字渲小。`chip_positions` 预设 8 组位置/尺寸轮换；标签正文 58px、上方小字 34px（1080p 下字高约占画面 8%，这是用户能接受的下限，别再往下调）。
8. **封面用亮色底**，深色字。用户明确不要黑底。
9. **改 cutlist 后不要直接跑 plan.py**——它会重新生成、把手改全部覆盖。手工决定写进 `manual`。
10. **标签密度宁多不少**，但别重复。全片 11 分钟落在 45–50 处（≈每 15 秒一个）最舒服；稀疏区间用"空档扫描"找：按时间排 `moments.json`，相邻间隔 >28 秒的位置就是要补标签的地方。
11. **字幕不同步先查时间轴，别手动挪字幕**。整片越往后差得越多 = 帧对齐误差累积，跑 `retime.py` 一次解决；只有某一条错位才是那条的问题。
12. **房间/卫生间/更衣镜头必须过一遍入镜检查**。用户明确提过背景里出现内衣——这类东西一旦发出去就收不回。宁可画面紧一点（`punch` 裁掉），也别留模糊块占着画面。
13. **开工先 `evolve.py digest`，收工必须 `record` + `learn`**。跳过就等于这次白剪：经验不会自己长出来，下一支片还是从零开始猜。
14. **`evolution/` 不许覆盖硬规则**。它只补硬规则没覆盖的审美与节奏判断；两者冲突以硬规则为准。所有经验条目必须带证据，禁止无来源的"总结"。
15. **BGM 必须先行**。先 `music.py` 测 BPM、定曲，再选窗；曲子放进**粗剪**草稿的音乐轨，`build.py` 会自动沿用平铺。精剪草稿里手动加的 BGM 会在重建时丢失。
16. **章节卡不许全片一个色**。按时间顺序轮换 `THEMES` 六套主题（morning→late），冲突段落用 `conflict`，收尾用 `night/late`。标签 tone 也要混用（`w/ink/amber/red/blue/mint`），全片纯白胶囊就是"单调"。
17. **导出前必须让剪映保存过一次，再跑 `retime.py` + `finish.py`**。漂移 >0.3 秒不许导出；**不要把整片合成复合片段**——合成后主轨只剩一段，retime 和漂移检查全部失效（2026-12-02 实际踩过：用户导出的片尾字幕慢 1–2 秒）。

---

## 目录

```
scripts/
  vlogcore.py   配置 / 加解密 / 读写草稿 / 索引
  inspect.py    粗剪体检 + 语密度
  plan.py       章节预算 + 选窗
  build.py      建精剪草稿
  srtmap.py     字幕映射（产出覆盖报告）
  retime.py     把字幕/标签/章节卡从计划轴搬到草稿真实轴
  subs.py       从草稿读字幕 / 学错字表
  clean.py      入镜检查：推近重构 / 局部打码，替换回草稿
  music.py      选曲 / BPM / 拍点（先定音乐再剪）
  fx.py         卡片 / 标签 / 推镜 / 景别
  cover.py      两版封面
  finish.py     体检 + 版本号
  evolve.py     自进化：经验注入 / 交付记录 / 趋势统计
remotion/
  src/cards/    ChapterOverlay / Overlay / DimCard / Moment / Cover
  src/Root.tsx  ChapterCard · Moment · DimMoment · Cover34 · Cover43
evolution/
  README.md     自进化机制说明（状态机 / 为什么这样能变好）
  taste.md      长期口味（硬规则未覆盖的审美判断）
  lessons.json  经验条目（candidate → active → superseded）
  runs.jsonl    每次交付的量化记录 + 用户评分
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
