# UI / 动效设计规范 · AIDJ

> 已定：Tauri 2 + React；对话流在**右侧栏**；默认**热闹模式**。

---

## 1. 设计原则

1. **电台感 = 时间感**。界面第一眼必须回答"现在几点、在放什么、谁在说话"。
2. **声音是主体，文字是证据**。视觉不为炫技，是为了让你确认"它说的是我的歌"。
3. **一个开关就能闭嘴**。热闹是默认，但克制必须一键可达（顶栏常驻）。
4. **故障可读**。任何"它不说话了"都要有明确原因，不能让人猜。

## 2. 信息架构（已定：右侧栏）

```
┌──────────────────────────────────────────────────────────┐
│ ● ON AIR  《夜航船》 阿哲 & 小满      少说话  音量  时钟  │  ← 顶栏 48px
├──────┬───────────────────────────────┬───────────────────┤
│ 电台 │  正在播放                      │  演播室           │  ← 右栏 340px
│ 主持 │  封面 240×240                  │  （对话流，自动滚）│
│ 来信 │  歌名 / 歌手 / 进度 / 波形      │                   │
│ 曲库 │  ⏮ ⏸ ⏭  [跳过这段话]          ├───────────────────┤
│ 设置 │                                │  接下来           │
│      │  ── 节奏（折叠面板）──          │  （队列 5 条）     │
│ 64px │  串场 / 长聊 / 淡化 / 压低      │                   │
└──────┴───────────────────────────────┴───────────────────┘
```

**为什么右侧栏**：左中右三段是"播放器 + 聊天"的经典构图（对照 Spotify 的 Now Playing 右栏）。
它让"边听边扫一眼字幕"成立，又不抢占封面区域；屏幕 1280 宽时中栏仍有 600px 以上。

## 3. 设计 token

| 类别 | 值 | 说明 |
|---|---|---|
| 圆角 | 8 / 12 / 16 / 999 | 控件 / 卡片 / 大面板 / 胶囊 |
| 间距 | 4 的倍数（4/8/12/16/24） | 卡片内边距 14–16 |
| 字号 | 11 / 12 / 13 / 15 / 17 / 22 | 正文 13，标题 17，封面歌名 22 |
| 字重 | 400 / 550 / 650 | 中文不要用 700，会糊 |
| 颜色 | 全部走 CSS 变量（`--foreground` / `--muted-foreground` / `--accent` / `--border` / `--card`） | 深浅色主题只换变量，不写死颜色 |
| 主色 | 阿哲 = 蓝（`#4f7cff`），小满 = 粉（`#ff7a9c`） | 只在头像和气泡边框上出现，不做大面积填充 |

**主题**：跟随系统；另给两套预设——「夜间台」（默认，深色）与「日间台」（浅色）。

## 4. 各屏规格

### 4.1 电台（默认页）

| 模块 | 规格 |
|---|---|
| 顶栏 | ON AIR 红点（呼吸动画 2s）+ 节目名 + 主持人名 + 「少说话」胶囊 + 音量 + 时钟 |
| 正在播放 | 封面 240×240（无封面时用封面色块 + 首字）、歌名 22px/650、歌手 13px muted、进度条 4px、时间 10px |
| 波形 | 32 根柱，随音量跳动（节流到 20fps）；口播时柱体变主色 |
| 传输键 | 播放圆钮 44px（主色 20% 填充）；下一首 / 跳过这段话 为描边按钮 |
| 节奏面板 | 默认折叠，点标题展开；四个滑块 + 右侧数值（等宽数字） |
| 演播室 | 气泡列表，自动滚到底；每屏约 8 条；悬停某条可"从这句重播"（P1） |
| 队列 | 5 条，显示序号/歌名/歌手/标签（来信点歌 / 串场 / 长聊）；可拖拽 |

### 4.2 主持人

- 每张卡：声音球（46px，径向渐变，**直径与基频负相关、亮度和语速相关**）、名字、角色徽章、客观参数（`100 Hz · 偏慢`）
- 音色下拉 + 「试听」按钮 + **自己输入的试听句子**（默认给一句真实口播风格的话）
- 性格文本框（就是 `style`，直接可编辑）
- 下方音色库：每行一个音色，行内 ▶ 即试听，右侧显示基频/时长

### 4.3 来信

- 顶栏：待播/已播计数 · 「自动生成 3 封」·「手写一封」
- 每条：署名 + 城市 + 状态徽章 + 正文 + 点歌匹配状态（`已匹配` 绿 / `未点歌` 灰 / `匹配失败` 红）
- 行内动作：立即播 · 编辑 · 删除

### 4.4 曲库

