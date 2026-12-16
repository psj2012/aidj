// 极简 toast 总线：任何模块都能 window 级发自定义事件，App 里的 <Toasts/> 负责渲染。
export interface ToastItem {
  id: number;
  text: string;
  kind: 'info' | 'warn';
}

export const TOAST_EVENT = 'aidj:toast';

let seq = 0;

export function toast(text: string, kind: 'info' | 'warn' = 'info'): void {
  if (typeof window === 'undefined') return;
  const detail: ToastItem = { id: ++seq, text, kind };
  window.dispatchEvent(new CustomEvent<ToastItem>(TOAST_EVENT, { detail }));
}

export function onToast(cb: (item: ToastItem) => void): () => void {
  const handler = (e: Event) => cb((e as CustomEvent<ToastItem>).detail);
  window.addEventListener(TOAST_EVENT, handler);
  return () => window.removeEventListener(TOAST_EVENT, handler);
}
