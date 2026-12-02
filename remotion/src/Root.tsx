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

// 按「一天的光线」排的六套主题：章节顺序轮换，避免全片一张米白卡
export const THEMES: Record<string, ChapterTheme> = {
  morning: DEFAULT_THEME,
  noon: {
    bg: "#C9DCE8", ink: "#14283A", accent: "#2E6E8E",
    motif: ["M28 120 H172", "M40 120 V186 H160 V120", "M100 120 V60", "M100 60 L150 84 L100 96"],
  },
  conflict: {
    bg: "#1D1D1F", ink: "#FFFFFF", accent: "#D8483C",
    motif: ["M24 40 L176 176", "M176 40 L24 176", "M100 24 V176"],
  },
  dusk: {
    bg: "#6B3B24", ink: "#FFF6EC", accent: "#E0A227",
    motif: ["M20 150 H180", "M100 40 A44 44 0 0 1 100 128", "M60 150 L100 96 L140 150"],
  },
  night: {
    bg: "#2B1F3A", ink: "#F6E9F2", accent: "#E58BA8",
    motif: ["M120 28 A52 52 0 1 0 120 132 A44 44 0 1 1 120 28", "M40 168 H160"],
  },
  late: {
    bg: "#121214", ink: "#FFFFFF", accent: "#E0A227",
    motif: ["M36 60 H164 V168 H36 Z", "M60 60 V36 H140 V60", "M100 96 V132"],
  },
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
