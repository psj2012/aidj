import { toast } from '../lib/toast';

interface Letter {
  id: string;
  name: string;
  city: string;
  status: 'wait' | 'done';
  statusText: string;
  body: string;
  song: { title: string; artist?: string; ok: boolean } | null;
}

// 来信列表（半静态：3 条假数据，真实实现走引擎的来信接口）
const LETTERS: Letter[] = [
  {
    id: 'lin',
    name: '小林',
    city: '重庆',
    status: 'wait',
    statusText: '待播',
    body: '下班路上耳机没电了，只能听街上的声音，才发现楼下修鞋的师傅每天晚上都在哼歌，跑调跑得挺开心。',
    song: { title: 'Fool Again', artist: 'WestLife', ok: true },
  },
  {
    id: 'zhou',
    name: '周敏',
    city: '杭州',
    status: 'wait',
    statusText: '待播',
    body: '昨晚加班到十一点半，出门发现下雨了。公交站旁边的炒粉干还开着，老板多给了我一把豆芽，塑料袋都在冒热气。',
    song: null,
  },
  {
    id: 'heng',
    name: '阿恒',
    city: '广州',
    status: 'done',
    statusText: '已播 · 01:04',
    body: '昨晚十一点从石牌桥出站，雨刚停，路边炒粉的锅气扑了一脸。忽然觉得加班也没那么难熬。',
    song: { title: "When I'm With You", ok: true },
  },
];

export default function LettersPage() {
  const pending = LETTERS.filter((l) => l.status === 'wait').length;
  const played = LETTERS.length - pending;

  const unsupported = (what: string) => toast(`「${what}」需要引擎支持`);

  return (
    <div className="page page-narrow">
      <section className="card">
        <div className="row">
          <h4 className="sec-title" style={{ margin: 0 }}>
            听众来信
          </h4>
          <span className="meta-line">
            待播 {pending} · 已播 {played}
          </span>
          <span className="spacer" />
          <button type="button" className="btn primary" onClick={() => unsupported('自动生成 3 封')}>
            自动生成 3 封
          </button>
          <button type="button" className="btn" onClick={() => unsupported('手写一封')}>
            手写一封
          </button>
        </div>
      </section>

      {LETTERS.map((l) => (
        <article className="card letter" key={l.id}>
          <div className="letter-head">
            <b className="letter-name">{l.name}</b>
            <span className="muted letter-city">{l.city}</span>
            <span className={`badge${l.status === 'wait' ? ' wait' : ''}`}>{l.statusText}</span>
            <span className="spacer" />
            <div className="letter-actions">
              <button
                type="button"
                className="btn"
                onClick={() => unsupported(l.status === 'wait' ? '立即播' : '再播一次')}
              >
                {l.status === 'wait' ? '立即播' : '再播一次'}
              </button>
              <button type="button" className="btn" onClick={() => unsupported('编辑来信')}>
                编辑
              </button>
            </div>
          </div>

          <div className="letter-body">{l.body}</div>

          <div className="row letter-foot">
            {l.song ? (
              <span className={`badge ${l.song.ok ? 'ok' : 'fail'}`}>
                点歌《{l.song.title}》· {l.song.ok ? '已匹配' : '匹配失败'}
              </span>
            ) : (
              <span className="badge">未点歌</span>
            )}
            {l.song?.artist ? <span className="meta-line">{l.song.artist}</span> : null}
            {l.status === 'done' && l.song ? <span className="meta-line">已播出</span> : null}
          </div>
        </article>
      ))}

      <div className="hint">
        点歌匹配不到时只会念信、不放歌，并在这一行标红提示，不会出现假歌名。（当前来信页为半静态占位。）
      </div>
    </div>
  );
}
