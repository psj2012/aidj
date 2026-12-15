import { useCallback, useEffect, useRef, useState } from 'react';
import {
  DEFAULT_CONFIG,
  type ConnStatus,
  type DialogLine,
  type HostInfo,
  type ProgressInfo,
  type QueueItem,
  type RadioConfig,
  type SendFn,
  type Snapshot,
  type TrackInfo,
} from '../types';
import { toast } from './toast';

export interface ConnectParams {
  ws: string;
  token: string;
}

/** 从 URL 读 ?ws=ws://127.0.0.1:8765&token=xxx；默认 ws://127.0.0.1:8765、token 空。 */
export function readConnectParams(): ConnectParams {
  const q = new URLSearchParams(window.location.search);
  const ws = (q.get('ws') || '').trim() || 'ws://127.0.0.1:8765';
  const token = q.get('token') ?? '';
  return { ws, token };
}

export interface EngineError {
  where: string;
  message: string;
  ts: number;
}

export interface RadioSocket {
  status: ConnStatus;
  statusDetail: string;
  paused: boolean;
  running: boolean;
  track: TrackInfo | null;
  progress: ProgressInfo;
  queue: QueueItem[];
  lines: DialogLine[];
  config: RadioConfig;
  hosts: HostInfo[];
  engineError: EngineError | null;
  clearEngineError: () => void;
  send: SendFn;
}

const MAX_LINES = 50;
const MAX_QUEUE = 5;

function num(v: unknown, fallback: number): number {
  return typeof v === 'number' && Number.isFinite(v) ? v : fallback;
}

function str(v: unknown, fallback = ''): string {
  return typeof v === 'string' ? v : fallback;
}

