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

export default function Slider({ label, min, max, step = 1, value, display, onChange, title }: SliderProps) {
  return (
    <label className="slider" title={title}>
      <span className="slider-label">{label}</span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <span className="val">{display}</span>
    </label>
  );
}
