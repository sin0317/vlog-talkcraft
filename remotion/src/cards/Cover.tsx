import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";

export type CoverProps = {
  src: string;
  kicker?: string;
  line1: string;
  series?: string;
  foot?: string;
  bg?: string;
  ink?: string;
  accent?: string;
  focusY?: number;
  ratio?: "card" | "band";
};

// 亮色底：实拍图 + 米白色块，字用深色。竖版放大块，横版压窄带。
export const Cover: React.FC<CoverProps> = ({
  src, kicker, line1, series, foot,
  bg = "#F7EFE2", ink = "#1D1D1F", accent = "#C4622D", focusY = 0.42, ratio = "card",
}) => {
  const tall = ratio === "card";
  return (
    <AbsoluteFill style={{ background: bg, fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif' }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: "100%", height: tall ? "56%" : "68%", overflow: "hidden" }}>
        <Img src={staticFile(src)} style={{
          width: "100%", height: "100%", objectFit: "cover", objectPosition: `50% ${focusY * 100}%`,
        }} />
        <AbsoluteFill style={{ background: `linear-gradient(180deg, rgba(0,0,0,0.07) 0%, rgba(0,0,0,0) 26%, rgba(0,0,0,0) 74%, ${bg} 100%)` }} />
      </div>

      <div style={{
        position: "absolute", left: 60, right: 60, top: tall ? "54%" : "66%", bottom: 0,
        color: ink, display: "flex", flexDirection: "column", justifyContent: "center",
      }}>
        {kicker ? (
          <div style={{ fontSize: tall ? 28 : 26, letterSpacing: 6, color: "rgba(29,29,31,0.52)", marginBottom: tall ? 20 : 12 }}>{kicker}</div>
        ) : null}

        <div style={{ display: "flex", alignItems: "baseline", flexWrap: "wrap", gap: 14 }}>
          <span style={{ fontSize: tall ? 108 : 86, fontWeight: 700, lineHeight: 1.16, letterSpacing: 2 }}>{line1}</span>
          {series ? (
            <span style={{ fontSize: tall ? 76 : 62, fontWeight: 700, color: accent, letterSpacing: 1 }}>{series}</span>
          ) : null}
        </div>

        <div style={{ width: tall ? 132 : 110, height: 8, background: accent, marginTop: tall ? 26 : 16, marginBottom: tall ? 22 : 14 }} />

        {foot ? (
          <div style={{ fontSize: tall ? 30 : 26, letterSpacing: 3, color: "rgba(29,29,31,0.7)" }}>{foot}</div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
