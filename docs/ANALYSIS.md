# 三个场景的技术判断（2026-12 实测）

## 结论先行

| 场景 | 好不好做 | 关键瓶颈 | 现在有什么 |
|---|---|---|---|
| ① 汽水音乐「随机播放」 | 能做，但只能"事后点评" | 闭源 App，系统只能看到"正在播放什么"，看不到"下一首是什么" | 已有原型 `D:\Code\qishui_ai_radio_v2.py`（SMTC 监听 + 压低/暂停 + 本地 TTS） |
| ② 汽水音乐「播放歌单」 | **最好做，体验也最好** | 同上，但歌单是你自己填的 → 能提前知道下一首，做到 0 延迟开播 | 同上，原型已带「尾声预生成」 |
| ③ 本地音乐目录 | **完全可控** | 没有技术瓶颈，只是要自己写播放器 | 本仓库 `aidj`，已能实时播放 / 离线渲染 |

---

## SUB/WAVE 能不能开箱即用

**它是什么**：自建网络电台。一整套 Docker 栈——Icecast（推流）+ Liquidsoap（混音/交叉淡化/ducking）+ Node 控制器（选歌、写词）+ Next.js 播放器 + Caddy，一个源，**所有听众听同一首歌的同一秒**。

| 维度 | 实际情况 |
|---|---|
| 部署 | 官方 all-in-one 镜像，`docker compose up` 能起；也可以在 Railway 一键部署。需要 Docker 常驻 |
| 音乐来源 | **必须**接一个音乐服务器：Navidrome / Jellyfin / Plex / Subsonic，或 folder source 插件。不是"指个本地目录就完事" |
| 大脑（LLM） | 任何 OpenAI 兼容端点，包括你现在这套火山网关 → 中文写词没问题 |
| 声音（TTS） | Piper / Kokoro / Chatterbox / PocketTTS / OpenAI / ElevenLabs / **任意 HTTP 端点**。没有内置中文云 TTS，但有 HTTP 端点就能接豆包、MiniMax |
| 中文真人感 | 需自己调：persona 的人设提示词（英文写死）、zh 音色（Piper `zh_CN-huayan` 一般，Kokoro zh 中等，云 TTS 最好） |
| 你本机怎么听 | 它是个**服务器**：要么浏览器开 `http://localhost/listen`，要么用它的桌面播放器/PWA 连自己的流。多一层，但能用 |
| 适合谁 | 想给朋友一个网址同时听、想 24 小时不停播、想要"节目单/台呼/jingle"这一整套 |
| 不适合谁 | 只想本机边工作边听、不想常驻 Docker、不想维护音乐服务器 |

**判断**：能开箱跑起来，但"开箱"之后你还得做三件事——接音乐服务器、挑中文音色、改人设提示词。对"我一个人在电脑前听"来说，是拿整套广播基础设施解决一个播放器的问题。

## radio-dj（有两个同名项目，差别很大）

| 项目 | 状态 | 判断 |
|---|---|---|
| `Project-DJ/radio-dj` | 0 star，2026-03 建，2026-04 之后没再提交，仓库几乎没有说明 | 实验性空壳，**不建议** |
| `johncrash64/radio-dj` | Go 写的常驻电台，63 star，2026-08 还在更新；ffmpeg→Icecast、~50MB 内存、BYOK、可编辑"技能" | 比 SUB/WAVE 轻，思路干净，但**仍然是推流服务器**，同样要自己解决中文 TTS |

**共同点**：两者都是"英文优先的广播服务器"。中文口播文本没问题（LLM 写），但**声音**要自己接——这是"真实感"的命门，不是架构问题。

## 为什么最后是自己写（场景 ③）

1. **少一整层**：本机听歌不需要 Icecast 推流再拉回来，`sounddevice` 直接出声。
2. **中文语音能挑**：Kokoro 本地离线（免费、无代理、CPU 实时）；不满意随时换云 TTS，接口只有一处。
3. **混音级别的控制**：口播压在音乐上（ducking 180ms 压下 / 650ms 抬回）、等功率交叉淡化、每首统一响度——这三件事是"像不像电台"的关键，自己写 200 行就有，而且能**离线渲染成文件先试听**再上线。
4. **提示词就是产品**：禁用词、字数、上下文（上一首/下一首/时间/最近说过什么）都在 `aidj/llm.py` 里，改一行就换一个风格。

## 场景 ①② 的技术路线（已验证可行）

Windows 的 **SMTC**（`GlobalSystemMediaTransportControlsSessionManager`）能读到汽水音乐"正在播放：歌名/歌手/进度"，还能发 play/pause：

- **切歌那一刻**：暂停汽水 → 说完 → 恢复（最干净，听众不会漏掉歌词）
- **或者 duck**：`pycaw` 把汽水会话音量压到 16%，说完抬回（不打断播放，更像电台）
- **歌单模式（场景②）**：歌单是你自己填的，所以能在当前这首**还剩 20 秒**时就把下一首的台词和语音准备好，切歌瞬间 0 延迟开播
- **随机播放（场景①）**：系统不知道下一首是什么，只能"评论刚播完的 + 顺带铺垫气氛"，做不到"提前预告下一首"

已有的原型脚本：`D:\Code\qishui_ai_radio_v2.py`（SMTC 监听、双主持人 A/B、预生成、kokoro/edge/openai 三种 TTS、暂停/duck 两种介入）。它和本仓库是两套代码，建议下一步把它的 SMTC 采集接到 `aidj` 的引擎上，共用同一套写词与音色，避免维护两份。

## 参考

- SUB/WAVE 官网：https://www.getsubwave.com/
- `Project-DJ/radio-dj`：https://github.com/Project-DJ/radio-dj
- `johncrash64/radio-dj`：https://github.com/johncrash64/radio-dj
- Kokoro 离线模型（sherpa-onnx 发行版）：`kokoro-int8-multi-lang-v1_1`
