import { useState } from 'react';
import { requestAudition, toast } from '../lib/toast';

const FILTERS = [
  { label: '全部', count: '' },
  { label: 'WestLife', count: '12' },
  { label: 'MJ', count: '26' },
  { label: 'Avril', count: '18' },
  { label: '纯音乐', count: '9' },
];

const TRACKS = [
  { title: 'Fool Again', artist: 'WestLife', dur: '3:52' },
  { title: 'My Love', artist: 'WestLife', dur: '3:51' },
  { title: 'Beautiful World', artist: 'WestLife', dur: '4:02' },
  { title: 'Soledad', artist: 'WestLife', dur: '3:58' },
];

// 曲库页：半静态占位（真实曲库要走引擎的扫描 / 目录接口）
export default function LibraryPage() {
  const [filter, setFilter] = useState('全部');

  return (
    <div className="page">
      <section className="card">
        <div className="row">
          <h4 className="sec-title" style={{ margin: 0 }}>
            曲库
          </h4>
          <span className="meta-line">251 首 · 18.3 小时（占位）</span>
          <span className="spacer" />
          <button type="button" className="btn" onClick={() => toast('「添加目录」需要引擎支持')}>
            ＋ 添加目录
          </button>
          <button type="button" className="btn" onClick={() => toast('「重新扫描」需要引擎支持')}>
            重新扫描
          </button>
        </div>
        <div className="row chip-row">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              type="button"
              className={`chip${filter === f.label ? ' on' : ''}`}
              onClick={() => setFilter(f.label)}
              aria-pressed={filter === f.label}
            >
              {f.label}
              {f.count ? <span className="chip-count">{f.count}</span> : null}
            </button>
          ))}
        </div>
      </section>

      <section className="card">
        <div className="queue-head">
          <span className="meta-line">{filter === '全部' ? '全部曲目' : `筛选：${filter}`} · 仅显示示例 4 首</span>
        </div>
        {TRACKS.map((t) => (
          <div className="vrow" key={t.title}>
            <button
              type="button"
              className="mini"
              onClick={() => requestAudition(`${t.title} — ${t.artist}`)}
              aria-label={`试听 ${t.title}`}
              title="试听（占位）"
            >
              ▶
            </button>
            <span className="vname">{t.title}</span>
            <span className="vdesc">— {t.artist}</span>
            <span className="vmeta">{t.dur}</span>
          </div>
        ))}
        <div className="hint">右键：排除这首 / 缩短标签 / 在资源管理器中打开（占位，未接引擎）。</div>
      </section>
    </div>
  );
}