- 目录列表（F: 248 首 / D: 3 首，未连接时灰显）
- 标签筛选 chips（歌手/文件夹）
- 列表行：▶ 试听 · 歌名 · 歌手 · 时长；右键：排除 / 在资源管理器打开

### 4.5 设置

- 三段卡片：大模型 / 语音 / 通用；每个端点旁有「测一下」
- key 一律打码显示，编辑时才展开

## 5. 动效规格

动效只做四件事：**告诉你有声音、告诉你切歌了、告诉你有人在说话、告诉你出错了**。

| # | 元素 | 触发 | 时长 | 曲线 | 实现 |
|---|---|---|---|---|---|
| A1 | ON AIR 红点呼吸 | 常驻 | 2.0s 循环 | ease-in-out | CSS `@keyframes` |
| A2 | 波形柱跳动 | 播放中 | 每帧 60→20fps | — | Web Audio AnalyserNode + CSS 变量驱动高度 |
| A3 | 封面切换 | 切歌 | 320ms | `cubic-bezier(.2,.7,.3,1)` | Framer Motion `AnimatePresence`（缩放 0.96→1 + 淡入） |
| A4 | 气泡入场 | 新口播 | 220ms 位移 6px + 淡入 | ease-out | Framer Motion `layout` |
| A5 | 说话中气泡高亮 | 该句音频正在播 | 常驻 | — | 主色左边框 3px + 轻微发光 |
| A6 | 滑块数值 | 拖动 | 120ms | ease-out | 数字 spring 到目标值 |
| A7 | 声音球 | 空闲 | 3.6s 缓慢形变 | ease-in-out | Rive 状态机（或 SVG + CSS 滤镜） |
| A8 | 试听按钮 | 点击 | 合成中 → 播放中 → 复位 | 240ms | 三态按钮，播放时显示声波条 |
| A9 | 错误条 | TTS 失败 | 下滑 200ms，5s 后自动收起 | ease-out | 顶部黄条 + 「详情」 |

**性能约束**：所有动效必须能 120fps 掉到 60fps 不抖；不用 `filter: blur()` 做全程动画（费 GPU），只在静态层用。

## 6. 状态设计（最容易被忽略的部分）

| 状态 | 界面表现 |
|---|---|
| 空曲库 | 中栏一句「还没有音乐」+ 「添加目录」按钮，不显示播放器骨架 |
| 首启动加载模型 | 封面位置显示进度环 + 「正在加载语音模型（首次约 10 秒）」 |
| 口播生成中 | 演播室顶部一条虚线气泡「阿哲正在想说什么…」 |
| TTS 失败 | 顶部黄条：「豆包连不上，已切到本地语音」+ 详情 |
| 网络全断 | 同上去重，只留一条；队列照常播 |
| 移动硬盘拔了 | 曲库页该目录标灰 + 顶部提示「F: 未连接，已跳过 248 首」 |

## 7. 键盘

`空格` 播放/暂停 · `N` 下一首 · `S` 跳过这段话 · `M` 静音 · `L` 念一封来信 · `,`/`.` 快退/快进 15s

## 8. 设计与动效工具链（回答"能不能用 ComfyUI"）

**ComfyUI 不能做 UI。** 它是扩散模型的节点式管线，产出的是位图/视频，不懂布局、组件、状态和交互。
用它画界面只能得到"看起来很美的截图"，没法变成能点的软件。

但它在**素材**上很有用：

| 用途 | 工具 | 说明 |
|---|---|---|
| 界面布局 / 交互原型 | **Figma**（+ Figma Make / v0.dev 生成 React 代码骨架） | 主战场。我们已经有 HTML 原型，Figma 里做视觉精修 |
| 声音球 / 波形这类状态动画 | **Rive**（状态机，可直接导出 `.riv` 给 React） | 比 Lottie 更适合"随音频参数变化"的动画 |
| 通用转场 / 图标动画 | **Lottie**（After Effects → JSON） | 一次性的、不走状态的动画 |
| 微交互 | **Framer Motion**（代码里写） | 气泡、滑块、按钮，比导动画文件更省 |
| **素材出图** | **ComfyUI / SDXL / Flux** | 头像球底图、封面占位图、App 图标、启动页背景、桌宠 |
| 图标 | Lucide / Phosphor（现成图标库） | 别自己画 |

**推荐组合**：Figma（视觉）→ 设计 token 导出 JSON → React + Tailwind + Framer Motion（界面/微交互）→ Rive（声音球）→ ComfyUI（只出图）。

如果想让 AI 直接产出界面代码：**v0.dev** 或 **Figma Make** 都比 ComfyUI 靠谱一个量级——它们输出的是可用的 React/Tailwind 代码，ComfyUI 输出的是图片。

