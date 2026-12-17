import { useCallback, useEffect, useRef, useState } from 'react';
import Slider from '../components/Slider';
import Toggle from '../components/Toggle';
import { playBase64Audio, stopAudio } from '../lib/audio';
import type { ThemeMode } from '../lib/theme';
import { toast } from '../lib/toast';
import { clamp } from '../lib/format';
import { voiceName } from '../lib/voices';
import type { ConfigSummary, RadioConfig, RequestFn, SendFn } from '../types';

const DEFAULT_TEST_TEXT = '你好，这里是夜航船，我是你的电台主持人。';

interface SettingsPageProps {
  config: RadioConfig;
  send: SendFn;
  request: RequestFn;
  connected: boolean;
  statusDetail: string;
  wsUrl: string;
  themeMode: ThemeMode;
  onThemeMode: (mode: ThemeMode) => void;
}

interface TestLlmAck {
  ok?: boolean;
  model?: string;
  latency_sec?: number;
  reply?: string;
  error?: string;
}

interface TestTtsAck {
  mime: string;
  audio_base64: string;
  duration: number;
  engine: string;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function normalizeSummary(d: Partial<ConfigSummary> | null | undefined): ConfigSummary {
  const tts = (d?.tts ?? {}) as Partial<ConfigSummary['tts']>;
  const llm = (d?.llm ?? {}) as Partial<ConfigSummary['llm']>;
  return {
    llm: {
      model: typeof llm.model === 'string' ? llm.model : '',
      base_url: typeof llm.base_url === 'string' ? llm.base_url : '',
      key_set: llm.key_set === true,
    },
    tts: {
      engine: typeof tts.engine === 'string' ? tts.engine : '',
      label: typeof tts.label === 'string' ? tts.label : '',
      voice_id: typeof tts.voice_id === 'string' ? tts.voice_id : '',
      key_set: tts.key_set === true,
      engines: Array.isArray(tts.engines) ? tts.engines : [],
    },
    hosts: Array.isArray(d?.hosts) ? d!.hosts : [],
    music_dirs: Array.isArray(d?.music_dirs) ? d!.music_dirs : [],
    persona: {
      show: typeof d?.persona?.show === 'string' ? d.persona.show : '',
      city: typeof d?.persona?.city === 'string' ? d.persona.city : '',
    },
    letters: {
      every: typeof d?.letters?.every === 'number' ? d.letters.every : 4,
      auto_generate: d?.letters?.auto_generate === true,
      pending: typeof d?.letters?.pending === 'number' ? d.letters.pending : 0,
    },
    radio: (d?.radio ?? {}) as Partial<RadioConfig>,
    volume: typeof d?.volume === 'number' ? d.volume : 70,
    muted: d?.muted === true,
  };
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
  request,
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

  // config_summary：连上引擎后取一次；切换引擎 / 测试后刷新
  const [summary, setSummary] = useState<ConfigSummary | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [testText, setTestText] = useState(DEFAULT_TEST_TEXT);
  const [llmBusy, setLlmBusy] = useState(false);
  const [llmResult, setLlmResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [ttsBusy, setTtsBusy] = useState(false);
  const [ttsResult, setTtsResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [switching, setSwitching] = useState<string | null>(null);
  const refreshTimerRef = useRef<number | undefined>(undefined);

  // 节目名 / 城市：初始值来自 config_summary.persona，只在首次读到摘要时填一次
  const [showName, setShowName] = useState('');
  const [cityName, setCityName] = useState('');
  const personaInitRef = useRef(false);
  useEffect(() => {
    if (!summary || personaInitRef.current) return;
    personaInitRef.current = true;
    setShowName(summary.persona.show);
    setCityName(summary.persona.city);
  }, [summary]);

  const savePersona = () => {
    const ok = send('set_config', {
      persona: { show: showName.trim(), city: cityName.trim() },
    });
    if (ok) toast('节目信息已保存');
  };

  const loadSummary = useCallback(async () => {
    try {
      const data = await request<Partial<ConfigSummary>>('get_config');
      setSummary(normalizeSummary(data));
      setLoadError(null);
    } catch (e) {
      setLoadError(errText(e));
    }
  }, [request]);

  useEffect(() => {
    if (!connected) return;
    void loadSummary();
  }, [connected, loadSummary]);

  useEffect(
    () => () => {
      if (refreshTimerRef.current !== undefined) window.clearTimeout(refreshTimerRef.current);
      stopAudio();
    },
    [],
  );

  const switchEngine = (name: string) => {
    setSwitching(name);
    // 切引擎会重建 TTS（可能失败，失败由 ack 的 ok:false 统一弹 toast）
    const ok = send('set_config', { tts_engine: name });
    if (!ok) {
      setSwitching(null);
      toast('还没连上引擎，切换没有发出去', 'warn');
      return;
    }
    if (refreshTimerRef.current !== undefined) window.clearTimeout(refreshTimerRef.current);
    // 重建完成后（ack）刷新一次配置摘要
    refreshTimerRef.current = window.setTimeout(() => {
      refreshTimerRef.current = undefined;
      setSwitching(null);
      void loadSummary();
    }, 1500);
  };

  const testLlm = async () => {
    if (llmBusy) return;
    setLlmBusy(true);
    setLlmResult(null);
    const text = testText.trim();
    try {
      const data = await request<TestLlmAck>('test_llm', text ? { text } : {});
      if (data && data.ok === false) throw new Error(data.error || '模型返回失败');
      const latency = typeof data?.latency_sec === 'number' ? data.latency_sec.toFixed(2) : '–';
      setLlmResult({
        ok: true,
        text: `${latency} s · ${data?.model || summary?.llm.model || '?'}：${data?.reply ?? ''}`,
      });
    } catch (e) {
      const msg = errText(e);
      setLlmResult({ ok: false, text: msg });
      toast(`「测一下」失败：${msg}`, 'warn');
    } finally {
      setLlmBusy(false);
    }
  };

  const testTts = async () => {
    if (ttsBusy) return;
    setTtsBusy(true);
    setTtsResult(null);
    const text = testText.trim();
    try {
      const data = await request<TestTtsAck>('test_tts', text ? { text } : {});
      if (!data || !data.audio_base64) throw new Error('引擎没有返回音频');
      const ok = playBase64Audio(data.mime || 'audio/wav', data.audio_base64);
      if (!ok) throw new Error('无法播放返回的音频');
      const dur = typeof data.duration === 'number' ? data.duration.toFixed(2) : '–';
      setTtsResult({
        ok: true,
        text: `${dur} s · 引擎 ${data.engine || summary?.tts.engine || '?'}`,
      });
    } catch (e) {
      const msg = errText(e);
      setTtsResult({ ok: false, text: msg });
      toast(`「测一句」失败：${msg}`, 'warn');
    } finally {
      setTtsBusy(false);
    }
  };

  const noSummaryHint = !connected
    ? '未连接引擎，暂时读不到配置摘要。'
    : loadError
      ? `读取配置失败：${loadError}`
      : '正在读取配置…';

  const tts = summary?.tts;
  const engines = tts?.engines ?? [];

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
        <h4 className="sec-title">
          节目
          <span className="sec-note">
            {summary && (summary.persona.show || summary.persona.city)
              ? `${summary.persona.show || '—'} · ${summary.persona.city || '—'}`
              : ''}
          </span>
        </h4>
        {summary ? (
          <div className="field-row">
            <input
              type="text"
              value={showName}
              onChange={(e) => setShowName(e.target.value)}
              aria-label="节目名"
              placeholder="节目名，例如 夜航船"
              spellCheck={false}
            />
            <input
              type="text"
              value={cityName}
              onChange={(e) => setCityName(e.target.value)}
              aria-label="城市"
              placeholder="城市，例如 成都"
              spellCheck={false}
            />
            <button type="button" className="btn primary" onClick={savePersona} disabled={!connected}>
              保存
            </button>
          </div>
        ) : (
          <div className="hint">{noSummaryHint}</div>
        )}
        <div className="hint">节目名与城市会写进主持人台词，并落盘到 settings.json。</div>
      </section>

      <section className="card">
        <h4 className="sec-title">
          大模型（写词）
          <span className="sec-note">
            {summary ? (summary.llm.key_set ? '密钥已配置' : '密钥未配置') : ''}
          </span>
        </h4>
        {summary ? (
          <>
            <div className="kv-row">
              <span className="kv-key">模型</span>
              <span className="kv-val">{summary.llm.model || '—'}</span>
            </div>
            <div className="kv-row">
              <span className="kv-key">接口地址</span>
              <span className="kv-val">{summary.llm.base_url || '—'}</span>
            </div>
            <div className="kv-row">
              <span className="kv-key">API Key</span>
              <span className={`badge ${summary.llm.key_set ? 'ok' : 'fail'}`}>
                {summary.llm.key_set ? '已配置' : '未配置'}
              </span>
            </div>
          </>
        ) : (
          <div className="hint">{noSummaryHint}</div>
        )}
        <div className="field-row" style={{ marginTop: 10 }}>
          <input
            type="text"
            value={testText}
            onChange={(e) => setTestText(e.target.value)}
            aria-label="测试句子"
            placeholder="测试句子"
            spellCheck={false}
          />
          <button type="button" className="btn" onClick={() => void testLlm()} disabled={llmBusy || !connected}>
            {llmBusy ? '测试中…' : '测一下'}
          </button>
        </div>
        {llmResult ? (
          <div className="hint" style={{ color: llmResult.ok ? undefined : 'var(--danger)' }}>
            {llmResult.ok ? `耗时 ${llmResult.text}` : `失败：${llmResult.text}`}
          </div>
        ) : null}
        <div className="hint">密钥在 secrets.toml，此处仅显示是否已配置。</div>
      </section>

      <section className="card">
        <h4 className="sec-title">
          语音（说话）
          <span className="sec-note">{tts ? tts.engine : ''}</span>
        </h4>
        {summary && tts ? (
          <>
            <div className="kv-row">
              <span className="kv-key">当前引擎</span>
              <span className="kv-val">{tts.label || tts.engine || '—'}</span>
            </div>
            <div className="kv-row">
              <span className="kv-key">音色</span>
              <span className="kv-val">{tts.voice_id ? voiceName(tts.voice_id) : '—'}</span>
            </div>
            <div className="kv-row">
              <span className="kv-key">API Key</span>
              <span className={`badge ${tts.key_set ? 'ok' : 'fail'}`}>
                {tts.key_set ? '已配置' : '未配置'}
              </span>
            </div>
          </>
        ) : (
          <div className="hint">{noSummaryHint}</div>
        )}

        {engines.length > 0 ? (
          <>
            <div className="meta-line" style={{ margin: '10px 0 2px' }}>
              可用引擎（点一行切换，仅已配置的可选）
            </div>
            {engines.map((eng) => {
              const current = eng.current || eng.name === tts?.engine;
              const canSwitch = eng.configured && !current && connected && switching === null;
              return (
                <div className="vrow" key={eng.name}>
                  <button
                    type="button"
                    className="mini"
                    disabled={!canSwitch}
                    onClick={() => switchEngine(eng.name)}
                    aria-label={`切换到 ${eng.label || eng.name}`}
                    title={
                      current
                        ? '当前引擎'
                        : !eng.configured
                          ? '缺少密钥，无法切换'
                          : `切换到 ${eng.label || eng.name}`
                    }
                  >
                    {current ? '●' : '○'}
                  </button>
                  <span className="vname">{eng.label || eng.name}</span>
                  <span className="vdesc">· {eng.name}</span>
                  {current ? <span className="badge accent">当前</span> : null}
                  {!eng.configured ? <span className="badge fail">未配置</span> : null}
                  <span className="vmeta">
                    {switching === eng.name ? '切换中…' : current ? '使用中' : eng.configured ? '点击切换' : '缺密钥'}
                  </span>
                </div>
              );
            })}
          </>
        ) : null}

        <div className="hint">
          本地 GPU 引擎需自己跑一个 OpenAI 兼容的语音服务（/v1/audio/speech），在 config.toml 的 [tts.local_gpu] 配 base_url。
        </div>

        <div className="field-row" style={{ marginTop: 10 }}>
          <button type="button" className="btn" onClick={() => void testTts()} disabled={ttsBusy || !connected}>
            {ttsBusy ? '合成中…' : '测一句'}
          </button>
          <span className="meta-line">用上面的测试句子走当前引擎合成并播放</span>
        </div>
        {ttsResult ? (
          <div className="hint" style={{ color: ttsResult.ok ? undefined : 'var(--danger)' }}>
            {ttsResult.ok ? `已播放 · 耗时 ${ttsResult.text}` : `失败：${ttsResult.text}`}
          </div>
        ) : null}
        <div className="hint">
          切换 TTS 引擎会重建合成链路，并落盘到 settings.json；缺密钥时引擎会拒绝并在这里提示。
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
