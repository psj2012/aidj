export type ThemeMode = 'night' | 'light' | 'system';

const KEY = 'aidj:theme';

export function readThemeMode(): ThemeMode {
  try {
    const v = window.localStorage.getItem(KEY);
    if (v === 'night' || v === 'light' || v === 'system') return v;
  } catch {
    /* 隐私模式 / 禁用存储时忽略 */
  }
  return 'night';
}

export function saveThemeMode(mode: ThemeMode): void {
  try {
    window.localStorage.setItem(KEY, mode);
  } catch {
    /* ignore */
  }
}

/** 把 data-theme 落到 <html> 上；夜间台 / 日间台 / 跟随系统。 */
export function applyThemeMode(mode: ThemeMode): () => void {
  const mq = window.matchMedia('(prefers-color-scheme: light)');
  const apply = () => {
    const resolved = mode === 'system' ? (mq.matches ? 'light' : 'night') : mode;
    document.documentElement.dataset.theme = resolved;
  };
  apply();
  if (mode !== 'system') return () => undefined;
  mq.addEventListener('change', apply);
  return () => mq.removeEventListener('change', apply);
}
