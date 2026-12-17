import { useEffect, useMemo, useState } from 'react';
import { clamp } from './format';
import type { RadioSocket } from './useRadioSocket';
import { SAMPLE_RATE, type DialogLine, type ProgressInfo } from '../types';

// 口播大致最长 45 秒；用来判断「这一句还在说」
const TALK_WINDOW = 45 * SAMPLE_RATE;

function useSmoothedPos(progress: ProgressInfo, frozen: boolean): number {
  const [pos, setPos] = useState(progress.pos);

  useEffect(() => {
    setPos(progress.pos);
    if (frozen || progress.total <= 0) return;
    // progress 事件约 2 次/秒；事件之间用 44100Hz 样本速率本地插值，让进度条和数字连续。
    const basePos = progress.pos;
    const baseAt = performance.now();
    const end = progress.start + progress.total;
    const timer = window.setInterval(() => {
      const elapsedSamples = ((performance.now() - baseAt) / 1000) * SAMPLE_RATE;
      setPos(Math.min(basePos + elapsedSamples, end));
    }, 100);
    return () => window.clearInterval(timer);
  }, [progress, frozen]);

  return pos;
}

function findActiveLine(lines: DialogLine[], pos: number): number | null {
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    if (lines[i].at <= pos) return lines[i].id;
  }
  return null;
}

export interface Playback {
  /** 平滑后的当前样本位置 */
  pos: number;
  /** 当前曲目已播秒数 */
  elapsed: number;
  /** 当前曲目总秒数 */
  total: number;
  /** 0-100 */
  pct: number;
  /** 当前是否处于口播窗口 */
  talking: boolean;
  /** 正在说的那句台词 id（没有则 null） */
  activeLineId: number | null;
}

/** 播放进度 + 口播判定：电台主区、底部播放条、演播室共用。 */
export function usePlayback(rt: RadioSocket): Playback {
  const { progress, paused, status, track, lines } = rt;
  const frozen = paused || status !== 'connected';
  const pos = useSmoothedPos(progress, frozen);
  const elapsed = Math.max(0, (pos - progress.start) / SAMPLE_RATE);
  const total = Math.max(0, progress.total / SAMPLE_RATE);
  const pct = progress.total > 0 ? clamp(((pos - progress.start) / progress.total) * 100, 0, 100) : 0;

  const talkAt = typeof track?.talk_at === 'number' ? track.talk_at : null;
  const talking = !paused && talkAt !== null && pos >= talkAt && pos < talkAt + TALK_WINDOW;
  const activeLineId = useMemo(() => (talking ? findActiveLine(lines, pos) : null), [talking, lines, pos]);

  return { pos, elapsed, total, pct, talking, activeLineId };
}
