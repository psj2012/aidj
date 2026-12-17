// LRC 解析：把后端返回的 lrc 文本拆成可渲染的歌词行。
// 支持一行多个时间标签（[00:12.34][01:02.34]副歌）、[mm:ss] / [mm:ss.xx] / [mm:ss.xxx]，
// 过滤空行；作词/作曲等无时间轴的署名行保留并标记为 meta（渲染时弱化）。

export interface LrcLine {
  /** 秒；null 表示这行没有时间标签（纯文本歌词或署名行） */
  time: number | null;
  text: string;
  /** 作词 / 作曲 / 编曲 等署名行，渲染时弱化 */
  meta: boolean;
}

/** 行首单个时间标签：[mm:ss] / [mm:ss.xx] / [mm:ss:xx] / [mm:ss.xxx]，分钟允许 1~3 位 */
const TIME_TAG_AT_START = /^\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/;
/** 行内逐字时间标签（增强型 LRC，例如 <00:12.34>），解析时剥掉 */
const WORD_TIME_TAG = /<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>/g;
/** 元数据标签：[ti:晴天] [ar:周杰伦] [offset:+500] …（key 必须是纯字母/#，避免吃掉 [00:12]） */
const META_TAG = /^\[([a-zA-Z#]+):([^\]]*)\]\s*$/;
/** 署名行：作词 : 周杰伦 / 曲：某某 / 编曲：某某 … */
const CREDIT_LINE =
  /^(作词|作曲|编曲|填词|词|曲|编|制作人|制作|监制|出品|发行|混音|母带|录音|和声|配唱|吉他|贝斯|鼓|键盘|弦乐|策划|统筹|企划|OP|SP)\s*[:：/／]/i;

function fractionToSec(frac: string | undefined): number {
  if (!frac) return 0;
  // .5 → 0.5s；.45 → 0.45s；.456 → 0.456s
  return Number(`0.${frac}`);
}

/** 写歌词（刷新 / 重试）时用的曲目 key：title|artist|path 任一变化都视为换歌。 */
export function trackLyricsKey(
  t: { title?: string; artist?: string; path?: string } | null | undefined,
): string {
  if (!t || !t.title) return '';
  return `${t.title}\u0001${t.artist || ''}\u0001${t.path || ''}`;
}

/**
 * 解析 LRC。
 * - 有时间标签的行按时间升序排好；同一行多个时间标签展开成多行。
 * - 没有时间标签的普通行（署名 / 纯文本歌词）保持原顺序排在前面，time 为 null。
 * - [offset:±ms] 按 LRC 约定生效（正值让歌词提前）。
 * - 空行（含只有时间标签没有文字的行）被过滤。
 */
export function parseLrc(lrc: string): LrcLine[] {
  if (!lrc) return [];
  const plain: LrcLine[] = [];
  const timed: Array<{ time: number; order: number; text: string }> = [];
  let offsetSec = 0;
  let order = 0;

  for (const rawLine of lrc.split(/\r?\n/)) {
    const raw = rawLine.trim();
    if (!raw) continue;

    // 1) 整行就是一个元数据标签
    const metaMatch = META_TAG.exec(raw);
    if (metaMatch) {
      const key = metaMatch[1].toLowerCase();
      if (key === 'offset') {
        const ms = Number(metaMatch[2].trim());
        if (Number.isFinite(ms)) offsetSec = ms / 1000;
      }
      continue;
    }

    // 2) 剥掉行首所有时间标签
    let rest = raw;
    const times: number[] = [];
    for (;;) {
      const m = TIME_TAG_AT_START.exec(rest);
      if (!m) break;
      times.push(Number(m[1]) * 60 + Number(m[2]) + fractionToSec(m[3]));
      rest = rest.slice(m[0].length);
    }

    // 3) 清掉增强型逐字标签和残留空白
    const text = rest.replace(WORD_TIME_TAG, '').trim();
    if (!text) continue; // 过滤空行

    if (times.length > 0) {
      for (const t of times) {
        timed.push({ time: Math.max(0, t - offsetSec), order: order++, text });
      }
    } else {
      plain.push({ time: null, text, meta: CREDIT_LINE.test(text) });
    }
  }

  timed.sort((a, b) => a.time - b.time || a.order - b.order);

  return [
    ...plain,
    ...timed.map((t) => ({ time: t.time, text: t.text, meta: false })),
  ];
}

/** 是否有可用的时间轴（全是纯文本时为 false，界面应关闭高亮） */
export function hasSyncedLines(lines: LrcLine[]): boolean {
  return lines.some((l) => l.time !== null);
}

/** 当前播放秒数对应的歌词行下标；还没到第一句时返回 -1 */
export function findActiveLine(lines: LrcLine[], sec: number): number {
  for (let i = lines.length - 1; i >= 0; i -= 1) {
    const t = lines[i].time;
    if (t !== null && t <= sec) return i;
  }
  return -1;
}

/** 来源胶囊文案；空串表示不显示 */
export function lyricsSourceLabel(source: string): string {
  switch (source) {
    case 'embedded':
      return '内嵌';
    case 'lrc_file':
      return '本地文件';
    case 'netease':
      return '网易云';
    default:
      return '';
  }
}
