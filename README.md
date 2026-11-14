# vlog-talkcraft

把实拍 vlog 的**剪映粗剪草稿**做成精剪片：按语密度和故事线重排镜头、映射字幕、
加章节卡/逐句标签/暗场大字卡/景别变化，最后出竖横两张封面。

从 [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft) fork 出来，
保留它的卡片机制（108 张动效配方卡 + Remotion 渲染 + 透明通道叠加），
砍掉「口播稿 → 配音 → 整片生成」那条链路，换成**实拍素材 → 精剪 + 包装**。

差别在于：video-talkcraft 从文案生成画面，vlog-talkcraft 从**已有素材**里做取舍。

## 它解决什么

60 分钟的素材剪成 11 分钟，难点不是剪辑软件，是三件事：

1. **删什么** — 不是均匀缩水，是每段素材只留语密度最高的连续窗口
2. **故事线别断** — 自动选窗最容易从故事中段切进去，观众看不懂
3. **包装别单调** — 每句都要有画面响应，但新元素只在语义拍边界进场

## 使用

```
inspect.py  粗剪体检 + 语密度        → inventory.json + project.json
plan.py     章节预算 → 选窗          → cutlist.json + chapters.json
build.py    建精剪草稿
srtmap.py   字幕经源素材时间中转      → 精剪字幕.srt
fx.py       moments / render / attach / punch / zoom
cover.py    3:4 竖版 + 4:3 横版封面
finish.py   体检 + 版本号
```

详细流程见 [SKILL.md](SKILL.md)，方法见 [references/方法论.md](references/方法论.md)，
参数见 [references/包装手册.md](references/包装手册.md)，
坑见 [references/踩坑.md](references/踩坑.md)。

## 依赖

- 剪映 8.x（草稿加密，读写走 `videoeditor.dll`）
- Remotion 4.x + Node 18+
- ffmpeg

## 许可与致谢

卡片机制改编自 [video-talkcraft](https://github.com/Vincentwei1021/video-talkcraft)，
原作者采用 **PolyForm Noncommercial 1.0.0**：个人与教育用途免费，**商用需获得原作者授权**。

本仓库的脚本部分为原创，同样建议非商业使用；商用请自行重画卡片或联系原作者。
