import { useEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import Slider from '../components/Slider';
import { clamp, firstChar, fmtTime, kindMeta } from '../lib/format';
import { toast } from '../lib/toast';
import type { RadioSocket } from '../lib/useRadioSocket';
import {
  SAMPLE_RATE,
  type ConnStatus,
  type DialogLine,
  type ProgressInfo,
  type QueueItem,
  type RadioConfig,
  type SendFn,
  type TrackInfo,
} from '../types';

// 口播大致最长 45 秒；用来判断「这一句还在说」
const TALK_WINDOW = 45 * SAMPLE_RATE;

const WAVE_BARS = Array.from({ length: 32 }, (_, i) => 0.3 + (((i * 37 + 11) % 62) / 100));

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

/* ------------------------------- 正在播放 ------------------------------- */

interface PlayerCardProps {
  track: TrackInfo | null;
  elapsed: number;
  total: number;
  pct: number;
  paused: boolean;
  talking: boolean;
  running: boolean;
  connected: boolean;
  exporting: boolean;
  onToggle: () => void;
  onNext: () => void;
  onSkipTalk: () => void;
  onExport: () => void;
  onIdent: () => void;
  onHour: () => void;
}

function PlayerCard({
  track,
  elapsed,
  total,
  pct,
  paused,
  talking,
  running,
  connected,
  exporting,
  onToggle,
  onNext,
  onSkipTalk,
  onExport,
  onIdent,
  onHour,
}: PlayerCardProps) {
  const title = track?.title || '等待第一首歌…';
  const artistLine = track
    ? [track.artist, track.album].filter(Boolean).join(' · ')
    : connected
      ? '还没收到 now_playing 事件'
      : '引擎未连接';
  const km = kindMeta(track?.kind);
  const coverKey = track?.title || '__empty__';

  return (
    <section className="card player-card" aria-label="正在播放">
      <div className="player">
        <div className="cover-wrap">
          <div key={coverKey} className="cover cover-anim" aria-hidden="true">
            <span className="cover-char">{firstChar(track?.title ?? '')}</span>
            <span className="cover-label">封面</span>
          </div>
        </div>

        <div className="player-info">
          <div className="np-kicker">
            <span>正在播放</span>
            {km ? <span className={`np-kind${km.cls ? ` ${km.cls}` : ''}`}>{km.label}</span> : null}
            {paused ? <span className="np-kind paused">已暂停</span> : null}
            {connected && !running ? <span className="np-kind paused">引擎已停止</span> : null}
          </div>

          <div className="np-title" title={title}>
            {title}
          </div>
          <div className="np-artist" title={artistLine}>
            {artistLine}
          </div>

          <div
            className="prog"
            role="progressbar"
            aria-label="播放进度"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(pct)}
          >
            <i style={{ width: `${pct}%` }} />
          </div>
          <div className="times">
            <span>{fmtTime(elapsed)}</span>
            <span>{fmtTime(total)}</span>
          </div>

          <div
            className={`wave${paused ? ' paused' : ''}${talking ? ' talking' : ''}`}
            aria-hidden="true"
          >
            {WAVE_BARS.map((h, i) => (
              <i key={i} style={{ '--h': h, '--i': i } as CSSProperties} />
            ))}
          </div>

          <div className="transport">
            <button
              type="button"
              className="btn play primary"
              onClick={onToggle}
              aria-label={paused ? '播放' : '暂停'}
              title={paused ? '播放（空格）' : '暂停（空格）'}
            >
              {paused ? '▶' : '⏸'}
            </button>
            <button type="button" className="btn grow" onClick={onNext} title="下一首（N）">
              下一首 ⏭
            </button>
            <button
              type="button"
              className="btn grow"
              onClick={onSkipTalk}
              title="跳过这段话（S）：跳过口播，继续放歌"
            >
              跳过这段话
            </button>
            <button
              type="button"
              className="btn"
              onClick={onExport}
              disabled={exporting}
              title="用当前配置离线渲染 3 首节目到 out/exports/"
            >
              {exporting ? '导出中…' : '导出节目'}
            </button>
          </div>

          <div className="row chip-row">
            <span className="meta-line">插播</span>
            <button
              type="button"
              className="chip"
              onClick={onIdent}
              title="立刻在音乐上叠一句台标"
            >
              台标
            </button>
            <button
              type="button"
              className="chip"
              onClick={onHour}
              title="立刻在音乐上叠一句整点报时"
            >
              报时
            </button>
          </div>

          <div className="hint">
            <span>
              <kbd className="kbd">空格</kbd> 播放/暂停
            </span>
            <span>
              <kbd className="kbd">N</kbd> 下一首
            </span>
            <span>
              <kbd className="kbd">S</kbd> 跳过这段话
            </span>
            <span>
              <kbd className="kbd">M</kbd> 静音
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}

/* -------------------------------- 演播室 -------------------------------- */

interface StudioCardProps {
  lines: DialogLine[];
  activeLineId: number | null;
  talking: boolean;
  paused: boolean;
  status: ConnStatus;
}

function StudioCard({ lines, activeLineId, talking, paused, status }: StudioCardProps) {
  const boothRef = useRef<HTMLDivElement>(null);
  const lastLine = lines.length > 0 ? lines[lines.length - 1] : null;
  const lastId = lastLine ? lastLine.id : 0;

  // 新台词进来就滚到底（最多保留 50 条由 socket 层负责）
  useEffect(() => {
    const el = boothRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lastId]);

  const activeLine = activeLineId !== null ? lines.find((l) => l.id === activeLineId) ?? null : null;
  const note = paused ? '已暂停' : talking && activeLine ? `${activeLine.host} 正在说` : '现在静场';

  return (
    <section className="card studio-card" aria-label="演播室">
      <h4 className="sec-title">
        演播室 · 正在说
        <span className="sec-note">{note}</span>
      </h4>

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
            const who = line.host === '小满' ? 'a2' : 'a1';
            const speaking = line.id === activeLineId;
            return (
              <div key={line.id} className={`msg ${who}${speaking ? ' speaking' : ''}`}>
                <div className="av" aria-hidden="true">
                  {line.host.slice(-1)}
                </div>
                <div className="msg-body">
                  <div className="who">
                    {line.host}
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

function QueueCard({ queue }: { queue: QueueItem[] }) {
  return (
    <section className="card queue-card" aria-label="接下来">
      <h4 className="sec-title">
        接下来
        <span className="sec-note">{queue.length > 0 ? `${queue.length} 首` : ''}</span>
      </h4>
      {queue.length === 0 ? (
        <div className="queue-empty">队列是空的。引擎开始播歌后，这里会显示接下来的 5 首。</div>
      ) : (
        <div className="queue">
          {queue.map((item, i) => {
            const km = kindMeta(item.kind);
            return (
              <div className="q" key={`${item.start ?? i}-${item.title}-${i}`} title={`${item.title} — ${item.artist}`}>
                <span className="num">{i + 1}</span>
                <span className="q-title">{item.title}</span>
                <span className="muted q-artist">— {item.artist}</span>
                {km ? <span className={`tag${km.cls ? ` ${km.cls}` : ''}`}>{km.label}</span> : null}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

/* --------------------------------- 节奏 --------------------------------- */

interface RhythmDraft {
  speak_every: number;
  long_every: number;
  crossfade: number;
  duck_db: number;
}

function RhythmCard({ config, send }: { config: RadioConfig; send: SendFn }) {
  const [draft, setDraft] = useState<RhythmDraft>({
    speak_every: config.speak_every,
    long_every: config.long_every,
    crossfade: config.crossfade,
    duck_db: config.duck_db,
  });
  const dirtyRef = useRef(false);
  const pendingRef = useRef<Record<string, number>>({});
  const timerRef = useRef<number | undefined>(undefined);
  const configRef = useRef(config);
  configRef.current = config;

  // 引擎的 config 事件回来时对齐（用户正在拖动 / 防抖未发时不覆盖）
  useEffect(() => {
    if (dirtyRef.current) return;
    setDraft({
      speak_every: config.speak_every,
      long_every: config.long_every,
      crossfade: config.crossfade,
      duck_db: config.duck_db,
    });
  }, [config.speak_every, config.long_every, config.crossfade, config.duck_db]);

  useEffect(
    () => () => {
      if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    },
    [],
  );

  const change = (key: keyof RhythmDraft, value: number) => {
    setDraft((d) => ({ ...d, [key]: value }));
    dirtyRef.current = true;
    // duck_db 在引擎里是负数（-15 dB）；滑块展示绝对值
    pendingRef.current[key] = key === 'duck_db' ? -Math.abs(value) : value;
    if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      const payload = pendingRef.current;
      pendingRef.current = {};
      timerRef.current = undefined;
      dirtyRef.current = false;
      const ok = Object.keys(payload).length > 0 ? send('set_config', payload) : true;
      if (!ok) {
        const c = configRef.current;
        setDraft({
          speak_every: c.speak_every,
          long_every: c.long_every,
          crossfade: c.crossfade,
          duck_db: c.duck_db,
        });
      }
    }, 300);
  };

  const speakDisplay = draft.speak_every > 0 ? `每 ${draft.speak_every} 首` : '关';
  const longDisplay = draft.long_every > 0 ? `每 ${draft.long_every} 首` : '关';

  return (
    <section className="card rhythm-card" aria-label="节奏">
      <h4 className="sec-title">
        节奏
        <span className="sec-note">拖动即生效 · 停手 300ms 后发给引擎</span>
      </h4>
      <div className="rhythm-grid">
        <Slider
          label="串场频率"
          min={1}
          max={5}
          value={draft.speak_every > 0 ? clamp(draft.speak_every, 1, 5) : 1}
          display={speakDisplay}
          onChange={(v) => change('speak_every', v)}
          title="speak_every：每几首之间串一次场（1-5）"
        />
        <Slider
          label="长聊频率"
          min={2}
          max={10}
          value={draft.long_every > 0 ? clamp(draft.long_every, 2, 10) : 2}
          display={longDisplay}
          onChange={(v) => change('long_every', v)}
          title="long_every：每几首来一段长口播（2-10）"
        />
        <Slider
          label="交叉淡化"
          min={0}
          max={8}
          step={0.5}
          value={clamp(draft.crossfade, 0, 8)}
          display={`${clamp(draft.crossfade, 0, 8).toFixed(1)} s`}
          onChange={(v) => change('crossfade', v)}
          title="crossfade：两首歌交叉淡化秒数（0-8s）"
        />
        <Slider
          label="说话时压低"
          min={6}
          max={24}
          value={clamp(Math.abs(draft.duck_db), 6, 24)}
          display={`−${Math.round(clamp(Math.abs(draft.duck_db), 6, 24))} dB`}
          onChange={(v) => change('duck_db', v)}
          title="duck_db：口播时音乐压低多少 dB（6-24dB）"
        />
      </div>
    </section>
  );
}

/* ------------------------------- 电台页面 ------------------------------- */

export default function RadioPage({ rt }: { rt: RadioSocket }) {
  const { track, progress, paused, status, lines, queue, config, send, request, running, exporting } = rt;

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

  const frozen = paused || status !== 'connected';
  const pos = useSmoothedPos(progress, frozen);
  const elapsed = Math.max(0, (pos - progress.start) / SAMPLE_RATE);
  const total = Math.max(0, progress.total / SAMPLE_RATE);
  const pct = progress.total > 0 ? clamp(((pos - progress.start) / progress.total) * 100, 0, 100) : 0;

  const talkAt = typeof track?.talk_at === 'number' ? track.talk_at : null;
  const talking = !paused && talkAt !== null && pos >= talkAt && pos < talkAt + TALK_WINDOW;
  const activeLineId = useMemo(() => (talking ? findActiveLine(lines, pos) : null), [talking, lines, pos]);

  return (
    <div className="page radio-page">
      <div className="radio-grid">
        <div className="radio-main">
          <PlayerCard
            track={track}
            elapsed={elapsed}
            total={total}
            pct={pct}
            paused={paused}
            talking={talking}
            running={running}
            connected={status === 'connected'}
            exporting={exporting}
            onToggle={() => send('toggle')}
            onNext={() => send('next')}
            onSkipTalk={() => send('skip_talk')}
            onExport={exportShow}
            onIdent={() => send('quick_cart', { id: 'ident' })}
            onHour={() => send('quick_cart', { id: 'hour' })}
          />
          <RhythmCard config={config} send={send} />
        </div>
        <aside className="studio-col">
          <StudioCard
            lines={lines}
            activeLineId={activeLineId}
            talking={talking}
            paused={paused}
            status={status}
          />
          <QueueCard queue={queue} />
        </aside>
      </div>
    </div>
  );
}
