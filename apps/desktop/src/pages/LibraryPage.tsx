import { useCallback, useEffect, useState } from 'react';
import { toast } from '../lib/toast';
import type { LibraryInfo, RequestFn } from '../types';

interface LibraryPageProps {
  request: RequestFn;
  /** 每次引擎广播 library_changed 都会 +1，用来触发刷新 */
  libraryVersion: number;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

export default function LibraryPage({ request, libraryVersion }: LibraryPageProps) {
  const [info, setInfo] = useState<LibraryInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<'rescan' | 'add' | 'remove' | null>(null);
  const [adding, setAdding] = useState(false);
  const [addPath, setAddPath] = useState('');

  const load = useCallback(async () => {
    try {
      const data = await request<LibraryInfo>('library_info');
      setInfo({
        count: typeof data?.count === 'number' ? data.count : 0,
        total_seconds: typeof data?.total_seconds === 'number' ? data.total_seconds : 0,
        dirs: Array.isArray(data?.dirs) ? data.dirs : [],
      });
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
    setInfo({
      count: typeof data.count === 'number' ? data.count : 0,
      total_seconds: typeof data.total_seconds === 'number' ? data.total_seconds : 0,
      dirs: Array.isArray(data.dirs) ? data.dirs : [],
    });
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
        <div className="queue-head">
          <span className="meta-line">逐曲明细与筛选：后续版本</span>
        </div>
        <div className="hint">
          当前控制面只返回库级统计（{info ? `${info.count} 首 / ${hours.toFixed(1)} 小时` : '…'}）与目录列表；
          逐曲列表、筛选标签和单曲试听（track_preview）会在后续版本接入。
        </div>
      </section>
    </div>
  );
}
