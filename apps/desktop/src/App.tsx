import { useEffect, useMemo, useState } from 'react';
import { ErrorBar, Toasts } from './components/Feedback';
import { IcHeadphones } from './components/icons';
import Nav, { type PageKey } from './components/Nav';
import Onboarding from './components/Onboarding';
import PlayerBar from './components/PlayerBar';
import RhythmPanel from './components/Rhythm';
import TopBar from './components/TopBar';
import { fmtClock } from './lib/format';
import { usePlayback } from './lib/playback';
import { applyThemeMode, readThemeMode, saveThemeMode, type ThemeMode } from './lib/theme';
import { toast } from './lib/toast';
import { readConnectParams, useRadioSocket } from './lib/useRadioSocket';
import { useVolumeControl } from './lib/useVolume';
import HostsPage from './pages/HostsPage';
import LettersPage from './pages/LettersPage';
import LibraryPage from './pages/LibraryPage';
import RadioPage from './pages/RadioPage';
import SettingsPage from './pages/SettingsPage';

/**
 * 连接参数来源：
 * 1) 浏览器 / 调试：URL ?ws=ws://127.0.0.1:8765&token=xxx
 * 2) Tauri 壳：监听 "engine-ready" 事件 + 轮询 engine_info 命令（防竞态/漏事件/页面重载）
 */
function useConnectParams() {
  const initial = useMemo(() => readConnectParams(), []);
  const [params, setParams] = useState(initial);

  useEffect(() => {
    const hasWsInUrl = new URLSearchParams(window.location.search).has('ws');
    const inTauri = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
    if (hasWsInUrl || !inTauri) return;

    let unlisten: (() => void) | undefined;
    let dead = false;
    let timer: number | undefined;
    let lastKey = '';
    const apply = (p: { port?: number; token?: string } | null | undefined) => {
      if (dead || !p || !p.port) return;
      const key = `${p.port}:${p.token || ''}`;
      if (key === lastKey) return;
      lastKey = key;
      setParams({ ws: `ws://127.0.0.1:${p.port}`, token: p.token || '' });
    };

    import('@tauri-apps/api/event')
      .then(({ listen }) => {
        const p1 = listen<{ port: number; token: string }>('engine-ready', (e) => apply(e.payload));
        const p2 = listen<string>('engine-error', (e) => {
          toast(`引擎启动失败：${String(e.payload ?? '未知错误')}`, 'warn');
        });
        const p3 = listen('engine-restarting', () => {
          toast('引擎意外退出，正在重新拉起…', 'warn');
        });
        return Promise.all([p1, p2, p3]).then((fns) => () => fns.forEach((f) => f()));
      })
      .then((f) => {
        if (dead) f();
        else unlisten = f;
      })
      .catch(() => {
        /* 不在 Tauri 里或没有事件权限时忽略 */
      });

    // 轮询兜底：页面挂载可能晚于事件，Vite 热重载也会重新挂载
    import('@tauri-apps/api/core')
      .then(({ invoke }) => {
        const poll = () => {
          invoke<{ port?: number; token?: string } | null>('engine_info')
            .then((info) => apply(info))
            .catch(() => {
              /* ignore */
            });
        };
        poll();
        timer = window.setInterval(poll, 700);
      })
      .catch(() => {
        /* ignore */
      });

    return () => {
      dead = true;
      if (timer !== undefined) window.clearInterval(timer);
      unlisten?.();
    };
  }, []);

  return params;
}

