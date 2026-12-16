import { useCallback, useEffect, useState } from 'react';
import { toast } from '../lib/toast';
import type { Letter, RequestFn } from '../types';

interface LettersPageProps {
  request: RequestFn;
  /** 每次引擎广播 letters_changed 都会 +1，用来触发刷新 */
  lettersVersion: number;
}

interface LettersAck {
  letters?: Letter[];
  pending?: number;
  added?: number;
}

function errText(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

function normalizeLetters(data: LettersAck | null | undefined): { letters: Letter[]; pending: number } {
  const letters = Array.isArray(data?.letters) ? data!.letters : [];
  const pending =
    typeof data?.pending === 'number' ? data.pending : letters.filter((l) => !l.used).length;
  return { letters, pending };
}

function fmtCreated(created: Letter['created']): string {
  if (typeof created === 'number' && Number.isFinite(created)) {
    const d = new Date(created < 1e12 ? created * 1000 : created);
    if (!Number.isNaN(d.getTime())) {
      const mm = String(d.getMonth() + 1).padStart(2, '0');
      const dd = String(d.getDate()).padStart(2, '0');
      return `${mm}-${dd}`;
    }
    return '';
  }
  if (typeof created === 'string' && created.trim()) return created.trim().slice(0, 16);
  return '';
}

export default function LettersPage({ request, lettersVersion }: LettersPageProps) {
  const [letters, setLetters] = useState<Letter[]>([]);
  const [pending, setPending] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState<'generate' | 'clear' | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await request<LettersAck>('letters_list');
      const norm = normalizeLetters(data);
      setLetters(norm.letters);
      setPending(norm.pending);
      setLoadError(null);
    } catch (e) {
      setLoadError(errText(e));
    } finally {
      setLoaded(true);
    }
  }, [request]);

  useEffect(() => {
    void load();
  }, [load, lettersVersion]);

  const generate = async () => {
    if (busy) return;
    setBusy('generate');
    try {
      const data = await request<LettersAck>('letters_generate', { n: 3 });
      const norm = normalizeLetters(data ?? {});
      setLetters(norm.letters);
      setPending(norm.pending);
      setLoadError(null);
      toast(`已生成 ${typeof data?.added === 'number' ? data.added : 0} 封来信`);
    } catch (e) {
      toast(`生成失败：${errText(e)}`, 'warn');
    } finally {
      setBusy(null);
    }
  };

  const clearAll = async () => {
    if (busy) return;
    setBusy('clear');
    try {
      const data = await request<LettersAck>('letters_clear');
      const norm = normalizeLetters(data ?? { letters: [], pending: 0 });
      setLetters(norm.letters);
      setPending(norm.pending);
      toast('已清空信箱');
    } catch (e) {
      toast(`清空失败：${errText(e)}`, 'warn');
    } finally {
      setBusy(null);
    }
  };

  const playLetter = async (l: Letter) => {
    if (playingId) return;
    setPlayingId(l.id);
    try {
      await request('letters_play', { id: l.id });
      toast('已排到下一首');
    } catch (e) {
      toast(`排播失败：${errText(e)}`, 'warn');
    } finally {
      setPlayingId(null);
    }
  };

  const usedCount = letters.filter((l) => l.used).length;

  return (
    <div className="page page-narrow">
      <section className="card">
        <div className="row">
          <h4 className="sec-title" style={{ margin: 0 }}>
            听众来信
          </h4>
          <span className="meta-line">
            待播 {pending} · 共 {letters.length} 封
            {usedCount > 0 ? `（已播 ${usedCount}）` : ''}
          </span>
          <span className="spacer" />
          <button
            type="button"
            className="btn primary"
            onClick={() => void generate()}
            disabled={busy !== null}
          >
            {busy === 'generate' ? '生成中…' : '生成 3 封'}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => void clearAll()}
            disabled={busy !== null || letters.length === 0}
          >
            {busy === 'clear' ? '清空中…' : '清空'}
          </button>
        </div>
      </section>

      {letters.length === 0 ? (
        <section className="card">
          <div className="hint">
            {!loaded
              ? '正在读取信箱…'
              : loadError
                ? `读取信箱失败：${loadError}`
                : '信箱是空的。点「生成 3 封」让大模型写几封听众来信，或等引擎按间隔自动生成。'}
          </div>
        </section>
      ) : (
        letters.map((l) => {
          const created = fmtCreated(l.created);
          return (
            <article className="card letter" key={l.id}>
              <div className="letter-head">
                <b className="letter-name">{l.sender || '匿名听众'}</b>
                {l.city ? <span className="muted letter-city">{l.city}</span> : null}
                {created ? <span className="meta-line">{created}</span> : null}
                <span className={`badge${l.used ? '' : ' wait'}`}>{l.used ? '已播' : '待播'}</span>
                <span className="spacer" />
                <div className="letter-actions">
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void playLetter(l)}
                    disabled={playingId !== null}
                    title="插队到下一次切歌时就念（会立刻跳过去）"
                  >
                    {playingId === l.id ? '排队中…' : '念这封'}
                  </button>
                </div>
              </div>

              <div className="letter-body">{l.text}</div>

              <div className="row letter-foot">
                {l.song ? (
                  <span className="badge ok">点歌《{l.song}》</span>
                ) : (
                  <span className="badge">未点歌</span>
                )}
                {l.used ? <span className="meta-line">已播出</span> : null}
              </div>
            </article>
          );
        })
      )}

      <div className="hint">
        点歌匹配不到时只会念信、不放歌，并在这一行标红提示，不会出现假歌名。
      </div>
    </div>
  );
}
