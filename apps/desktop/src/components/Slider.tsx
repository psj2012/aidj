import type { CSSProperties } from 'react';
import { clamp } from '../lib/format';

interface SliderProps {
  label: string;
  min: number;
  max: number;
  step?: number;
  value: number;
  display: string;
  onChange: (value: number) => void;
  title?: string;
}

/** 方向 A 的细条滑块：标签 + 值在上一行，细轨 + 渐变填充在下（值标签用等宽字体）。 */
export default function Slider({
  label,
  min,
  max,
  step = 1,
  value,
  display,
  onChange,
  title,
}: SliderProps) {
  const pct = max > min ? clamp((value - min) / (max - min), 0, 1) * 100 : 0;
  return (
    <label className="rrow" title={title} style={{ '--p': `${pct}%` } as CSSProperties}>
      <span className="rline">
        <span>{label}</span>
        <b>{display}</b>
      </span>
      <span className="rmeter">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          aria-label={label}
        />
      </span>
    </label>
  );
}
