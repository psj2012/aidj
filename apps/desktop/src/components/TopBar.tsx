import { useEffect, useRef, useState } from 'react';
import { clamp } from '../lib/format';
import type { ConnStatus, RadioConfig, SendFn } from '../types';

interface TopBarProps {
  status: ConnStatus;
  statusDetail: string;
  paused: boolean;
  config: RadioConfig;
  send: SendFn;
  volume: number;
  muted: boolean;
  clock: string;
  persona: { show: string; city: string };
  hosts: { name: string }[];
}

const STATUS_META: Record<ConnStatus, { cls: string; label: string }> = {
  connected: { cls: 'ok', label: '已连接' },
  connecting: { cls: 'warn', label: '连接中' },
  reconnecting: { cls: 'warn', label: '重连中' },
  disconnected: { cls: 'err', label: '未连接' },
};

export default function TopBar({
  status,
  statusDetail,
  paused,
  config,
  send,
  volume,
  muted,
  clock,
  persona,
  hosts,
}: TopBarProps) {
  // 「少说话」= 引擎 quiet 预设（speak_every=0）。点击后先乐观显示，等 config 事件回来再对齐。
  const [pending, setPending] = useState<'quiet' | 'chatty' | null>(null);
  const engineQuiet = config.speak_every <= 0;
  const quiet = pending ? pending === 'quiet' : engineQuiet;

  useEffect(() => {
    setPending(null);
  }, [config.speak_every, config.long_every, config.letter_every]);

  const toggleQuiet = () => {
    const next = quiet ? 'chatty' : 'quiet';
    if (send('set_preset', { name: next })) setPending(next);
  };

  // 音量滑块：拖动时本地显示，停手 150ms 后发 set_volume；引擎 volume 事件回来对齐。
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

  const changeVolume = (v: number) => {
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

  const meta = STATUS_META[status];

  return (
    <header className="topbar">
      <span
        className={`onair-dot${paused ? ' dim' : ''}`}
        title={paused ? '已暂停' : '正在播音'}
        aria-hidden="true"
      />
      <span className="onair">ON AIR</span>
      {paused && <span className="paused-tag">已暂停</span>}
      <span className="show">《{persona.show}》· {hosts.length > 0 ? hosts.map((h) => h.name).join(' & ') : '阿哲 & 小满'} · {persona.city}</span>
      <span className="spacer" />

      <span className={`conn conn-${meta.cls}`} title={statusDetail}>
        <i className="conn-dot" aria-hidden="true" />
        {meta.label}
      </span>

      <button
        type="button"
        className={`chip${quiet ? ' on' : ''}${pending ? ' pending' : ''}`}
        onClick={toggleQuiet}
        aria-pressed={quiet}
        title={quiet ? '当前：少说话（点击恢复热闹模式）' : '当前：热闹模式（点击切到少说话）'}
      >
        <i className="chip-ind" aria-hidden="true" />
        少说话
        <span className="chip-state">{quiet ? 'ON' : 'OFF'}</span>
      </button>

      <label className="vol-wrap" title="音量（0-100，停手 150ms 后生效）">
        <input
          type="range"
          className="vol-range"
          min={0}
          max={100}
          step={1}
          value={shownVolume}
          onChange={(e) => changeVolume(Number(e.target.value))}
          aria-label="音量"
        />
      </label>

      <button
        type="button"
        className={`chip${muted ? ' on' : ''}`}
        onClick={toggleMute}
        aria-pressed={muted}
        title={muted ? '已静音（点击取消静音，M）' : '静音（M）'}
      >
        {muted ? '🔇 已静音' : `🔊 ${shownVolume}%`}
      </button>

      <span className="chip static clock" title="本地时间">
        {clock}
      </span>
    </header>
  );
}
