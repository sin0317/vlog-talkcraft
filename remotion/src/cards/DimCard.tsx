import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";

// 暗场排版卡：实拍画面压暗 72%，大字压上去，与口播同步
// 比"切白底整屏"温和——画面仍在，只是退到背景

const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
const easeOut = (x: number) => 1 - Math.pow(1 - x, 3);
const easeInOut = (x: number) => (x < 0.5 ? 4 * x ** 3 : 1 - Math.pow(-2 * x + 2, 3) / 2);

export type DimProps = {
  kicker?: string;
  main: string;
  sub?: string;
  accent?: string;
  dim?: number;
};

export const DimCard: React.FC<DimProps> = ({ kicker, main, sub, accent = "#E0A227", dim = 0.72 }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = frame / fps;

  const outAt = (durationInFrames / fps) - 0.45;
  const dimIn = easeInOut(clamp01(t / 0.28));
  const dimOut = clamp01((t - outAt) / 0.3);
  const bg = dim * dimIn * (1 - dimOut);

  const kickP = easeOut(clamp01((t - 0.18) / 0.35));
  const mainP = easeOut(clamp01((t - 0.30) / 0.45));
  const ruleP = easeOut(clamp01((t - 0.62) / 0.35));
  const subP = easeOut(clamp01((t - 0.72) / 0.4));
  const exit = 1 - dimOut;

  return (
    <AbsoluteFill style={{ background: "transparent" }}>
      <AbsoluteFill style={{ background: `rgba(8,8,10,${bg.toFixed(3)})` }} />
      <div style={{
        position: "absolute", left: 130, right: 130, top: 0, bottom: 0,
        display: "flex", flexDirection: "column", justifyContent: "center",
        fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif',
        opacity: exit,
        transform: `translateY(${(1 - exit) * -14}px)`,
      }}>
        {kicker ? (
          <div style={{
            fontSize: 34, fontWeight: 400, letterSpacing: 8, color: "rgba(255,255,255,0.62)",
            opacity: kickP, transform: `translateY(${(1 - kickP) * 14}px)`, marginBottom: 26,
          }}>{kicker}</div>
        ) : null}

        <div style={{ overflow: "hidden", paddingBottom: 12 }}>
          <div style={{
            fontSize: 138, fontWeight: 700, color: "#fff", lineHeight: 1.1,
            letterSpacing: 4,
            clipPath: `inset(0 ${(1 - mainP) * 100}% 0 0)`,
            transform: `translateY(${(1 - mainP) * 26}px)`,
          }}>{main}</div>
        </div>

        <div style={{
          width: 190 * ruleP, height: 6, background: accent, marginTop: 26, marginBottom: 24,
        }} />

        {sub ? (
          <div style={{
            fontSize: 46, fontWeight: 400, color: "rgba(255,255,255,0.86)", letterSpacing: 2,
            opacity: subP, transform: `translateX(${(1 - subP) * -18}px)`,
          }}>{sub}</div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
