import type { CSSProperties } from 'react';
import { coverVars } from '../lib/cover';
import { fmtTime } from '../lib/format';
import type { Playback } from '../lib/playback';
import type { RadioSocket } from '../lib/useRadioSocket';
import type { VolumeControl } from '../lib/useVolume';
import { IcMute, IcNext, IcPause, IcPlay, IcSkip, IcVolume } from './icons';

interface PlayerBarProps {
  rt: RadioSocket;
  np: Playback;
  vol: VolumeControl;
}

/** 底部 84px 常驻播放条：封面缩图、歌名/歌手、进度、控制、音量 + 静音。 */
export default function PlayerBar({ rt, np, vol }: PlayerBarProps) {
  const { track, paused, send } = rt;
  const title = track?.title || '等待第一首歌…';
  const sub = track ? [track.artist, track.album].filter(Boolean).join(' · ') || '未知歌手' : 'AIDJ RADIO';

  return (
    <footer className="player" aria-label="播放控制条">
      <div className="thumb" style={coverVars(track?.title || '')} aria-hidden="true" />

      <div className="pm">
        <b title={title}>{title}</b>
        <span title={sub}>{sub}</span>
      </div>

      <div className="pbar">
        <div
          className="bar"
          role="progressbar"
          aria-label="播放进度"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(np.pct)}
        >
          <i style={{ width: `${np.pct}%` }} />
          <b style={{ left: `${np.pct}%` }} />
        </div>
        <div className="times">
          <span className="cur">{fmtTime(np.elapsed)}</span>
          <span>{fmtTime(np.total)}</span>
        </div>
      </div>

      <div className="pctl">
        <button
          type="button"
          className="pbtn main"
          onClick={() => send('toggle')}
          aria-label={paused ? '播放' : '暂停'}
          title={paused ? '播放（空格）' : '暂停（空格）'}
        >
          {paused ? <IcPlay /> : <IcPause />}
        </button>
        <button
          type="button"
          className="pbtn"
          onClick={() => send('next')}
          aria-label="下一首"
          title="下一首（N）"
        >
          <IcNext />
        </button>
        <button
          type="button"
          className="pbtn"
          onClick={() => send('skip_talk')}
          aria-label="跳过这段话"
          title="跳过这段话（S）"
        >
          <IcSkip />
        </button>
      </div>

      <div className="pvol">
        <button
          type="button"
          className={`pbtn pbtn-mute${vol.muted ? ' muted' : ''}`}
          onClick={vol.toggleMute}
          aria-pressed={vol.muted}
          aria-label={vol.muted ? '取消静音' : '静音'}
          title={vol.muted ? '已静音（点击取消静音，M）' : '静音（M）'}
        >
          {vol.muted ? <IcMute /> : <IcVolume />}
        </button>
        <span className="vbar-wrap">
          <input
            type="range"
            className="vbar-input"
            min={0}
            max={100}
            step={1}
            value={vol.volume}
            onChange={(e) => vol.setVolume(Number(e.target.value))}
            style={{ '--p': `${vol.volume}%` } as CSSProperties}
            aria-label="音量"
          />
        </span>
        <span className="vnum">{vol.muted ? '静音' : `${vol.volume}%`}</span>
      </div>
    </footer>
  );
}
