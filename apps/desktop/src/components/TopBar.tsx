import { useEffect, useState } from 'react';
import type { ConnStatus, RadioConfig, SendFn } from '../types';

interface TopBarProps {
  status: ConnStatus;
  statusDetail: string;
  paused: boolean;
  config: RadioConfig;
  send: SendFn;
  muted: boolean;
  onToggleMute: () => void;
  clock: string;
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
  muted,
  onToggleMute,
  clock,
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
      <span className="show">《夜航船》· 阿哲 &amp; 小满 · 成都</span>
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

      <button
        type="button"
        className={`chip${muted ? ' on' : ''}`}
        onClick={onToggleMute}
        title="音量（界面占位，引擎暂未提供音量命令；按 M 切换）"
      >
        {muted ? '🔇 已静音' : '🔊 70%'}
      </button>

      <span className="chip static clock" title="本地时间">
        {clock}
      </span>
    </header>
  );
}