export default function App() {
  const params = useConnectParams();
  const rt = useRadioSocket(params);
  const np = usePlayback(rt);
  const vol = useVolumeControl(rt.volume, rt.muted, rt.send);

  const [page, setPage] = useState<PageKey>('radio');
  const [clock, setClock] = useState(() => fmtClock(new Date()));
  const [themeMode, setThemeMode] = useState<ThemeMode>(() => readThemeMode());

  useEffect(() => {
    const timer = window.setInterval(() => setClock(fmtClock(new Date())), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    saveThemeMode(themeMode);
    return applyThemeMode(themeMode);
  }, [themeMode]);

  const { send, request, muted, letters } = rt;

  // 托盘菜单动作（toggle / skip_talk / next）→ 发给引擎
  useEffect(() => {
    const inTauri = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;
    if (!inTauri) return;
    let un: (() => void) | undefined;
    let dead = false;
    import('@tauri-apps/api/event')
      .then(({ listen }) =>
        listen<string>('tray-action', (e) => {
          const id = String(e.payload || '');
          if (id === 'toggle' || id === 'skip_talk' || id === 'next') send(id);
        }),
      )
      .then((f) => {
        if (dead) f();
        else un = f;
      })
      .catch(() => {
        /* ignore */
      });
    return () => {
      dead = true;
      un?.();
    };
  }, [send]);

  // 键盘快捷键（DESIGN §7）：空格 播放/暂停 · N 下一首 · S 跳过这段话 · M 静音 · L 念一封来信
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      if (
        el &&
        (el.tagName === 'INPUT' ||
          el.tagName === 'TEXTAREA' ||
          el.tagName === 'SELECT' ||
          el.isContentEditable)
      ) {
        return;
      }
      if (e.code === 'Space') {
        if (el && el.tagName === 'BUTTON') return; // 让聚焦的按钮自己处理空格
        e.preventDefault();
        send('toggle');
        return;
      }
      switch (e.key.toLowerCase()) {
        case 'n':
          send('next');
          break;
        case 's':
          send('skip_talk');
          break;
        case 'm':
          send('mute', { mute: !muted });
          break;
        case 'l': {
          const next = letters.find((l) => !l.used) ?? letters[0];
          if (!next) {
            toast('信箱里还没有来信，先去「来信」页生成几封', 'warn');
            break;
          }
          request('letters_play', { id: next.id })
            .then(() => toast('已排到下一首'))
            .catch((err: unknown) => {
              toast(`念信失败：${err instanceof Error ? err.message : String(err)}`, 'warn');
            });
          break;
        }
        default:
          break;
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [send, request, muted, letters]);

  const connected = rt.status === 'connected';

  return (
    <div className="app">
      <aside className="side">
        <div className="brand">
          <span className="mark" aria-hidden="true">
            <IcHeadphones />
          </span>
          AIDJ <small>V2.0</small>
        </div>

        <Nav page={page} onNavigate={setPage} />

        <RhythmPanel config={rt.config} send={rt.send} />

        <div className="side-foot">
          {connected ? (rt.paused ? 'PAUSED · 暂停中' : 'ON AIR · 正在播音') : 'OFFLINE · 未连接'}
          <span>
            {rt.persona.show} · {rt.persona.city}
          </span>
        </div>
      </aside>

      <div className="main">
        <TopBar
          status={rt.status}
          statusDetail={rt.statusDetail}
          paused={rt.paused}
          config={rt.config}
          send={rt.send}
          vol={vol}
          clock={clock}
          persona={rt.persona}
          hosts={rt.hosts}
          themeMode={themeMode}
          onThemeMode={setThemeMode}
        />
        <ErrorBar err={rt.engineError} onClose={rt.clearEngineError} />

        {page === 'radio' ? (
          <RadioPage rt={rt} np={np} />
        ) : (
          <div className="pages">
            {page === 'hosts' ? (
              <HostsPage hosts={rt.hosts} send={rt.send} request={rt.request} />
            ) : null}
            {page === 'letters' ? (
              <LettersPage request={rt.request} lettersVersion={rt.lettersVersion} />
            ) : null}
            {page === 'library' ? (
              <LibraryPage request={rt.request} libraryVersion={rt.libraryVersion} />
            ) : null}
            {page === 'settings' ? (
              <SettingsPage
                config={rt.config}
                send={rt.send}
                request={rt.request}
                connected={connected}
                statusDetail={rt.statusDetail}
                wsUrl={params.ws}
                themeMode={themeMode}
                onThemeMode={setThemeMode}
              />
            ) : null}
          </div>
        )}

        <PlayerBar rt={rt} np={np} vol={vol} />
      </div>

      <Onboarding request={rt.request} connected={connected} />

      <Toasts />
    </div>
  );
}
