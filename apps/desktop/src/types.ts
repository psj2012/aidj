// 控制面协议类型（与 aidj/server.py + aidj/engine.py 对齐）

export type ConnStatus = 'connecting' | 'connected' | 'reconnecting' | 'disconnected';

export interface TrackInfo {
  title: string;
  artist: string;
  album?: string;
  kind?: string;
  start?: number;
  length?: number;
  talk_at?: number | null;
}

export interface QueueItem {
  title: string;
  artist: string;
  kind?: string;
  start?: number;
  length?: number;
}

export interface DialogLine {
  id: number;
  host: string;
  text: string;
  at: number; // 44100Hz 样本位置
}

export interface HostInfo {
  name: string;
  voice_id: string;
}

export interface RadioConfig {
  speak_every: number;
  long_every: number;
  crossfade: number;
  duck_db: number;
  emotion_tags: boolean;
  mode: string;
  letter_every: number;
}

export interface ProgressInfo {
  pos: number;
  start: number;
  total: number;
}

export interface Snapshot {
  running?: boolean;
  paused?: boolean;
  pos?: number;
  track?: { title: string; artist: string; album?: string } | null;
  start?: number;
  length?: number;
  queue?: QueueItem[];
  hosts?: HostInfo[];
  config?: Partial<RadioConfig>;
}

export const SAMPLE_RATE = 44100;

export const DEFAULT_CONFIG: RadioConfig = {
  speak_every: 1,
  long_every: 3,
  crossfade: 3.5,
  duck_db: -15,
  emotion_tags: true,
  mode: 'smart',
  letter_every: 4,
};

export type SendFn = (cmd: string, payload?: Record<string, unknown>) => boolean;
