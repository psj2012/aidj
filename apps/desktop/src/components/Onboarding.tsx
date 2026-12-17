import { useEffect, useRef, useState } from 'react';
import { toast } from '../lib/toast';
import type { RequestFn } from '../types';

const DISMISS_KEY = 'aidj:onboarding-dismissed';

interface SetupStatus {
  ready: boolean;
  has_llm_key?: boolean;
  has_volc3_key?: boolean;
  llm_base_url?: string;
  llm_model?: string;
  config_path?: string;
  secrets_path?: string;
}

interface OnboardingProps {
  request: RequestFn;
  connected: boolean;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function readDismissed(): boolean {
  try {
    return window.sessionStorage.getItem(DISMISS_KEY) === '1';
  } catch {
    return false;
  }
}

function writeDismissed(): void {
  try {
    window.sessionStorage.setItem(DISMISS_KEY, '1');
  } catch {
    /* ignore */
  }
}

/**
 * 首次配置引导弹窗（附录 C：setup_status / save_secrets）。
 * 连上引擎后调一次 setup_status；ready=false 且本次会话未点过「稍后再说」就弹出。
 */
export default function Onboarding({ request, connected }: OnboardingProps) {
  const [open, setOpen] = useState(false);
  const [llmBaseUrl, setLlmBaseUrl] = useState('');
  const [llmModel, setLlmModel] = useState('');
  const [llmApiKey, setLlmApiKey] = useState('');
  const [volc3ApiKey, setVolc3ApiKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [secretsPath, setSecretsPath] = useState('');
  const [configPath, setConfigPath] = useState('');
  const checkedRef = useRef(false);
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    return () => {
      aliveRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!connected || checkedRef.current) return;
    if (readDismissed()) {
      checkedRef.current = true;
      return;
    }
    checkedRef.current = true;
    request<SetupStatus>('setup_status')
      .then((data) => {
        if (!aliveRef.current || !data) return;
        setLlmBaseUrl(typeof data.llm_base_url === 'string' ? data.llm_base_url : '');
        setLlmModel(typeof data.llm_model === 'string' ? data.llm_model : '');
        setSecretsPath(typeof data.secrets_path === 'string' ? data.secrets_path : '');
        setConfigPath(typeof data.config_path === 'string' ? data.config_path : '');
        if (data.ready === false) setOpen(true);
      })
      .catch(() => {
        // 引擎未实现 setup_status 或暂时读不到时静默跳过，不打扰正常使用
        checkedRef.current = false;
      });
  }, [connected, request]);

  if (!open) return null;

  const close = () => {
    setOpen(false);
    setError(null);
  };

  const dismiss = () => {
    writeDismissed();
    close();
  };

  const save = async () => {
    if (busy) return;
    const key = llmApiKey.trim();
    if (!key) {
      setError('请填写 LLM API Key');
      return;
    }
    const payload: Record<string, unknown> = { llm_api_key: key };
    const baseUrl = llmBaseUrl.trim();
    const model = llmModel.trim();
    const volcKey = volc3ApiKey.trim();
    if (baseUrl) payload.llm_base_url = baseUrl;
    if (model) payload.llm_model = model;
    if (volcKey) payload.volc3_api_key = volcKey;

    setBusy(true);
    setError(null);
    try {
      const data = await request<SetupStatus>('save_secrets', payload);
      if (data && data.ready === true) {
        setLlmApiKey('');
        setVolc3ApiKey('');
        close();
        toast('配置完成');
      } else {
        setError('已保存，但仍未就绪：请检查 LLM API Key 是否正确填写并重试');
      }
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="modal-overlay" role="presentation">
      <div
        className="modal-card"
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-title"
      >
        <div className="eyebrow">
          <span className="eyebrow-txt">首次使用引导 · FIRST RUN</span>
        </div>
        <h4 className="sec-title" id="onboarding-title">
          开始之前 · 配置密钥
        </h4>
        <div className="hint" style={{ marginTop: 0, marginBottom: 14 }}>
          填入大模型 API Key 就可以开始播音。密钥会写入 config.toml 同目录的 secrets.toml，不会进 git。
        </div>

        <div className="form-stack">
          <label className="field-label" htmlFor="onboarding-base-url">
            LLM Base URL
          </label>
          <input
            id="onboarding-base-url"
            type="text"
            value={llmBaseUrl}
            onChange={(e) => setLlmBaseUrl(e.target.value)}
            placeholder="https://ark.cn-beijing.volces.com/api/v3"
            spellCheck={false}
          />

          <label className="field-label" htmlFor="onboarding-llm-key">
            LLM API Key（必填）
          </label>
          <input
            id="onboarding-llm-key"
            type="password"
            autoComplete="off"
            value={llmApiKey}
            onChange={(e) => setLlmApiKey(e.target.value)}
            placeholder="粘贴大模型 API Key"
            spellCheck={false}
          />

          <label className="field-label" htmlFor="onboarding-volc-key">
            豆包语音 3.0 API Key（选填）
          </label>
          <input
            id="onboarding-volc-key"
            type="password"
            autoComplete="off"
            value={volc3ApiKey}
            onChange={(e) => setVolc3ApiKey(e.target.value)}
            placeholder="不填会退化到无情感标签 / 其他引擎"
            spellCheck={false}
          />

          <label className="field-label" htmlFor="onboarding-llm-model">
            LLM 模型名
          </label>
          <input
            id="onboarding-llm-model"
            type="text"
            value={llmModel}
            onChange={(e) => setLlmModel(e.target.value)}
            placeholder="doubao-seed-2.1-pro"
            spellCheck={false}
          />
        </div>

        {error ? (
          <div className="hint" style={{ color: 'var(--danger)' }} role="alert">
            {error}
          </div>
        ) : null}

        {secretsPath || configPath ? (
          <div className="hint">
            写入位置：<code className="kv-val">{secretsPath || configPath}</code>
          </div>
        ) : null}

        <div className="modal-actions">
          <button type="button" className="btn" onClick={dismiss} disabled={busy}>
            稍后再说
          </button>
          <button type="button" className="btn primary" onClick={() => void save()} disabled={busy}>
            {busy ? '保存中…' : '保存并开始'}
          </button>
        </div>
      </div>
    </div>
  );
}
