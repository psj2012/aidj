# aidj-desktop（前端）

AIDJ 桌面端的界面层：Vite + React 18 + TypeScript，纯 CSS 变量主题（夜间台 / 日间台 / 跟随系统），不依赖重型 UI 库，也**不包含** Tauri / Rust 壳。

视觉基准是 `docs/ui/prototype.html` 与 `docs/DESIGN.md`，控制面协议对齐 `aidj/server.py` + `aidj/engine.py`。

## 运行

```bash
cd apps/desktop
npm install            # 国内可用 npm config set registry https://registry.npmmirror.com
npm run dev            # http://localhost:5173
npm run build          # tsc --noEmit && vite build → dist/
npm run preview        # 预览 dist
```

## 连接参数

默认连 `ws://127.0.0.1:8765`、token 为空；可用 URL query 覆盖：

```
http://127.0.0.1:5173/?ws=ws://127.0.0.1:8765&token=<token>
```

协议要点（实现见 `src/lib/useRadioSocket.ts`）：

- 连上后**第一条** JSON 发 `{"type":"auth","token":"…"}`（token 不走 query）。
- 服务端 → 客户端：`auth_ok` / `auth_fail` / `ack` / `error` / `{"type":"event","event":…,"data":{…}}`。
  已处理事件：`state`、`now_playing`、`progress`、`dialog_line`、`queue_changed`、`config`、`paused`、`resumed`、`stopped`、`talk_skipped`、`error`。
- 客户端 → 服务端：`{"type":"cmd","cmd":"…","payload":{…}}`。
  用到的命令：`toggle` / `pause` / `resume` / `next` / `skip_talk` / `set_config` / `set_preset`。
- 断线重连退避：1s → 2s → 4s → 8s → 10s（上限）；`auth_fail` 不重试，顶栏红点提示 token 无效。
- 时间换算：`pos` / `start` / `total` / `talk_at` / `at` 都是 44100Hz 样本数；`progress` 事件约 2 次/秒，事件之间本地按 44100Hz 插值让进度条连续。

## 页面

| 页面 | 状态 |
|---|---|
| 电台 | 完整接入：正在播放 / 进度 / 波形 / 控制键 / 340px 演播室（`dialog_line` 气泡流，自动滚底，最多 50 条，按 `at` 高亮当前句）/ 队列（`queue_changed`）/ 节奏四个滑块（300ms 防抖发 `set_config`，`duck_db` 以负值发送） |
| 主持人 | 两张主持卡；阿哲选音色发 `set_config voice_id`；小满音色与性格文本框只存本地；试听为占位（`aidj:audition` 自定义事件 + toast「试听需要引擎支持」），不伪造音频 |
| 来信 | 半静态 3 条假数据，操作按钮提示需要引擎支持 |
| 曲库 | 半静态占位（「251 首 · 18.3 小时」、筛选 chips、4 行示例），试听为占位 |
| 设置 | 大模型 / 语音输入为占位；「每封来信间隔」发 `set_config letter_every`；「情感标签」发 `set_config emotion_tags`；主题切换；其余开关仅本地 |

顶栏：「少说话」胶囊 = `set_preset quiet/chatty` 切换（quiet 时显示 ON，滑块显示「关」）；连接状态圆点绿=已连接 / 黄=重连中（含连接中）/ 红=未连接；音量胶囊为界面占位。

键盘（焦点不在输入框时）：`空格` 播放/暂停 · `N` 下一首 · `S` 跳过这段话 · `M` 静音（本地占位）· `L` 提示需要引擎支持。

## 目录

```
src/
  main.tsx / App.tsx        入口与布局（顶栏 / 导航 / 页面切换 / 快捷键 / toast）
  styles.css                全部样式与 CSS 变量主题、动效 A1-A9
  types.ts                  协议类型、默认配置
  lib/
    useRadioSocket.ts       连接、鉴权、事件分发、重连退避、命令发送
    voices.ts               9 个中文 3.0 音色 id / 名字
    format.ts               时间、口播类型标签
    theme.ts                主题预设与跟随系统
    toast.ts                window 级 toast 总线 / 试听占位
  components/               TopBar、Nav、Slider、Toggle、Feedback(Toasts/ErrorBar)
  pages/                    RadioPage、HostsPage、LettersPage、LibraryPage、SettingsPage
```
