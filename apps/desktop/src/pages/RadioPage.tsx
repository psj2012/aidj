import { useEffect, useMemo, useRef, useState } from 'react';
import { IcClock, IcExport, IcNext, IcPause, IcPlay, IcSignal, IcSkip } from '../components/icons';
import { coverVars } from '../lib/cover';
import { firstChar, fmtTime, kindMeta } from '../lib/format';
import {
  findActiveLine,
  hasSyncedLines,
  lyricsSourceLabel,
  parseLrc,
  trackLyricsKey,
} from '../lib/lyrics';
import type { Playback } from '../lib/playback';
import { toast } from '../lib/toast';
import type { LyricsState, RadioSocket } from '../lib/useRadioSocket';
import {
  SAMPLE_RATE,
  type ConnStatus,
  type DialogLine,
  type QueueItem,
  type TrackInfo,
} from '../types';

/* ------------------------------- 正在播放 ------------------------------- */

interface StageProps {
  track: TrackInfo | null;
  np: Playback;
  paused: boolean;
  running: boolean;
  connected: boolean;
  exporting: boolean;
  lyrics: LyricsState;
  onToggle: () => void;
  onNext: () => void;
  onSkipTalk: () => void;
  onExport: () => void;
  onIdent: () => void;
  onHour: () => void;
}

