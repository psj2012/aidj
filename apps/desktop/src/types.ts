// 控制面协议类型（与 aidj/server.py + aidj/engine.py 对齐）

export type ConnStatus = 'connecting' | 'connected' | 'reconnecting' | 'disconnected';

export interface TrackInfo {
  title: string;
  artist: string;
  album?: string;
  /** 本地音频绝对路径（后端 now_playing / snapshot.track 都带；用于查内嵌 / 同名 .lrc 歌词） */
  path?: string;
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
  track?: { title: string; artist: string; album?: string; path?: string } | null;
  start?: number;
  length?: number;
  queue?: QueueItem[];
  hosts?: HostInfo[];
  config?: Partial<RadioConfig>;
  volume?: number;
  muted?: boolean;
  persona?: { show: string; city: string };
}

/* --------------------------- M2 控制面扩展类型 --------------------------- */

/** library_info：库级统计 + 目录列表 */
export interface LibraryDir {
  path: string;
  count: number;
  exists: boolean;
}

export interface LibraryTrack {
  path: string;
  title: string;
  artist: string;
  album?: string;
  duration: number;
}

export interface LibraryInfo {
  count: number;
  total_seconds: number;
  dirs: LibraryDir[];
  tracks: LibraryTrack[];
}

/** letters_list / letters_generate / letters_changed 里的单封来信 */
export interface Letter {
  id: string;
  sender: string;
  city: string;
  song?: string;
  text: string;
  created?: string | number;
  used: boolean;
}

/** get_config → config_summary.tts.engines 里的一项 */
export interface TtsEngineInfo {
  name: string;
  label: string;
  configured: boolean;
  current: boolean;
}

/** get_config 的 ack data */
export interface ConfigSummary {
  llm: { model: string; base_url: string; key_set: boolean };
  tts: {
    engine: string;
    label: string;
    voice_id: string;
    key_set: boolean;
    engines: TtsEngineInfo[];
  };
  hosts: { name: string; voice_id: string }[];
  music_dirs: string[];
  letters: { every: number; auto_generate: boolean; pending: number };
  persona: { show: string; city: string };
  radio: Partial<RadioConfig>;
  volume: number;
  muted: boolean;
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

/** 歌词来源：内嵌标签 / 同名 .lrc 文件 / 网易云在线 / 没找到 */
export type LyricsSource = 'embedded' | 'lrc_file' | 'netease' | 'none';

/** request('lyrics', { title, artist, path }) 的 ack data */
export interface LyricsPayload {
  lrc: string;
  synced: boolean;
  source: LyricsSource;
  title?: string;
  artist?: string;
}

/** 发命令并等对应 cmd 的 ack；ok:false 时 reject */
export type RequestFn = <T = any>(cmd: string, payload?: Record<string, unknown>) => Promise<T>;
