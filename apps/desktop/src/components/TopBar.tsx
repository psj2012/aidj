import { useEffect, useState, type CSSProperties } from 'react';
import type { ThemeMode } from '../lib/theme';
import type { VolumeControl } from '../lib/useVolume';
import type { ConnStatus, RadioConfig, SendFn } from '../types';
import { IcMoon, IcMute, IcSun, IcVolume } from './icons';

interface TopBarProps {
  status: ConnStatus;
  statusDetail: string;
  paused: boolean;
  config: RadioConfig;
  send: SendFn;
  vol: VolumeControl;
  clock: string;
  persona: { show: string; city: string };
  hosts: { name: string }[];
  themeMode: ThemeMode;
  onThemeMode: (mode: ThemeMode) => void;
}

const STATUS_META: Record<ConnStatus, { cls: string; label: string }> = {
  connected: { cls: 'ok', label: '已连接' },
  connecting: { cls: 'warn', label: '连接中' },
  reconnecting: { cls: 'warn', label: '重连中' },
  disconnected: { cls: 'err', label: '未连接' },
};

/** 当前实际渲染的是不是亮色主题（themeMode 可能是跟随系统） */
function isLight(themeMode: ThemeMode): boolean {
  if (themeMode === 'light') return true;
  if (themeMode === 'system') {
    try {
      return window.matchMedia('(prefers-color-scheme: light)').matches;
    } catch {
      return false;
    }
  }
  return false;
}

export default function TopBar({
  status,
  statusDetail,
  paused,
  config,
  send,
  vol,
  clock,
  persona,
  hosts,
  themeMode,
  onThemeMode,
}: TopBarProps) {
  const { muted } = vol;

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
  const light = isLight(themeMode);
  const hostLine = hosts.length > 0 ? hosts.map((h) => h.name).join(' & ') : '阿哲 & 小满';

  return (
    <header className="top">
      <span className="onair" title={paused ? '已暂停' : '正在播音'}>
        <i className={`pulse${paused ? ' dim' : ''}`} aria-hidden="true" />
        ON AIR
      </span>
      {paused ? <span className="paused-tag">已暂停</span> : null}
      <span className="program" title={`《${persona.show}》· ${hostLine} · ${persona.city}`}>
        <b>《{persona.show}》</b>
        <i>·</i>
        {hostLine}
        <i>·</i>
        {persona.city}
      </span>

      <div className="top-right">
        <span className={`conn conn-${meta.cls}`} title={statusDetail}>
          <i aria-hidden="true" />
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

        <span className="vol" title="音量（0-100，停手 150ms 后生效）">
          <button
            type="button"
            className={`vol-ico${muted ? ' muted' : ''}`}
            onClick={vol.toggleMute}
            aria-pressed={muted}
            aria-label={muted ? '取消静音' : '静音'}
            title={muted ? '已静音（点击取消静音，M）' : '静音（M）'}
          >
            {muted ? <IcMute /> : <IcVolume />}
          </button>
          <input
            type="range"
            className="vol-range"
            min={0}
            max={100}
            step={1}
            value={vol.volume}
            onChange={(e) => vol.setVolume(Number(e.target.value))}
            style={{ '--p': `${vol.volume}%` } as CSSProperties}
            aria-label="音量"
          />
          <span className="vol-num">{muted ? '已静音' : `${vol.volume}%`}</span>
        </span>

        <span className="clock" title="本地时间">
          {clock}
        </span>

        <button
          type="button"
          className="theme-btn"
          onClick={() => onThemeMode(light ? 'night' : 'light')}
          aria-label={light ? '切换到夜间台（暗色）' : '切换到日间台（亮色）'}
          aria-pressed={light}
          title={light ? '切换到夜间台（暗色）' : '切换到日间台（亮色）'}
        >
          {light ? <IcSun /> : <IcMoon />}
        </button>
      </div>
    </header>
  );
}
