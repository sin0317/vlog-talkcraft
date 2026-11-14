import React from "react";
import { AbsoluteFill } from "remotion";
import { ChipGroup, BigNumber, Chip } from "./Overlay";
import { DimCard } from "./DimCard";

export type MomentProps = {
  kind: "chips" | "number" | "dim";
  eyebrow?: string;
  chips?: Chip[];
  value?: string;
  unit?: string;
  label?: string;
  x?: number;
  y?: number;
  kicker?: string;
  main?: string;
  sub?: string;
  accent?: string;
  dim?: number;
  size?: number;
  align?: "left" | "right";
  stack?: 1 | 2;
};

export const Moment: React.FC<MomentProps> = (p) => (
  <AbsoluteFill style={{ background: "transparent" }}>
    {p.kind === "dim" ? (
      <DimCard kicker={p.kicker} main={p.main ?? ""} sub={p.sub} accent={p.accent} dim={p.dim} />
    ) : p.kind === "number" ? (
      <BigNumber value={p.value ?? ""} unit={p.unit} label={p.label} x={p.x} y={p.y} />
    ) : (
      <ChipGroup eyebrow={p.eyebrow} chips={p.chips ?? []} x={p.x} y={p.y}
                 size={p.size} align={p.align} stack={p.stack} />
    )}
  </AbsoluteFill>
);