export function useRadioSocket({ ws, token }: ConnectParams): RadioSocket {
  const [status, setStatus] = useState<ConnStatus>('connecting');
  const [statusDetail, setStatusDetail] = useState('正在连接引擎…');
  const [paused, setPaused] = useState(false);
  const [running, setRunning] = useState(false);
  const [track, setTrack] = useState<TrackInfo | null>(null);
  const [progress, setProgress] = useState<ProgressInfo>({ pos: 0, start: 0, total: 0 });
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [lines, setLines] = useState<DialogLine[]>([]);
  const [config, setConfig] = useState<RadioConfig>(DEFAULT_CONFIG);
  const [hosts, setHosts] = useState<HostInfo[]>([]);
  const [engineError, setEngineError] = useState<EngineError | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const authedRef = useRef(false);
  const lineSeq = useRef(0);

  const clearEngineError = useCallback(() => setEngineError(null), []);

  const send = useCallback<SendFn>((cmd, payload = {}) => {
    const sock = wsRef.current;
    if (!sock || sock.readyState !== WebSocket.OPEN || !authedRef.current) {
      toast(`还没连上引擎，「${cmd}」没有发出去`, 'warn');
      return false;
    }
    try {
      sock.send(JSON.stringify({ type: 'cmd', cmd, payload }));
      return true;
    } catch {
      toast('发送失败：连接已断开', 'warn');
      return false;
    }
  }, []);

  useEffect(() => {
    let disposed = false;
    let attempt = 0; // 连续失败次数，用于退避 1s,2s,4s,8s,10s…
    let authFailed = false;
    let retryTimer: number | undefined;
    let sock: WebSocket | null = null;

    const applyConfig = (patch: Partial<RadioConfig> | undefined, fallback?: Partial<RadioConfig>) => {
      if (!patch) return;
      setConfig((prev) => {
        const base = { ...prev, ...(fallback ?? {}) };
        const next: RadioConfig = { ...base };
        if (typeof patch.speak_every === 'number') next.speak_every = patch.speak_every;
        if (typeof patch.long_every === 'number') next.long_every = patch.long_every;
        if (typeof patch.crossfade === 'number') next.crossfade = patch.crossfade;
        if (typeof patch.duck_db === 'number') next.duck_db = patch.duck_db;
        if (typeof patch.emotion_tags === 'boolean') next.emotion_tags = patch.emotion_tags;
        if (typeof patch.mode === 'string') next.mode = patch.mode;
        if (typeof patch.letter_every === 'number') next.letter_every = patch.letter_every;
        return next;
      });
    };

    const applySnapshot = (snap: Snapshot) => {
      if (typeof snap.paused === 'boolean') setPaused(snap.paused);
      if (typeof snap.running === 'boolean') setRunning(snap.running);
      if (snap.config) applyConfig(snap.config);
      if (Array.isArray(snap.hosts) && snap.hosts.length > 0) setHosts(snap.hosts);
      if (Array.isArray(snap.queue)) setQueue(snap.queue.slice(0, MAX_QUEUE));
      if (snap.track && snap.track.title) {
        const t = snap.track;
        setTrack((prev) => ({
          title: str(t.title),
          artist: str(t.artist),
          album: t.album,
          kind: prev && prev.title === t.title ? prev.kind : undefined,
          start: num(snap.start, 0),
          length: num(snap.length, 0),
          talk_at: prev && prev.title === t.title ? prev.talk_at : null,
        }));
        setProgress({
          pos: num(snap.pos, 0),
          start: num(snap.start, 0),
          total: num(snap.length, 0),
        });
      }
    };

    const applyEvent = (event: string, d: Record<string, unknown>) => {
      switch (event) {
        case 'state': {
          applySnapshot(d as Snapshot);
          break;
        }
        case 'now_playing': {
          setTrack({
            title: str(d.title),
            artist: str(d.artist),
            album: typeof d.album === 'string' ? d.album : undefined,
            kind: typeof d.kind === 'string' ? d.kind : undefined,
            start: num(d.start, 0),
            length: num(d.length, 0),
            talk_at: typeof d.talk_at === 'number' ? d.talk_at : null,
          });
          setProgress({ pos: num(d.start, 0), start: num(d.start, 0), total: num(d.length, 0) });
          setPaused(false);
          setRunning(true);
          break;
        }
        case 'progress': {
          setProgress({ pos: num(d.pos, 0), start: num(d.start, 0), total: num(d.total, 0) });
          break;
        }
        case 'dialog_line': {
          const line: DialogLine = {
            id: ++lineSeq.current,
            host: str(d.host, '主持人'),
            text: str(d.text),
            at: num(d.at, 0),
          };
          if (line.text) {
            setLines((prev) => [...prev, line].slice(-MAX_LINES));
          }
          break;
        }
        case 'queue_changed': {
          const q = Array.isArray(d.queue) ? (d.queue as QueueItem[]) : [];
          setQueue(q.slice(0, MAX_QUEUE));
          break;
        }
        case 'config': {
          applyConfig(d.applied as Partial<RadioConfig> | undefined);
          break;
        }
        case 'paused':
          setPaused(true);
          break;
        case 'resumed':
          setPaused(false);
          break;
        case 'stopped':
          setRunning(false);
          break;
        case 'talk_skipped':
          toast('已跳过这段话');
          break;
        case 'error':
          setEngineError({
            where: str(d.where, 'engine'),
            message: str(d.message, '未知错误'),
            ts: Date.now(),
          });
          break;
        default:
          break;
      }
    };

    const scheduleReconnect = () => {
      if (disposed) return;
      const delay = Math.min(10000, 1000 * 2 ** attempt);
      attempt += 1;
      setStatus('reconnecting');
      setStatusDetail(`连接断开，${Math.round(delay / 1000)} 秒后重试`);
      retryTimer = window.setTimeout(connect, delay);
    };

    const connect = () => {
      if (disposed) return;
      authedRef.current = false;
      authFailed = false;
      if (attempt === 0) {
        setStatus('connecting');
        setStatusDetail('正在连接引擎…');
      } else {
        setStatus('reconnecting');
        setStatusDetail(`重连中（第 ${attempt} 次）`);
      }
      try {
        sock = new WebSocket(ws);
      } catch {
        scheduleReconnect();
        return;
      }
      wsRef.current = sock;

      sock.onopen = () => {
        if (disposed || !sock) return;
        // 协议：连上后第一条 JSON 必须是鉴权，token 不从 query 传。
        try {
          sock.send(JSON.stringify({ type: 'auth', token }));
        } catch {
          /* 交给 onclose 走重连 */
        }
      };

      sock.onmessage = (ev: MessageEvent) => {
        if (disposed) return;
        let msg: Record<string, unknown>;
        try {
          msg = JSON.parse(String(ev.data)) as Record<string, unknown>;
        } catch {
          return;
        }
        switch (msg.type) {
          case 'auth_ok': {
            attempt = 0;
            authedRef.current = true;
            setStatus('connected');
            setStatusDetail(token ? '已连接（已鉴权）' : '已连接');
            break;
          }
          case 'auth_fail': {
            authFailed = true;
            authedRef.current = false;
            setStatus('disconnected');
            setStatusDetail('未连接：token 无效（请检查 ?token=）');
            try {
              sock?.close();
            } catch {
              /* ignore */
            }
            break;
          }
          case 'ack': {
            if (msg.ok === false) {
              toast(`命令 ${str(msg.cmd, '?')} 失败：${str(msg.error, '未知错误')}`, 'warn');
            }
            break;
          }
          case 'error': {
            toast(`服务端错误：${str(msg.message, '未知错误')}`, 'warn');
            break;
          }
          case 'event': {
            const data = (msg.data ?? {}) as Record<string, unknown>;
            applyEvent(str(msg.event), data);
            break;
          }
          default:
            break;
        }
      };

      sock.onclose = () => {
        if (disposed) return;
        authedRef.current = false;
        wsRef.current = null;
        if (authFailed) return; // 鉴权失败不重试，避免死循环
        scheduleReconnect();
      };

      sock.onerror = () => {
        // 浏览器随后一定会触发 onclose，这里不重复处理
      };
    };

    connect();

    return () => {
      disposed = true;
      authedRef.current = false;
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      const s = wsRef.current ?? sock;
      wsRef.current = null;
      if (s) {
        try {
          s.close();
        } catch {
          /* ignore */
        }
      }
    };
  }, [ws, token]);

  return {
    status,
    statusDetail,
    paused,
    running,
    track,
    progress,
    queue,
    lines,
    config,
    hosts,
    engineError,
    clearEngineError,
    send,
  };
}