---

## 附录 A：本地控制面协议（M0 已实现，`aidj/server.py`）

桌面壳用 `python -m aidj serve` 启动引擎，引擎在 stdout 打一行：

```
READY {"port": 54321, "token": "a1b2c3...", "pid": 1234}
```

前端随即连 `ws://127.0.0.1:<port>`，**第一帧必须是鉴权**：

```json
{"type":"auth","token":"<token>"}
```

### 服务端 → 前端

| `event` | `data` | 说明 |
|---|---|---|
| `state` | `snapshot()` | 连上后立即发一次；`{running, paused, pos, track, start, length, queue, hosts, config}` |
| `now_playing` | `{title, artist, album, path, kind, start, length, talk_at, index}` | 新一段（曲目+串场）排进时间线时；`start/length` 为 44100Hz 样本数 |
| `progress` | `{pos, start, total}` | 每 0.5 秒；当前进度 = `(pos - start) / total` |
| `dialog_line` | `{host, text, at}` | 口播**真正开始响**的那一刻才推，不是生成时 |
| `queue_changed` | `{queue: [{title, artist, kind, start, length}]}` | 队列变化 |
| `config` | `{applied: {...}}` | 热更新结果 |
| `paused` / `resumed` / `talk_skipped` / `stopped` | `{}` | 状态迁移 |
| `error` | `{where, message}` | 准备阶段异常（TTS/LLM） |

### 前端 → 服务端

```json
{"type":"cmd","cmd":"...","payload":{}}
```
回执：`{"type":"ack","cmd":"...","ok":true,"data":...}` 或 `{"ok":false,"error":"..."}`。

| `cmd` | `payload` | 说明 |
|---|---|---|
| `get_state` | — | 取快照 |
| `pause` / `resume` / `toggle` | — | 暂停/继续（暂停时位置冻结） |
| `next` | — | 立刻切下一首（硬切） |
| `skip_talk` | — | 跳过当前正在播的这段话，音乐继续 |
| `set_config` | `{speak_every, long_every, crossfade, duck_db, emotion_tags, mode, voice_id, letter_every, ...}` | 热更新，不重启 |
| `set_preset` | `{"name":"chatty"}` / `{"name":"quiet"}` | 热闹 / 少说话 |
| `shutdown` | — | 退出服务 |

### 引擎侧 API（`aidj/engine.py` 的 `Radio`）

```python
radio.subscribe(cb)          # cb(event_dict)；在音频线程调用，实现要非阻塞
radio.start(sink)            # 后台线程启动，sink(block) = sounddevice stream.write
radio.stop() / pause() / resume() / skip_talk() / skip_next()
radio.apply_config(patch)    # 返回实际生效的键
radio.apply_preset("chatty"|"quiet")
radio.snapshot()
```

---

## 附录 B：M2 控制面扩展（`get_config` / `audition` / 曲库 / 来信 / 音量）

> 所有命令仍走 `{"type":"cmd","cmd":"...","payload":{...}}` → `{"type":"ack","cmd":"...","ok":true,"data":{...}}`。
> 失败时 `ok:false, "error":"..."`。

### 新增命令

| `cmd` | `payload` | ack `data` |
|---|---|---|
| `get_config` | — | `config_summary`（见下） |
| `audition` | `{voice_id, text?}` | `{voice_id, mime:"audio/wav", audio_base64, duration}` —— 用指定音色合成一句话（默认「你好，这里是夜航船，我是你的电台主持人。」） |
| `test_tts` | `{text?}` | `{mime, audio_base64, duration, engine}` —— 用当前引擎合成一句 |
| `test_llm` | `{text?}` | `{ok:true, model, latency_sec, reply}`；失败 `ok:false, error` |
| `library_info` | — | `library_info`（见下） |
| `rescan` | — | `library_info`（同时广播 `library_changed`） |
| `add_dir` | `{path}` | `library_info`（不存在则 `ok:false`；成功后广播 `library_changed`，并持久化到 `settings.json`） |
| `remove_dir` | `{path}` | `library_info` |
| `track_preview` | `{path}` | `{mime:"audio/wav", audio_base64, duration}` —— 曲目前 12 秒 |
| `set_volume` | `{volume: 0..100}` | `{volume, muted}` |
| `mute` | `{mute: bool}` | `{volume, muted}` |
| `letters_list` | — | `{letters: [letter...], pending: int}` |
| `letters_generate` | `{n?: 3}` | `{added: int, letters: [letter...], pending: int}` |
| `letters_clear` | — | `{letters: [], pending: 0}` |
| `letters_play` | `{id}` | `{queued: true}` —— 把信插队到下一次切歌时就念（会立刻跳过去） |

