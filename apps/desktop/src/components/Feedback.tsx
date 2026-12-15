import { useEffect, useState } from 'react';
import { onToast, type ToastItem } from '../lib/toast';
import type { EngineError } from '../lib/useRadioSocket';

/** 右下角 toast 栈：监听 window 级自定义事件（aidj:toast）。 */
export function Toasts() {
  const [items, setItems] = useState<ToastItem[]>([]);

  useEffect(() => {
    const off = onToast((item) => {
      setItems((prev) => [...prev.slice(-2), item]);
      window.setTimeout(() => {
        setItems((prev) => prev.filter((x) => x.id !== item.id));
      }, 2800);
    });
    return off;
  }, []);

  if (items.length === 0) return null;
  return (
    <div className="toasts" role="status" aria-live="polite">
      {items.map((t) => (
        <div key={t.id} className={`toast${t.kind === 'warn' ? ' warn' : ''}`}>
          {t.text}
        </div>
      ))}
    </div>
  );
}

/** 顶部黄条（动效 A9）：引擎 error 事件，8 秒后自动收起。 */
export function ErrorBar({ err, onClose }: { err: EngineError | null; onClose: () => void }) {
  useEffect(() => {
    if (!err) return;
    const timer = window.setTimeout(onClose, 8000);
    return () => window.clearTimeout(timer);
  }, [err, onClose]);

  if (!err) return null;
  return (
    <div className="error-bar" role="alert">
      <i className="error-mark" aria-hidden="true" />
      <span>
        引擎报错（{err.where}）：{err.message}
      </span>
      <span className="spacer" />
      <button type="button" className="link-btn" onClick={onClose}>
        收起
      </button>
    </div>
  );
}
