import { useEffect, useRef, useState } from 'react';
import Slider from '../components/Slider';
import Toggle from '../components/Toggle';
import type { ThemeMode } from '../lib/theme';
import { toast } from '../lib/toast';
import { clamp } from '../lib/format';
import type { RadioConfig, SendFn } from '../types';

interface SettingsPageProps {
  config: RadioConfig;
  send: SendFn;
  connected: boolean;
  statusDetail: string;
  wsUrl: string;
  themeMode: ThemeMode;
  onThemeMode: (mode: ThemeMode) => void;
}

/** 每封来信间隔：拖动防抖 300ms，发 set_config letter_every（引擎支持）。 */
function LetterEvery({ value, send }: { value: number; send: SendFn }) {
  const [draft, setDraft] = useState(value);
  const dirtyRef = useRef(false);
  const timerRef = useRef<number | undefined>(undefined);
  const latestRef = useRef(value);
  latestRef.current = value;

  useEffect(() => {
    if (!dirtyRef.current) setDraft(value);
  }, [value]);

  useEffect(
    () => () => {
      if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    },
    [],
  );

  const change = (v: number) => {
    setDraft(v);
    dirtyRef.current = true;
    if (timerRef.current !== undefined) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => {
      timerRef.current = undefined;
      dirtyRef.current = false;
      if (!send('set_config', { letter_every: v })) setDraft(latestRef.current);
    }, 300);
  };

  const shown = clamp(draft, 1, 10);
  return (
    <Slider
      label="每封来信间隔"
      min={1}
      max={10}
      value={shown}
      display={`每 ${shown} 首`}
      onChange={change}
      title="letter_every：每几首插一封来信（1-10）"
    />
  );
}

export default function SettingsPage({
  config,
  send,
  connected,
  statusDetail,
  wsUrl,
  themeMode,
  onThemeMode,
}: SettingsPageProps) {
  // 情感标签走引擎（set_config emotion_tags）；乐观显示，等 config 事件对齐
  const [pendingTags, setPendingTags] = useState<boolean | null>(null);
  const tagsOn = pendingTags ?? config.emotion_tags;
  useEffect(() => {
    setPendingTags(null);
  }, [config.emotion_tags]);
  const flipTags = () => {
    const next = !tagsOn;
    if (send('set_config', { emotion_tags: next })) setPendingTags(next);
  };

  // 仅本地 state 的开关（引擎暂未提供对应命令）
  const [opening, setOpening] = useState(true);
  const [autostart, setAutostart] = useState(false);
  const [keepLogs, setKeepLogs] = useState(true);

  return (
    <div className="page page-narrow">
      <section className="card">
        <h4 className="sec-title">
          控制面
          <span className="sec-note">{connected ? '已连接引擎' : statusDetail}</span>
        </h4>
        <div className="kv-row">
          <span className="kv-key">WebSocket</span>
          <code className="kv-val">{wsUrl}</code>
        </div>
        <div className="kv-row">
          <span className="kv-key">鉴权</span>
          <span className="meta-line">连上后第一条消息发 {'{"type":"auth","token":…}'}（token 来自 URL ?token=）</span>
        </div>
      </section>

      <section className="card">
        <h4 className="sec-title">大模型（写词）</h4>
        <div className="form-stack">
          <input
            type="text"
            defaultValue="https://st8tp3ajl0df3n8b8l8qu.apigateway-cn-beijing.volceapi.com/v1"
            aria-label="大模型接口地址"
            spellCheck={false}
          />
          <input type="text" defaultValue="doubao-seed-2.1-pro" aria-label="大模型名称" spellCheck={false} />
          <div className="field-row">
            <input type="text" defaultValue="sk-••••••••••••••••" aria-label="大模型 API Key（已打码）" spellCheck={false} />
            <button type="button" className="btn" onClick={() => toast('「测一下」需要引擎支持')}>
              测一下
            </button>
          </div>
        </div>
        <div className="hint">key 一律打码显示，编辑时才展开（当前为占位，未接引擎）。</div>
      </section>

      <section className="card">
        <h4 className="sec-title">语音（说话）</h4>
        <div className="form-stack">
          <select defaultValue="volc3" aria-label="语音合成通道">
            <option value="volc3">豆包语音合成 3.0（volc3）</option>
            <option value="edge">Edge（免费）</option>
            <option value="kokoro">Kokoro（本地离线）</option>
          </select>
          <div className="field-row">
            <input
              type="text"
              defaultValue="efd••••••-••••-••••-••••-••••••••••"
              aria-label="语音 API Key（已打码）"
              spellCheck={false}
            />
            <button type="button" className="btn" onClick={() => toast('「测一句」需要引擎支持')}>
              测一句
            </button>
          </div>
        </div>
      </section>

      <section className="card">
        <h4 className="sec-title">通用</h4>
        <div className="settings-grid">
          <div>
            <LetterEvery value={config.letter_every} send={send} />
            <Toggle
              on={tagsOn}
              onChange={flipTags}
              label="情感标签（[sighs] 这类）"
              hint="实时生效"
            />
            <Toggle on={opening} onChange={setOpening} label="开场台呼" hint="仅本地" />
            <Toggle on={autostart} onChange={setAutostart} label="开机自启 / 托盘常驻" hint="仅本地" />
            <Toggle on={keepLogs} onChange={setKeepLogs} label="崩溃时保留日志" hint="仅本地" />
          </div>
          <div className="setting-side">
            <span className="kv-key">主题</span>
            <select
              value={themeMode}
              onChange={(e) => onThemeMode(e.target.value as ThemeMode)}
              aria-label="主题"
            >
              <option value="night">夜间台（默认，深色）</option>
              <option value="light">日间台（浅色）</option>
              <option value="system">跟随系统</option>
            </select>
            <div className="hint">深浅色只换 CSS 变量，不写死颜色。</div>
            <div className="hint">
              模式：<code className="kv-val">{config.mode}</code>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