`letter` = `{id, sender, city, song, text, created, used}`。

`set_config` 新增可热更新的键：
- `tts_engine`：`"volc3" | "edge" | "kokoro" | "sapi" | "auto" | "openai" | "minimax" | "dashscope" | "azure" | "volc"`（切换会重建 TTS 引擎，缺 key 时 ack `ok:false`）
- `hosts`：`{"0": "voice_id", "1": "voice_id"}`（按主持人下标改音色；旧的 `voice_id` 等价于 `hosts.0`）
- 其余（`speak_every / long_every / crossfade / duck_db / emotion_tags / mode / letter_every`）不变
- 上述改动会落盘到 `settings.json`（与 `config.toml` 同目录，已 gitignore），下次启动自动应用

### `config_summary`

```json
{
  "llm":   {"model": "doubao-seed-2.1-pro", "base_url": "https://...", "key_set": true},
  "tts":   {"engine": "volc3", "label": "豆包 3.0（multi_male_...）", "voice_id": "...", "key_set": true,
            "engines": [{"name": "volc3", "label": "豆包语音合成 3.0（Seed TTS 3.0）", "configured": true, "current": true}]},
  "hosts": [{"name": "阿哲", "voice_id": "..."}, {"name": "小满", "voice_id": "..."}],
  "music_dirs": ["F:/老移动硬盘/音乐", "D:/90大寿"],
  "letters": {"every": 4, "auto_generate": true, "pending": 2},
  "radio": {"speak_every": 1, "long_every": 3, "crossfade": 3.5, "duck_db": -15.0,
            "emotion_tags": true, "mode": "shuffle", "letter_every": 4},
  "volume": 70, "muted": false
}
```

### `library_info`

```json
{"count": 251, "total_seconds": 65880,
 "dirs": [{"path": "F:/老移动硬盘/音乐", "count": 248, "exists": true},
          {"path": "D:/90大寿", "count": 3, "exists": true}]}
```

### 新增事件

| `event` | `data` |
|---|---|
| `library_changed` | `library_info` |
| `volume` | `{volume, muted}` |
| `letters_changed` | `{letters:[...], pending}` |
| `config` | 已有；`applied` 里会出现上述新键 |

### `state` 快照新增字段

`snapshot()` 增加 `volume`、`muted`。`hosts` 里每项加 `voice_id`（已有）。

---

## 附录 C：M4 控制面扩展（首次配置 / 本地 GPU TTS / 导出 / QuickCart / 曲目列表）

### 新增命令

| `cmd` | `payload` | ack `data` |
|---|---|---|
| `setup_status` | — | `{ready, has_llm_key, has_volc3_key, llm_base_url, llm_model, config_path, secrets_path}`；`ready = has_llm_key`（volc3 key 缺失不阻断，只是会退化到无情感标签/换引擎） |
| `save_secrets` | `{llm_api_key?, llm_base_url?, llm_model?, volc3_api_key?}` | 同 `setup_status`（写入 `secrets.toml` 后热重建 LLM 客户端与 TTS 引擎；空字符串忽略） |
| `export_show` | `{tracks?: 3}` | `{started: true, tracks}` —— 后台离线渲染一段节目（当前配置，N 首）到 `out/exports/show_YYYYmmdd_HHMMSS.mp3`（无 ffmpeg 则 `.wav`）；完成后事件 `export_done {path}` / `export_failed {error}` |
| `quick_cart` | `{id: "ident"|"hour"|"thanks"}` | `{ok: true, text, duration}` —— 立刻在音乐上叠一句台标/整点报时/致谢（TTS 合成，duck 生效，同句推 `dialog_line`） |

### 修改的命令

- `set_config` 新增键：
  - `persona: {show?, city?}` —— 节目名 / 城市，落盘 `settings.json` 的 `persona`
  - `tts_engine` 新增可选 `"local_gpu"`：OpenAI 兼容 `/v1/audio/speech`（配置在 `config.toml` 的 `[tts.local_gpu]`：`base_url` 默认 `http://127.0.0.1:9880`、`api_key` 可空、`model` 默认 `tts-1`、`voice` 默认 `default`、`speed` 1.0）
- `library_info` 新增字段 `tracks: [{path, title, artist, album, duration}]`（当前曲库全量，最多 500 条）
- `config_summary` 新增 `persona: {show, city}`

### 新增事件

| `event` | `data` |
|---|---|
| `export_done` | `{path, tracks, seconds}` |
| `export_failed` | `{error}` |
