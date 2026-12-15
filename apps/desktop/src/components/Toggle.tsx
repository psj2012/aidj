interface ToggleProps {
  on: boolean;
  onChange: (next: boolean) => void;
  label: string;
  hint?: string;
  title?: string;
}

export default function Toggle({ on, onChange, label, hint, title }: ToggleProps) {
  return (
    <div className="toggle-row" title={title}>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={label}
        className={`tog${on ? ' on' : ''}`}
        onClick={() => onChange(!on)}
      >
        <i />
      </button>
      <span className="toggle-label">
        {label}
        {hint ? <span className="toggle-hint">{hint}</span> : null}
      </span>
    </div>
  );
}
