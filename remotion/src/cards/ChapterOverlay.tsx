import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";

// 改编自 video-talkcraft/template/cards/chapter-title-card.tsx
// 只改皮层：整屏白底 → 透明（这是叠在实拍上的动效层）、去掉主持人占位、单卡可传参。
// 运动命门（时序 / 缓动 / 几何比例 / 层级）与母本一致，未改动。

export const OVERLAY_W = 1920;
export const OVERLAY_H = 1080;
export const FPS = 30;

const CONFIG = {
  lead: 0.10,
  wipeIn: 0.30,
  numIn: 0.40,
  nameIn: 0.35,
  subDelay: 0.10,
  hold: 1.20,
  driftPx: 10,
  wipeOut: 0.30,
  motifIn: 0.50,
  motifOpacity: 0.14,
  motifParallax: 0.6,
  ruleIn: 0.25,
};

export const CARD_SECONDS =
  CONFIG.lead + CONFIG.wipeIn + CONFIG.numIn + CONFIG.nameIn + CONFIG.hold + CONFIG.wipeOut;
export const CARD_FRAMES = Math.ceil(CARD_SECONDS * FPS);

const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
const tw = (t: number, t0: number, d: number, ease: (x: number) => number) =>
  ease(clamp01((t - t0) / d));
const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
const linear = (x: number) => x;
const power1Out = (x: number) => 1 - Math.pow(1 - x, 2);
const power2InOut = (x: number) => (x < 0.5 ? 4 * x ** 3 : 1 - Math.pow(-2 * x + 2, 3) / 2);
const power3Out = (x: number) => 1 - Math.pow(1 - x, 4);
const power4In = (x: number) => Math.pow(x, 5);
const power4InOut = (x: number) =>
  x < 0.5 ? 16 * Math.pow(x, 5) : 1 - Math.pow(-2 * x + 2, 5) / 2;

export type ChapterTheme = { bg: string; ink: string; accent: string; motif: string[] };

const CSS = `
.vc-card {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 56px;
  overflow: hidden;
}
.vc-motif {
  position: absolute;
  right: 5%;
  top: 58%;
  width: 430px;
  height: 430px;
  fill: none;
  stroke-width: 3;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.vc-num {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 420px;
  font-weight: 700;
  line-height: 1;
  position: relative;
  letter-spacing: -10px;
  margin-right: -0.06em;
}
.vc-text { overflow: hidden; padding: 8px 0; }
.vc-name {
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 96px;
  font-weight: 700;
  letter-spacing: 6px;
  line-height: 1.15;
}
.vc-rule { width: 150px; height: 5px; margin-top: 22px; transform-origin: left center; }
.vc-sub {
  margin-top: 20px;
  font-family: "Noto Sans SC", "Microsoft YaHei", sans-serif;
  font-size: 28px;
  font-weight: 400;
  letter-spacing: 10px;
  opacity: 0.6;
}
`;

const Card: React.FC<{ t: number; theme: ChapterTheme; num: string; name: string; sub: string }> =
  ({ t, theme, num, name, sub }) => {
    const at = CONFIG.lead;
    const inP = tw(t, at, CONFIG.wipeIn, power4InOut);
    const outAt = at + CONFIG.wipeIn + CONFIG.numIn + CONFIG.nameIn + CONFIG.hold;
    const outP = tw(t, outAt, CONFIG.wipeOut, power4In);
    const xPercent = t < outAt ? lerp(-100, 0, inP) : lerp(0, 100, outP);

    const motifAt = at + CONFIG.wipeIn + 0.05;
    const motifSeg = CONFIG.motifIn / theme.motif.length;
    const numP = tw(t, at + CONFIG.wipeIn, CONFIG.numIn, power3Out);
    const nameP = tw(t, at + CONFIG.wipeIn + 0.18, CONFIG.nameIn, power3Out);
    const ruleP = tw(t, at + CONFIG.wipeIn + 0.18 + CONFIG.nameIn, CONFIG.ruleIn, power3Out);
    const subP = tw(t, at + CONFIG.wipeIn + 0.18 + CONFIG.subDelay, 0.3, power1Out);
    const drift = CONFIG.driftPx * tw(t, at + CONFIG.wipeIn, CONFIG.hold + 0.5, linear);

    return (
      <div className="vc-card" style={{
        background: theme.bg, color: theme.ink,
        transform: `translateX(${xPercent}%)`,
      }}>
        <svg className="vc-motif" viewBox="0 0 200 200" style={{
          stroke: theme.ink, opacity: CONFIG.motifOpacity,
          transform: `translateX(${drift * CONFIG.motifParallax}px)`,
        }}>
          {theme.motif.map((d, i) => (
            <path key={i} d={d} pathLength={1} strokeDasharray="1 1"
              strokeDashoffset={1 - tw(t, motifAt + i * motifSeg, motifSeg, power2InOut)} />
          ))}
        </svg>
        <div className="vc-num" style={{
          opacity: numP,
          transform: `translate(${drift}px, 0px) scale(${lerp(1.3, 1, numP)})`,
        }}>{num}</div>
        <div style={{ transform: `translateX(${drift}px)`, position: "relative" }}>
          <div className="vc-text">
            <div className="vc-name" style={{ clipPath: `inset(0 ${lerp(100, 0, nameP)}% 0 0)` }}>
              {name}
            </div>
          </div>
          <div className="vc-rule" style={{ background: theme.accent, transform: `scaleX(${ruleP})` }} />
          <div className="vc-sub" style={{ opacity: 0.6 * subP, transform: `translateX(${lerp(-20, 0, subP)}px)` }}>
            {sub}
          </div>
        </div>
      </div>
    );
  };

export const ChapterOverlay: React.FC<{
  num: string; name: string; sub: string; theme: ChapterTheme;
}> = ({ num, name, sub, theme }) => {
  const t = useCurrentFrame() / FPS;
  return (
    <AbsoluteFill style={{ background: "transparent", overflow: "hidden" }}>
      <style>{CSS}</style>
      <Card t={t} theme={theme} num={num} name={name} sub={sub} />
    </AbsoluteFill>
  );
};
