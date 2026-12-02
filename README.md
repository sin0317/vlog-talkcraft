# vlog-talkcraft

把实拍 vlog 的**剪映粗剪草稿**做成精剪片：按语密度和故事线重排镜头、映射字幕、
加章节卡/逐句标签/暗场大字卡/景别变化，最后出竖横两张封面。

从 [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft) fork 出来，
保留它的卡片机制（动效配方卡 + Remotion 渲染 + 透明通道叠加），
砍掉「口播稿 → 配音 → 整片生成」那条链路，换成**实拍素材 → 精剪 + 包装**。

差别在于：video-talkcraft 从文案生成画面，vlog-talkcraft 从**已有素材**里做取舍。

## 它解决什么

90 分钟的素材剪成 30 分钟，难点不是剪辑软件，是四件事：

1. **删什么** — 不是均匀缩水，是每段素材只留语密度最高的连续窗口
2. **故事线别断** — 自动选窗最容易从故事中段切进去，观众看不懂
3. **包装别单调** — 每句都要有画面响应，但新元素只在语义拍边界进场
4. **节拍别空** — 先定音乐、再按小节排镜头与卡片，不然包装再花也像 PPT

## 使用

```
inspect.py  粗剪体检 + 语密度           → inventory.json + project.json
music.py    选曲 / 测 BPM / 给拍点       → work/music.json（先做这一步）
plan.py     章节预算 → 选窗             → cutlist.json + chapters.json
build.py    建精剪草稿（自动沿用粗剪 BGM）
srtmap.py   字幕经源素材时间中转         → 精剪字幕.srt
clean.py    入镜检查：推近重构 / 打码
retime.py   计划轴 → 草稿真实轴
fx.py       moments / chapters / render / attach / punch / zoom
cover.py    3:4 竖版 + 4:3 横版封面
finish.py   体检 + 版本号
evolve.py   经验注入 / 交付记录 / 趋势
```

详细流程见 [SKILL.md](SKILL.md)，方法见 [references/方法论.md](references/方法论.md)，
参数见 [references/包装手册.md](references/包装手册.md)，
坑见 [references/踩坑.md](references/踩坑.md)。

## 两个设计选择

**BGM 是可选加分项，不是流程前提**。`music.py` 只做三件能验证的事：测 BPM、
按平均镜长给「一个镜头 ≈ 整数小节」的建议、输出小节/拍点供章节卡与标签对齐。
它听不出曲风、乐句和情绪，**做不到"跟着音乐剪"**；把每刀都吸到拍上还会切碎句子。
用户没给曲子就不加，`build.py` 照样出片。

**自进化**。`evolution/` 记三样东西：长期口味（`taste.md`）、带证据的经验条目
（`lessons.json`，`candidate → active → superseded` 状态机）、每次交付的量化指标
（`runs.jsonl`）。开工 `evolve.py digest` 注入，收工 `record` + `learn` 沉淀；
同一结论被第二次验证才升级，避免一次观察被当成规律。`stats` 直接给趋势——
评分涨没涨、返工降没降，只有笔记变多不算进化。

## 包装的可调项

- `chip_positions`：14 组位置/字号轮换（按 `md5(id)` 稳定分配，增删标签不会洗版）
- `chapter_cards[].theme`：六套「一天的光线」主题（morning / noon / conflict /
  dusk / night / late），从 `remotion/src/Root.tsx` 的 `THEMES` 拷贝
- 标签 tone：`w` 白胶囊、`ink` 墨黑、`amber` 数字、`red` 警示、`blue` 信息、`mint` 轻松

## 依赖

- 剪映 8.x（草稿加密，读写走 `videoeditor.dll`；Windows）
- Remotion 4.x + Node 18+（渲染动效与封面）
- ffmpeg（抽帧 / 探测 / 校验）
- Python 3.10+；BGM 测速需要 numpy

## 安装

把整个目录放进你的 Agent 技能目录即可（Claude Code / Codex / WorkBuddy 均为
`<skills>/vlog-talkcraft/`，需要 `SKILL.md` 在根）。首次渲染前：

```bash
cd remotion && npm install
```

## 已知限制

- 只支持 Windows 剪映（依赖 `videoeditor.dll` 解密草稿）
- 章节卡不会被 `fx.py render` 渲染，要单独跑 `fx.py chapters`
- `fx.py attach` 不幂等，重复执行会叠出第二条标签轨
- 自动选窗会切在故事中段，交付前必须过一遍 `cutlist.json`

## 许可与致谢

卡片机制改编自 [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft)，
原作者采用 **PolyForm Noncommercial 1.0.0**：个人与教育用途免费，**商用需获得原作者授权**。
因此本仓库整体沿用同一许可（见 [LICENSE](LICENSE)），不是 MIT / Apache。

用这个工具剪出来的视频归你自己，许可只约束工具本身。
