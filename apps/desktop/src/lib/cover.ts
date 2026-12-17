import type { CSSProperties } from 'react';

/**
 * 封面配色：没有真封面图时，用「径向渐变 + 同心圆纹 + 首字母」生成一张
 * 类似方向 A 设计稿的唱片封面。同一首歌名永远得到同一套配色。
 */
type Palette = [string, string, string, string, string];

const PALETTES: Palette[] = [
  ['#FFB25C', '#F0466F', '#4B2BB8', '#2A0E3A', '#160A24'],
  ['#6FE3FF', '#4B7BFF', '#7A4DFF', '#0E1B3A', '#0A0F24'],
  ['#FFD36B', '#FF6A45', '#B81F5A', '#34101C', '#1A0A10'],
  ['#7BFFD1', '#1FB6A6', '#2D4BB8', '#0B2426', '#08121A'],
  ['#FFB0D0', '#C2437A', '#5B2BB8', '#2A1030', '#150818'],
];

export function coverVars(seed: string): CSSProperties {
  let h = 0;
  const s = seed || '';
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  const p = PALETTES[h % PALETTES.length];
  return { '--c1': p[0], '--c2': p[1], '--c3': p[2], '--c4': p[3], '--c5': p[4] } as CSSProperties;
}
