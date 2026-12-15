export function fmtTime(seconds: number): string {
  let sec = Number.isFinite(seconds) ? seconds : 0;
  if (sec < 0) sec = 0;
  const s = Math.floor(sec);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function fmtClock(d: Date): string {
  const hh = String(d.getHours()).padStart(2, '0');
  const mm = String(d.getMinutes()).padStart(2, '0');
  return `${hh}:${mm}`;
}

export interface KindMeta {
  label: string;
  cls?: string;
}

// 引擎口播类型：open 开场 / link 串场 / long 长聊 / station 整点 / letter 来信点歌 / none 无口播
export const KIND_META: Record<string, KindMeta> = {
  open: { label: '开场' },
  link: { label: '串场' },
  long: { label: '长聊' },
  station: { label: '台呼' },
  letter: { label: '来信点歌', cls: 'letter' },
};

export function kindMeta(kind?: string): KindMeta | null {
  if (!kind || kind === 'none') return null;
  return KIND_META[kind] ?? null;
}

export function clamp(n: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, n));
}

export function firstChar(text: string): string {
  const t = text.trim();
  return t ? Array.from(t)[0].toUpperCase() : '♪';
}
