import { useEffect, useMemo, useState } from 'react';
import { ErrorBar, Toasts } from './components/Feedback';
import Nav, { type PageKey } from './components/Nav';
import TopBar from './components/TopBar';
import { fmtClock } from './lib/format';
import { applyThemeMode, readThemeMode, saveThemeMode, type ThemeMode } from './lib/theme';
import { toast } from './lib/toast';
import { readConnectParams, useRadioSocket } from './lib/useRadioSocket';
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
    let got = false;
    const apply = (p: { port?: number; token?: string } | null | undefined) => {
      if (dead || got || !p || !p.port) return;
      got = true;
      if (timer !== undefined) window.clearInterval(timer);
      setParams({ ws: `ws://127.0.0.1:${p.port}`, token: p.token || '' });
    };

    import('@tauri-apps/api/event')
      .then(({ listen }) => {
        const p1 = listen<{ port: number; token: string }>('engine-ready', (e) => apply(e.payload));
        const p2 = listen<string>('engine-error', (e) => {
          toast(`引擎启动失败：${String(e.payload ?? '未知错误')}`, 'warn');
        });
        return Promise.all([p1, p2]).then((fns) => () => fns.forEach((f) => f()));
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

  return (
    <div className="app">
      <TopBar
        status={rt.status}
        statusDetail={rt.statusDetail}
        paused={rt.paused}
        config={rt.config}
        send={rt.send}
        volume={rt.volume}
        muted={rt.muted}
        clock={clock}
      />
      <ErrorBar err={rt.engineError} onClose={rt.clearEngineError} />

      <div className="shell">
        <Nav page={page} onNavigate={setPage} />
        <main className="main">
          {page === 'radio' ? <RadioPage rt={rt} /> : null}
          {page === 'hosts' ? <HostsPage hosts={rt.hosts} send={rt.send} request={rt.request} /> : null}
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
              connected={rt.status === 'connected'}
              statusDetail={rt.statusDetail}
              wsUrl={params.ws}
              themeMode={themeMode}
              onThemeMode={setThemeMode}
            />
          ) : null}
        </main>
      </div>

      <Toasts />
    </div>
  );
}
