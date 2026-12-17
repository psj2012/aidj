import { useEffect, useRef, useState } from 'react';
import { clamp } from './format';
import type { SendFn } from '../types';

export interface VolumeControl {
  /** 显示用音量 0-100（拖动时是本地草稿，停手 150ms 后发给引擎） */
  volume: number;
  muted: boolean;
  setVolume: (v: number) => void;
  toggleMute: () => void;
}

/**
 * 音量 / 静音控制：顶栏和底部播放条共用同一份状态。
 * 拖动时本地显示，停手 150ms 后发 set_volume；引擎 volume 事件回来对齐。
 */
export function useVolumeControl(volume: number, muted: boolean, send: SendFn): VolumeControl {
  const [volDraft, setVolDraft] = useState(volume);
  const dirtyRef = useRef(false);
  const timerRef = useRef<number | undefined>(undefined);
  const latestRef = useRef(volume);
  latestRef.current = volume;

  useEffect(() => {
    if (!dirtyRef.current) setVolDraft(volume);
  }, [volume]);

  useEffect(
    () => () => {
      if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    },
    [],
  );

  const shownVolume = clamp(Math.round(volDraft), 0, 100);

  const setVolume = (v: number) => {
    const next = clamp(Math.round(v), 0, 100);
    setVolDraft(next);
    dirtyRef.current = true;
    if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      timerRef.current = undefined;
      dirtyRef.current = false;
      if (!send('set_volume', { volume: next })) setVolDraft(latestRef.current);
    }, 150);
  };

  const toggleMute = () => {
    send('mute', { mute: !muted });
  };

  return { volume: shownVolume, muted, setVolume, toggleMute };
}
