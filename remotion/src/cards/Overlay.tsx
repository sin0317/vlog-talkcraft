import React from "react";
import { AbsoluteFill, useCurrentFrame, spring, useVideoConfig } from "remotion";

// 参考片 stodownload.mp4 的叠字层语言：
// 左侧灰色小字（上下文）+ 白色圆角胶囊标签依次弹出 + 数字强调
// 全部透明底，叠在实拍画面上

const clamp01 = (x: number) => Math.max(0, Math.min(1, x));

export type Tone = "w" | "ink" | "amber" | "red" | "blue" | "mint";

export type Chip = { text: string; at: number; tone?: Tone };

const TONE: Record<Tone, { bg: string; fg: string; shadow: string }> = {
  w: { bg: "#FFFFFF", fg: "#111111", shadow: "0 10px 30px rgba(0,0,0,0.28)" },
  ink: { bg: "#1D1D1F", fg: "#FFFFFF", shadow: "0 10px 30px rgba(0,0,0,0.42)" },
  amber: { bg: "#E0A227", fg: "#1D1D1F", shadow: "0 10px 32px rgba(224,162,39,0.42)" },
  red: { bg: "#D8483C", fg: "#FFFFFF", shadow: "0 10px 32px rgba(216,72,60,0.42)" },
  blue: { bg: "#2E6E8E", fg: "#FFFFFF", shadow: "0 10px 32px rgba(46,110,142,0.42)" },
  mint: { bg: "#5DCAA5", fg: "#08322A", shadow: "0 10px 32px rgba(93,202,165,0.40)" },
};

export const ChipGroup: React.FC<{
  eyebrow?: string;
  chips: Chip[];
  x?: number;
  y?: number;
  size?: number;      // 字号缩放，0.8 / 1 / 1.25
  align?: "left" | "right";
  stack?: 1 | 2;      // 强制单列 / 双列
}> = ({ eyebrow, chips, x = 96, y = 470, size = 1, align = "left", stack }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;

  const eyebrowP = clamp01((t - 0.05) / 0.35);
  const cols = stack ?? (chips.length > 3 ? 2 : 1);

  return (
    <AbsoluteFill style={{ background: "transparent" }}>
      <div style={{ position: "absolute", ...(align === "right" ? { right: x } : { left: x }), top: y,
                    display: "flex", flexDirection: "column", gap: 18,
                    alignItems: align === "right" ? "flex-end" : "flex-start" }}>
        {eyebrow ? (
          <div style={{
            fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif',
            fontSize: 34 * size, fontWeight: 400, letterSpacing: 3,
            color: "rgba(255,255,255,0.72)",
            textShadow: "0 2px 12px rgba(0,0,0,0.55)",
            opacity: eyebrowP,
            transform: `translateY(${(1 - eyebrowP) * 12}px)`,
            marginBottom: 8,
          }}>{eyebrow}</div>
        ) : null}

        <div style={{ display: "grid", gridTemplateColumns: `repeat(${cols}, max-content)`, gap: 16 }}>
          {chips.map((c, i) => {
            const p = spring({
              frame: frame - Math.round(c.at * fps),
              fps, config: { damping: 16, mass: 0.6, stiffness: 180 },
            });
            const v = clamp01(p);
            const t = TONE[c.tone ?? "w"];
            return (
              <div key={i} style={{
                background: t.bg,
                borderRadius: 16 * Math.min(size, 1.15),
                padding: `${22 * size}px ${40 * size}px`,
                fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif',
                fontSize: 58 * size, fontWeight: 700, color: t.fg,
                letterSpacing: 1,
                boxShadow: t.shadow,
                opacity: v,
                transform: `translateY(${(1 - v) * 26}px) scale(${0.94 + 0.06 * v})`,
              }}>{c.text}</div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const BigNumber: React.FC<{
  value: string;
  unit?: string;
  label?: string;
  x?: number;
  y?: number;
}> = ({ value, unit, label, x = 96, y = 380 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const p = spring({ frame: frame - 3, fps, config: { damping: 15, mass: 0.55, stiffness: 170 } });
  const q = clamp01((t - 0.35) / 0.4);

  return (
    <AbsoluteFill style={{ background: "transparent" }}>
      <div style={{ position: "absolute", left: x, top: y, fontFamily: '"Noto Sans SC", "Microsoft YaHei", sans-serif' }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 14 }}>
          <span style={{
            fontSize: 190, fontWeight: 700, color: "#fff", lineHeight: 1,
            textShadow: "0 8px 40px rgba(0,0,0,0.6)",
            opacity: clamp01(p),
            transform: `translateY(${(1 - clamp01(p)) * 40}px)`,
            display: "inline-block",
          }}>{value}</span>
          {unit ? (
            <span style={{
              fontSize: 54, fontWeight: 700, color: "#fff",
              textShadow: "0 6px 30px rgba(0,0,0,0.6)", opacity: q,
            }}>{unit}</span>
          ) : null}
        </div>
        {label ? (
          <div style={{
            marginTop: 10, fontSize: 30, fontWeight: 400, letterSpacing: 4,
            color: "rgba(255,255,255,0.8)", opacity: q,
            textShadow: "0 2px 14px rgba(0,0,0,0.6)",
          }}>{label}</div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
