import { useEffect, useRef, useState } from 'react';
import { clamp } from '../lib/format';
import type { RadioConfig, SendFn } from '../types';
import Slider from './Slider';

interface RhythmDraft {
  speak_every: number;
  long_every: number;
  crossfade: number;
  duck_db: number;
}

/**
 * 节奏 4 滑块（侧栏）：串场频率 / 长聊频率 / 交叉淡化 / 说话时压低。
 * 拖动即本地生效，停手 300ms 后合并成一条 set_config 发给引擎；
 * 引擎 config 事件回来时对齐（正在拖动 / 防抖未发时不覆盖）。
 */
export default function RhythmPanel({ config, send }: { config: RadioConfig; send: SendFn }) {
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
    <section className="rhythm" aria-label="节奏">
      <h4>节奏 / RHYTHM</h4>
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
    </section>
  );
}