function Stage({
  track,
  np,
  paused,
  running,
  connected,
  exporting,
  lyrics,
  onToggle,
  onNext,
  onSkipTalk,
  onExport,
  onIdent,
  onHour,
}: StageProps) {
  const title = track?.title || '等待第一首歌…';
  const subLine = track ? [track.artist, track.album].filter(Boolean).join(' · ') : '';
  const km = kindMeta(track?.kind);
  const cv = coverVars(track?.title || '');
  const coverLabel = (track?.album || track?.artist || 'AIDJ RADIO').toUpperCase();
  const coverState = paused ? 'PAUSED' : connected ? 'NOW PLAYING' : 'OFFLINE';

  // 封面 ↔ 歌词：默认展示封面，点封面或左下胶囊切到歌词（切歌后保持用户选的面）。
  const [showLyrics, setShowLyrics] = useState(false);
  const trackKey = trackLyricsKey(track);
  // 曲目刚变、hook 里的歌词状态还没跟上时（key 不一致）按「加载中」处理，避免闪现上一首的歌词
  const ly = lyrics.key === trackKey ? lyrics : null;
  const rows = useMemo(() => parseLrc(ly?.lrc ?? ''), [ly?.lrc]);
  const synced = Boolean(ly?.synced) && hasSyncedLines(rows);
  const activeIdx = synced ? findActiveLine(rows, np.elapsed) : -1;
  const srcLabel = ly && rows.length > 0 ? lyricsSourceLabel(ly.source) : '';
  const loading = track !== null && (!ly || ly.loading);
  const bodyRef = useRef<HTMLDivElement>(null);

  // 同步歌词：当前行滚到容器正中（平滑）；没有时间轴时停在顶部
  useEffect(() => {
    if (!showLyrics) return;
    const box = bodyRef.current;
    if (!box) return;
    const row = activeIdx >= 0 ? box.querySelector<HTMLElement>(`[data-ly="${activeIdx}"]`) : null;
    if (!row) {
      if (box.scrollTop !== 0) box.scrollTop = 0;
      return;
    }
    const top = row.offsetTop - (box.clientHeight - row.offsetHeight) / 2;
    const reduce =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    box.scrollTo({ top: Math.max(0, top), behavior: reduce ? 'auto' : 'smooth' });
  }, [showLyrics, synced, activeIdx, trackKey, ly?.lrc]);

  return (
    <section className="stage" aria-label="正在播放">
      <div className="stage-inner">
        <div className="cover-wrap">
          <div className="glow" aria-hidden="true" />
          <div className="vinyl" aria-hidden="true" />
          <div
            key={title}
            className={`cover${showLyrics ? ' is-off' : ''}`}
            style={cv}
            role="button"
            tabIndex={showLyrics ? -1 : 0}
            aria-label={`${title} 封面，点击查看歌词`}
            aria-hidden={showLyrics}
            title="点击查看歌词"
            onClick={() => setShowLyrics(true)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ' || e.key === 'Spacebar') {
                e.preventDefault();
                setShowLyrics(true);
              }
            }}
          >
            <div className="ct">{coverLabel}</div>
            <div className="cname">
              <span>{coverState}</span>
              {firstChar(track?.title ?? '')}
            </div>
            <div className="cv-badge">
              {km ? km.label : 'ON AIR'} · {fmtTime(np.elapsed)}
            </div>
          </div>

          {showLyrics ? (
            <div className="lyrics-card" role="region" aria-label="歌词">
              <div className="lyrics-head">
                <span className="lyrics-kicker">
                  <b>歌词</b> · LYRICS
                </span>
                {srcLabel ? (
                  <span className={`lyrics-src src-${ly?.source ?? 'none'}`}>{srcLabel}</span>
                ) : null}
              </div>
              {loading ? (
                <div className="lyrics-state" aria-live="polite">
                  <span className="lyrics-spin" aria-hidden="true" />
                  <b>正在找歌词…</b>
                </div>
              ) : !track ? (
                <div className="lyrics-state">
                  <b>等待第一首歌…</b>
                  <small>开始播放后，这里会自动显示歌词。</small>
                </div>
              ) : rows.length === 0 ? (
                <div className="lyrics-state">
                  <b>没找到这首歌的歌词</b>
                  <small>内嵌标签、同名 .lrc 和网易云都没有匹配到，换一首歌试试。</small>
                </div>
              ) : (
                <div className={`lyrics-body${synced ? '' : ' plain'}`} ref={bodyRef}>
                  {rows.map((ln, i) => {
                    const active = synced && i === activeIdx;
                    const near =
                      synced && activeIdx >= 0 && !active && Math.abs(i - activeIdx) === 1;
                    return (
                      <div
                        key={`${i}-${ln.time ?? 'p'}-${ln.text}`}
                        data-ly={i}
                        className={`ly-row${active ? ' active' : ''}${near ? ' near' : ''}${
                          ln.meta ? ' meta' : ''
                        }`}
                      >
                        {ln.text}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : null}

          <button
            type="button"
            className="lyrics-toggle"
            onClick={() => setShowLyrics((v) => !v)}
            aria-label={showLyrics ? '返回封面' : '查看歌词'}
            aria-pressed={showLyrics}
            title={showLyrics ? '返回封面' : '查看歌词'}
          >
            {showLyrics ? '封面' : '歌词'}
          </button>
        </div>

        <div className="track">
          <div className="eyebrow">
            <span className="eyebrow-txt">正在播放 · NOW PLAYING</span>
            {km ? <span className={`np-kind${km.cls ? ` ${km.cls}` : ''}`}>{km.label}</span> : null}
            {paused ? <span className="np-kind paused">已暂停</span> : null}
            {connected && !running ? <span className="np-kind paused">引擎已停止</span> : null}
          </div>

          <h1 className="np-title" title={title}>
            {title}
          </h1>
          <div className="sub" title={track ? subLine : undefined}>
            {track ? (
              <>
                {track.artist || '未知歌手'}
                {track.album ? (
                  <>
                    <i>·</i>
                    <em>{track.album}</em>
                  </>
                ) : null}
              </>
            ) : connected ? (
              '还没收到 now_playing 事件'
            ) : (
              '引擎未连接'
            )}
          </div>

          <div className="prog">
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

          <div className="controls">
            <button
              type="button"
              className="btn play"
              onClick={onToggle}
              aria-label={paused ? '播放' : '暂停'}
              title={paused ? '播放（空格）' : '暂停（空格）'}
            >
              {paused ? <IcPlay /> : <IcPause />}
            </button>
            <button
              type="button"
              className="btn icon"
              onClick={onNext}
              aria-label="下一首"
              title="下一首（N）"
            >
              <IcNext />
            </button>
            <button
              type="button"
              className="btn skip"
              onClick={onSkipTalk}
              title="跳过这段话（S）：跳过口播，继续放歌"
            >
              <IcSkip />
              跳过这段话
            </button>
            <button
              type="button"
              className="btn"
              onClick={onExport}
              disabled={exporting}
              title="用当前配置离线渲染 3 首节目到 out/exports/"
            >
              <IcExport />
              {exporting ? '导出中…' : '导出节目'}
            </button>
            <button
              type="button"
              className="btn skip"
              onClick={onIdent}
              title="台标：立刻在音乐上叠一句台标"
            >
              <IcSignal />
              台标
            </button>
            <button
              type="button"
              className="btn skip"
              onClick={onHour}
              title="报时：立刻在音乐上叠一句整点报时"
            >
              <IcClock />
              报时
            </button>
          </div>

          <div className="hints">
            <span>
              <kbd className="kbd">空格</kbd>播放 / 暂停
            </span>
            <span>
              <kbd className="kbd">N</kbd>下一首
            </span>
            <span>
              <kbd className="kbd">S</kbd>跳过这段话
            </span>
            <span>
              <kbd className="kbd">M</kbd>静音
            </span>
            <span>
              <kbd className="kbd">L</kbd>念一封来信
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

/* -------------------------------- 演播室 -------------------------------- */

interface StudioPanelProps {
  lines: DialogLine[];
  activeLineId: number | null;
  talking: boolean;
  paused: boolean;
  status: ConnStatus;
}

function StudioPanel({ lines, activeLineId, talking, paused, status }: StudioPanelProps) {
  const boothRef = useRef<HTMLDivElement>(null);
  const lastLine = lines.length > 0 ? lines[lines.length - 1] : null;
  const lastId = lastLine ? lastLine.id : 0;

  // 新台词进来就滚到底（最多保留 50 条由 socket 层负责）
  useEffect(() => {
    const el = boothRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lastId]);

  const activeLine = activeLineId !== null ? lines.find((l) => l.id === activeLineId) ?? null : null;
  const note = paused
    ? '已暂停'
    : status !== 'connected'
      ? status === 'connecting'
        ? '连接中'
        : '未连接'
      : talking && activeLine
        ? `${activeLine.host} 正在说`
        : '现在静场';
  const live = !paused && status === 'connected' && talking && activeLine !== null;

  return (
    <section className="studio" aria-label="演播室">
      <div className="panel-head">
        <h2>演播室</h2>
        <span className={`tag${live ? ' live' : ''}`}>
          <i aria-hidden="true" />
          {note}
        </span>
      </div>

      <div className="booth" ref={boothRef}>
        {lines.length === 0 ? (
          <div className="booth-empty">
            <div className="ghost-bubble">
              {status === 'connected'
                ? '主持人还没开口。等第一段口播开始，字幕会出现在这里。'
                : '还没连上引擎。连上后，这里会出现主持人的实时字幕。'}
            </div>
          </div>
        ) : (
          lines.map((line) => {
            const isMan = line.host.includes('满');
            const side = isMan ? 'b' : 'a';
            const speaking = line.id === activeLineId;
            return (
              <div key={line.id} className={`bub ${side}${speaking ? ' speaking' : ''}`}>
                <span className="avatar" aria-hidden="true">
                  {line.host.slice(-1)}
                </span>
                <div className="msg-body">
                  <div className="name">
                    <b>{line.host}</b>
                    {speaking ? <span className="speaking-tag">正在说</span> : null}
                  </div>
                  <div className="bubble">{line.text}</div>
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}

/* --------------------------------- 队列 --------------------------------- */

function fmtDur(len?: number): string {
  if (typeof len !== 'number' || !Number.isFinite(len) || len <= 0) return '';
  // 引擎的 length 是 44100Hz 样本数；个别来源若直接给秒数（很小）也兼容
  const sec = len > 4000 ? len / SAMPLE_RATE : len;
  return fmtTime(sec);
}

function QueuePanel({ queue }: { queue: QueueItem[] }) {
  return (
    <section className="queue" aria-label="接下来">
      <div className="panel-head">
        <h2>接下来</h2>
        <span className="tag">{queue.length > 0 ? `${queue.length} 首` : ''}</span>
      </div>
      {queue.length === 0 ? (
        <div className="queue-empty">队列是空的。引擎开始播歌后，这里会显示接下来的 5 首。</div>
      ) : (
        queue.map((item, i) => {
          const km = kindMeta(item.kind);
          const dur = fmtDur(item.length);
          return (
            <div
              className={`qrow${i === 0 ? ' first' : ''}`}
              key={`${item.start ?? i}-${item.title}-${i}`}
              title={`${item.title} — ${item.artist}`}
            >
              <span className="idx">{String(i + 1).padStart(2, '0')}</span>
              <div className="qmain">
                <div className="qt">{item.title}</div>
                <div className="qa">
                  {item.artist}
                  {km ? ` · ${km.label}` : ''}
                </div>
              </div>
              {dur ? <span className="qd">{dur}</span> : null}
            </div>
          );
        })
      )}
    </section>
  );
}

/* ------------------------------- 电台页面 ------------------------------- */

export default function RadioPage({ rt, np }: { rt: RadioSocket; np: Playback }) {
  const { track, paused, status, lines, queue, send, request, running, exporting, lyrics } = rt;

  const exportShow = () => {
    if (exporting) return;
    request<{ started?: boolean; tracks?: number }>('export_show', { tracks: 3 })
      .then((data) => {
        const n = typeof data?.tracks === 'number' ? data.tracks : 3;
        toast(`开始导出 ${n} 首节目…`);
      })
      .catch((e: unknown) => {
        toast(`导出失败：${e instanceof Error ? e.message : String(e)}`, 'warn');
      });
  };

  return (
    <div className="body">
      <Stage
        track={track}
        np={np}
        paused={paused}
        running={running}
        connected={status === 'connected'}
        exporting={exporting}
        lyrics={lyrics}
        onToggle={() => send('toggle')}
        onNext={() => send('next')}
        onSkipTalk={() => send('skip_talk')}
        onExport={exportShow}
        onIdent={() => send('quick_cart', { id: 'ident' })}
        onHour={() => send('quick_cart', { id: 'hour' })}
      />
      <aside className="panel">
        <StudioPanel
          lines={lines}
          activeLineId={np.activeLineId}
          talking={np.talking}
          paused={paused}
          status={status}
        />
        <QueuePanel queue={queue} />
      </aside>
    </div>
  );
}
