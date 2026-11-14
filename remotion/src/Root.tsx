import React from "react";
import { Composition } from "remotion";
import { ChapterOverlay, CARD_FRAMES, OVERLAY_W, OVERLAY_H, FPS, ChapterTheme } from "./cards/ChapterOverlay";
import { Moment } from "./cards/Moment";
import { Cover } from "./cards/Cover";

// 章节卡默认主题：一天的光线（可被 props 覆盖）
const DEFAULT_THEME: ChapterTheme = {
  bg: "#F2E9DC", ink: "#1D1D1F", accent: "#C4622D",
  motif: ["M32 72 H168 V176 H32 Z", "M32 72 L58 32 H142 L168 72", "M100 72 V176"],
};

export const Root: React.FC = () => (
  <>
    {/* 章节卡：一次只渲一个章节，参数由 project.json 的 chapter_cards 决定 */}
    <Composition
      id="ChapterCard"
      component={ChapterOverlay}
      durationInFrames={CARD_FRAMES}
      fps={FPS}
      width={OVERLAY_W}
      height={OVERLAY_H}
      defaultProps={{ num: "01", name: "章节名", sub: "CHAPTER 01", theme: DEFAULT_THEME }}
    />

    {/* 逐句标签 / 暗场大字卡 */}
    <Composition
      id="Moment"
      component={Moment}
      durationInFrames={100}
      fps={30}
      width={OVERLAY_W}
      height={OVERLAY_H}
      defaultProps={{ kind: "chips" as const, eyebrow: "", chips: [] }}
    />
    <Composition
      id="DimMoment"
      component={Moment}
      durationInFrames={135}
      fps={30}
      width={OVERLAY_W}
      height={OVERLAY_H}
      defaultProps={{ kind: "dim" as const, main: "" }}
    />

    {/* 封面 */}
    <Composition
      id="Cover34"
      component={Cover}
      durationInFrames={1}
      fps={30}
      width={1080}
      height={1440}
      defaultProps={{ src: "cover_src.jpg", line1: "", ratio: "card" as const }}
    />
    <Composition
      id="Cover43"
      component={Cover}
      durationInFrames={1}
      fps={30}
      width={1440}
      height={1080}
      defaultProps={{ src: "cover_src.jpg", line1: "", ratio: "band" as const }}
    />
  </>
);
