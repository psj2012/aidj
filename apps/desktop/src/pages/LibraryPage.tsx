import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { playBase64Audio, stopAudio } from '../lib/audio';
import { fmtTime } from '../lib/format';
import { toast } from '../lib/toast';
import type { LibraryInfo, LibraryTrack, RequestFn } from '../types';

const MAX_RENDERED_TRACKS = 200;

interface LibraryPageProps {
  request: RequestFn;
  /** 每次引擎广播 library_changed 都会 +1，用来触发刷新 */
  libraryVersion: number;
}

interface TrackPreviewAck {
  mime: string;
  audio_base64: string;
  duration: number;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function normalizeInfo(data: Partial<LibraryInfo> | null | undefined): LibraryInfo {
  const tracks: LibraryTrack[] = Array.isArray(data?.tracks)
    ? data!.tracks.map((t) => ({
        path: typeof t?.path === 'string' ? t.path : '',
        title: typeof t?.title === 'string' ? t.title : '',
        artist: typeof t?.artist === 'string' ? t.artist : '',
        album: typeof t?.album === 'string' ? t.album : undefined,
        duration: typeof t?.duration === 'number' && Number.isFinite(t.duration) ? t.duration : 0,
      }))
    : [];
  return {
    count: typeof data?.count === 'number' ? data.count : 0,
    total_seconds: typeof data?.total_seconds === 'number' ? data.total_seconds : 0,
    dirs: Array.isArray(data?.dirs) ? data.dirs : [],
    tracks,
  };
}

export default function LibraryPage({ request, libraryVersion }: LibraryPageProps) {
  const [info, setInfo] = useState<LibraryInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<'rescan' | 'add' | 'remove' | null>(null);
  const [adding, setAdding] = useState(false);
  const [addPath, setAddPath] = useState('');
  const [query, setQuery] = useState('');
  const [playingPath, setPlayingPath] = useState<string | null>(null);
  const [previewingPath, setPreviewingPath] = useState<string | null>(null);
  const playingRef = useRef<string | null>(null);
  playingRef.current = playingPath;

  useEffect(
    () => () => {
      stopAudio();
    },
    [],
  );

  const load = useCallback(async () => {
    try {
      const data = await request<LibraryInfo>('library_info');
      setInfo(normalizeInfo(data));
      setLoadError(null);
    } catch (e) {
      setLoadError(errText(e));
    }
  }, [request]);

  useEffect(() => {
    void load();
  }, [load, libraryVersion]);

  const applyInfo = (data: LibraryInfo | null | undefined) => {
    if (!data) return;
    setInfo(normalizeInfo(data));
    setLoadError(null);
  };

  const rescan = async () => {
    setBusy('rescan');
    try {
      const data = await request<LibraryInfo>('rescan');
      applyInfo(data);
      toast(`扫描完成：${data?.count ?? 0} 首`);
    } catch (e) {
      toast(`重新扫描失败：${errText(e)}`, 'warn');
    } finally {
      setBusy(null);
    }
  };

  const submitAddDir = async () => {
    const path = addPath.trim();
    if (!path) {
      toast('请填一个曲库目录路径', 'warn');
      return;
    }
    setBusy('add');
    try {
      const data = await request<LibraryInfo>('add_dir', { path });
      applyInfo(data);
      setAddPath('');
      setAdding(false);
      toast(`已添加目录：${path}`);
    } catch (e) {
      toast(`添加目录失败：${errText(e)}`, 'warn');
    } finally {
      setBusy(null);
    }
  };

  const removeDir = async (path: string) => {
    setBusy('remove');
    try {
      const data = await request<LibraryInfo>('remove_dir', { path });
      applyInfo(data);
      toast(`已移除目录：${path}`);
    } catch (e) {
      toast(`移除目录失败：${errText(e)}`, 'warn');
    } finally {
      setBusy(null);
    }
  };

  const preview = async (path: string) => {
    if (playingRef.current === path) {
      stopAudio();
      setPlayingPath(null);
      return;
    }
    stopAudio();
    setPlayingPath(null);
    setPreviewingPath(path);
    try {
      const data = await request<TrackPreviewAck>('track_preview', { path });
      if (!data || !data.audio_base64) throw new Error('引擎没有返回音频');
      const ok = playBase64Audio(data.mime || 'audio/wav', data.audio_base64, () => {
        if (playingRef.current === path) setPlayingPath(null);
      });
      if (!ok) throw new Error('无法播放返回的音频');
      setPlayingPath(path);
    } catch (e) {
      toast(`试听失败：${errText(e)}`, 'warn');
    } finally {
      setPreviewingPath((p) => (p === path ? null : p));
    }
  };

  const tracks = info?.tracks ?? [];
  const keyword = query.trim().toLowerCase();
  const filtered = useMemo(() => {
    if (!keyword) return tracks;
    return tracks.filter(
      (t) =>
        (t.title || '').toLowerCase().includes(keyword) ||
        (t.artist || '').toLowerCase().includes(keyword),
    );
  }, [tracks, keyword]);
  const shown = filtered.slice(0, MAX_RENDERED_TRACKS);

  const hours = info ? info.total_seconds / 3600 : 0;
  const summaryText = info
    ? `${info.count} 首 · ${hours >= 10 ? hours.toFixed(1) : hours.toFixed(2)} 小时`
    : loadError
      ? `未读取到曲库：${loadError}`
      : '正在读取曲库…';

  return (
    <div className="page">
      <section className="card">
        <div className="row">
          <h4 className="sec-title" style={{ margin: 0 }}>
            曲库
          </h4>
          <span className="meta-line">{summaryText}</span>
          <span className="spacer" />
          <button
            type="button"
            className="btn"
            onClick={() => setAdding((v) => !v)}
            disabled={busy !== null}
          >
            ＋ 添加目录
          </button>
          <button type="button" className="btn" onClick={rescan} disabled={busy !== null}>
            {busy === 'rescan' ? '扫描中…' : '重新扫描'}
          </button>
        </div>

        {adding ? (
          <div className="field-row" style={{ marginTop: 10 }}>
            <input
              type="text"
              value={addPath}
              onChange={(e) => setAddPath(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void submitAddDir();
                if (e.key === 'Escape') setAdding(false);
              }}
              placeholder="音乐目录路径，例如 D:/Music 或 F:/老移动硬盘/音乐"
              aria-label="要添加的曲库目录路径"
              spellCheck={false}
            />
            <button
              type="button"
              className="btn primary"
              onClick={() => void submitAddDir()}
              disabled={busy !== null}
            >
              {busy === 'add' ? '添加中…' : '确定'}
            </button>
            <button type="button" className="btn" onClick={() => setAdding(false)} disabled={busy !== null}>
              取消
            </button>
          </div>
        ) : null}
      </section>

      <section className="card">
        <h4 className="sec-title">
          目录
          <span className="sec-note">{info ? `${info.dirs.length} 个目录` : ''}</span>
        </h4>
        {!info ? (
          <div className="hint">{loadError ? `读取曲库失败：${loadError}` : '正在读取曲库…'}</div>
        ) : info.dirs.length === 0 ? (
          <div className="hint">还没有曲库目录。点「＋ 添加目录」填一个音乐文件夹路径。</div>
        ) : (
          info.dirs.map((d) => (
            <div className="vrow" key={d.path}>
              <span className="vname" title={d.path}>
                {d.path}
              </span>
              <span className="vdesc">· {d.count} 首</span>
              <span className={`badge ${d.exists ? 'ok' : 'fail'}`}>{d.exists ? '存在' : '不存在'}</span>
              <span className="vmeta"> </span>
              <button
                type="button"
                className="btn"
                onClick={() => void removeDir(d.path)}
                disabled={busy !== null}
                title={`从曲库移除 ${d.path}`}
              >
                移除
              </button>
            </div>
          ))
        )}
      </section>

      <section className="card">
        <div className="queue-head row" style={{ marginBottom: 8 }}>
          <h4 className="sec-title" style={{ margin: 0 }}>
            曲目
            <span className="sec-note">
              {tracks.length > 0
                ? keyword
                  ? `筛选出 ${filtered.length} / ${tracks.length} 首`
                  : `共 ${tracks.length} 首`
                : ''}
            </span>
          </h4>
          <span className="spacer" />
          <input
            type="text"
            className="track-search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="按歌名 / 歌手筛选…"
            aria-label="筛选曲目"
            spellCheck={false}
          />
        </div>

        {!info ? (
          <div className="hint">{loadError ? `读取曲库失败：${loadError}` : '正在读取曲库…'}</div>
        ) : tracks.length === 0 ? (
          <div className="hint">曲库里还没有曲目。先添加音乐目录并扫描。</div>
        ) : filtered.length === 0 ? (
          <div className="hint">没有匹配「{query.trim()}」的曲目。</div>
        ) : (
          <>
            <div className="track-list">
              {shown.map((t) => {
                const playing = playingPath === t.path;
                const previewing = previewingPath === t.path;
                return (
                  <div className="vrow" key={t.path}>
                    <span className="vname track-title" title={t.title || t.path}>
                      {t.title || '未知曲目'}
                    </span>
                    <span className="vdesc">· {t.artist || '未知歌手'}</span>
                    <span className="vmeta">{fmtTime(t.duration)}</span>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => void preview(t.path)}
                      disabled={previewingPath !== null && !previewing && !playing}
                      title={playing ? '停止试听' : `试听前 12 秒：${t.path}`}
                    >
                      {playing ? '停止' : previewing ? '合成中…' : '试听'}
                    </button>
                  </div>
                );
              })}
            </div>
            {filtered.length > MAX_RENDERED_TRACKS ? (
              <div className="hint">仅显示前 200 条，可输入关键字过滤</div>
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}
