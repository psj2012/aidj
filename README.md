# AIDJ · 本地曲库 AI 电台（Windows）

把**一个音乐文件夹**变成一档有主持人串场的电台：自动选歌、等功率交叉淡化、
主持人压低音乐说话、每几首来一段长口播、整点报时。音乐不联网、不被上传，
LLM 只负责写词，语音在本地合成。

```
你:   python -m aidj play --dir "D:/Music"
电台: [00:00.00] ▶ 《富士山下》— 陈奕迅 (4:19)
              🎙 开场：二十三点四十，成都的夜航船，阿哲在。这首《富士山下》先放着，别急着听懂它。
      [04:01.20] ▶ 《假如让我说下去》— 杨千嬅 (3:52)
              🎙 串场：刚才那首是二零零六年的冬天。同样的编曲，换一个人唱，就变成另一种疼。
```

---

## 1. 快速开始

```bash
cd D:\AIDJ

# 1) 看看曲库扫出来什么（先确认标签/时长正确）
python -m aidj scan --dir "D:/Music"

# 2) 电台模式实时播放（Ctrl+C 停止）
python -m aidj play --dir "D:/Music"

# 3) 想放哪就放哪：路径随便给，可以给多个（含中文、含空格都行）
python -m aidj play --dir "F:/老移动硬盘/音乐"
python -m aidj play --dir "F:/老移动硬盘/音乐" --dir "D:/下载的歌" --dir "E:/Music"

# 4) 不想开声音，先离线渲染一段试听
python -m aidj render --dir "F:/老移动硬盘/音乐" --tracks 3 --out out/preview.wav

# 5) 换个主持人音色（生成 6 个候选，听哪个顺耳就填到 config.toml 的 tts.sid）
python -m aidj voice-samples

# 6) 多家 TTS 横评（延迟/RTF + 盲听样本，不花钱默认跑本地三家）
python -m aidj bench-tts --blind
```

也可以直接改 `config.toml`，然后双击 **`run.bat`**：

```toml
[radio]
music_dir = "F:/老移动硬盘/音乐"
music_dirs = ["D:/下载的歌", "E:/Music"]   # 额外的库，会和 music_dir 合并
```

**首次配置**：把 `secrets.example.toml` 复制成 `secrets.toml`，填自己的 LLM / TTS key
（`secrets.toml` 已被 `.gitignore` 排除，不会提交）。`config.toml` 里只放非敏感项。

依赖已经装好在当前 Python 环境里：`openai / numpy / sounddevice / mutagen / sherpa-onnx`。

## 1.5 每天怎么用（三个场景）

```bash
# A. 边工作边听自己的曲库（默认双主持：阿哲 + 小满）
cd D:\AIDJ
python -m aidj play

# B. 换一种听法
python -m aidj play --mode order            # 按文件夹顺序，不随机
python -m aidj play --mode smart            # 同歌手/同年代优先（最像真电台）
python -m aidj play --dir "E:/新的歌"        # 临时换目录，可给多次

# C. 先听听效果，不占用音箱
python -m aidj render --tracks 4 --clip 45 --out out/try.wav
```

双击 `run.bat` 等同于 `python -m aidj play`（曲库读 `config.toml`）。
停止：`Ctrl+C`。切歌/换主持人音色都只改 `config.toml`，不用动代码。

## 1.6 双主持（对谈）模式

`config.toml` 里写了两个 `[[persona.hosts]]` 就自动进入对谈模式：

| 场合 | 说话形状 | 什么时候发生 |
|---|---|---|
| 开场 | 2–3 句，两人各一句 | 节目开始 |
| 串场 | 2–3 句，第二个人接住第一个人的话 | 每 `speak_every` 首（默认每首） |
| 长聊 | 5–8 句，可以打趣、拆台、补充 | 每 `long_every` 首（默认每 3 首） |
| 整点 | 1–2 句报时 + 台名 | 每小时一次 |

关掉对谈：删掉其中一个 `[[persona.hosts]]`，就回到单人模式。

## 1.7 听众来信 / 点歌

DJ 会每隔几首念一封来信，念完接着放来信点的歌（点歌只从你的曲库里找，找不到就只念信）。

```bash
python -m aidj letters --gen 3          # 自动写 3 封（点歌只会从曲库里挑）
python -m aidj letters                  # 看信箱里有什么
python -m aidj letters --add --sender 小林 --city 重庆 --text "修鞋师傅每晚都在哼歌" --song "Fool Again"
python -m aidj letters --clear          # 清掉播过的
```

信箱就是一个 `letters.jsonl`，一行一封，记事本也能改。电台开着时如果信箱空了，
会自己写新的（`[letters] auto_generate`），所以可以一直放下去。

## 路线图 Roadmap

**已完成**

- 引擎：曲库扫描、双主持对谈、豆包 3.0 TTS、情感标签、听众来信点歌
- 本地 WebSocket 控制面 + Tauri 2 桌面壳（电台 / 曲库 / 来信 / 主持人 / 设置五页）

**进行中**

- M2：主持人音色切换（已可用）、音色试听、设置持久化、曲库/来信/设置页真实数据、音量控制

**计划**

- M3：托盘常驻、PyInstaller sidecar、NSIS 安装包
- M4 / P1：录音导出、QuickCart 音效垫片、节目单、更多 mixer 参数、汽水音乐伴播
- 更多 TTS 引擎（含本地显卡部署：CosyVoice2 / IndexTTS2 / GPT-SoVITS / Fish Speech）

完整路线、里程碑与版本对应见 [docs/ROADMAP.md](docs/ROADMAP.md)。
问题与想法请开 [Issue](https://github.com/psj2012/aidj/issues)。

## 2. 配置（`config.toml`）

| 段 | 关键项 | 说明 |
|---|---|---|
| `[llm]` | `base_url` `api_key` `model` | 默认用 Hermes 现在这套火山网关（`doubao-seed-2.1-pro`，关掉思维链后 1.5 秒出稿）。任何 OpenAI 兼容接口都能换。 |
| `[tts]` | `engine` `sid` `speed` | `volc3`（默认）= 豆包 3.0，两位主持各用各的音色；也可换 `auto`（Edge→Kokoro 兜底）/ `edge` / `kokoro` / `sapi` / `minimax` / `dashscope` / `azure` / `openai`。 |
| `[persona]` | `name` `show` `city` `style` `banned` | 节目名、城市、说话方式；`banned` 里加你讨厌的口头禅。两位主持人写在下面的 `[[persona.hosts]]` 里（名字 + voice_id + 性格）。 |
| `[radio]` | `mode` `speak_every` `long_every` `crossfade` `duck_db` | 见下。 |

`[radio]` 里最影响听感的四个数：

- `mode`：`shuffle` 彻底随机 / `order` 按文件夹顺序 / `smart` 同歌手同年代优先（最像真电台）。
- `speak_every`：每几首之间串一次场。1 = 每首都串（电台感最强，也最费 LLM）。
- `long_every`：每几首来一段 70–150 字的长口播（聊歌里的细节、年代、场景），0 = 关闭。
- `duck_db`：说话时音乐压低多少 dB。默认 −15，想更"电台"可以 −18，想让人声更贴音乐可以 −10。

## 3. 它是怎么工作的

```
扫描曲库 → 逐首读标签(mutagen) → 选歌(Sequencer)
   ↓ 上一首还在播的时候，后台线程就开始准备下一首
解码(ffmpeg→PCM) ─→ 响度统一到 −15dB RMS（各来源音量不忽大忽小）
   ↓
LLM 写口播（带上下文的提示词，禁用抖音腔）
   ↓
Kokoro 合成语音（24k→44.1k，统一到 −18dB RMS）
   ↓
混音器按时钟排 clip：音乐交叉淡化 + 口播压在上面（ducking 曲线 180ms 压下 / 650ms 抬回）
   ↓
sounddevice 输出 / 或写 wav 文件
```

三个关键设计：

1. **不卡顿**：口播在上一首播放期间就写好了、合成了。切歌那一刻是"0 秒开播"，不是现生成现播。
2. **不忽大忽小**：每首歌按 RMS 拉到同一响度，同时用峰值限制器防止叠加大爆音。
3. **不油腻**：系统提示里锁死了字数、禁用词（"接下来让我们一起来听""敬请欣赏""治愈你的心灵"…），
   并且把"最近说过什么"喂回去避免复读；输出后再做一次清洗，TTS 不会念出引号和 markdown。

## 4. 怎么让它更像真人

| 想要 | 改哪里 |
|---|---|
| 情感标签（豆包的杀手锏） | `[radio] emotion_tags = true`：长口播开头会自动带一个 `[sighs]` / `[whispering]` / `[gentle]` 这类标签，语气立刻不一样；只有 volc3 生效，切到别的引擎会自动剥掉 |
| 更自然的中文口播 | `[llm] model` 换成 `glm-5.4` / `qwen3.8-max`（慢 3–5 秒，但更会说话），或把 `thinking = true` |
| 更像电台主持人的音色 | 现在是豆包 3.0 的「悠悠君子」（100Hz、语速慢）；备选 `multi_male_m191_v3_uranus_bigtts`（云舟）。九个中文音色都在 `out/voices_volc/` 里，听中哪个改 `[tts.volc3] voice_id` |
| 更像夜话/更克制 | 改 `[persona] style`，把"偶尔自嘲"换成"少说话，多留白"；`speak_every = 2` |
| 有垫乐的长口播 | `mixer.py` 里加一条 music clip 门槛更低的 duck 曲线即可（当前长段口播直接压在音乐上） |
| 只当背景电台不打扰 | `speak_every = 3`、`long_every = 10`、`duck_db = -20` |

## 5. 目录结构

```
D:\AIDJ
├─ config.toml              配置（LLM / TTS / 主持人 / 电台行为）
├─ run.bat                  双击启动
├─ aidj\
│  ├─ config.py             tomllib 配置加载
│  ├─ library.py            曲库扫描、标签、选歌策略
│  ├─ llm.py                DJ 写词（提示词 / 清洗 / 降级模板）
│  ├─ tts.py                Kokoro 本地语音 + SAPI 兜底 + 响度统一
│  ├─ mixer.py              解码、交叉淡化、ducking、软限幅
│  ├─ engine.py             时间线排布 + 后台预生成流水线
│  └─ cli.py                命令行
├─ models\kokoro\           177MB 离线语音模型
└─ out\                     渲染样本、试听文件、音色样本
```

## 5.5 桌面端（Tauri 2 + React）

引擎侧已就绪（M0）：`python -m aidj serve` 启动本地 WebSocket 控制面（只监听 127.0.0.1，带一次性 token 鉴权）。

```bash
# 终端 A：引擎（真实声卡播放）
python -m aidj serve --port 8765 --token dev
# 终端 B：前端（浏览器里也能看界面）
cd apps/desktop && npm install && npm run dev
# 打开 http://localhost:5173/?ws=ws://127.0.0.1:8765&token=dev
```

Tauri 桌面壳（需要 Rust + MSVC「C++ 生成工具」）：

```bash
cd apps/desktop && npm run tauri dev
```

壳会自动拉起 `python -u -m aidj serve`（开发态）或同目录的 `aidj-engine.exe`（打包态），读它的
`READY {"port":..,"token":..}` 然后把端口与 token 用 `engine-ready` 事件交给前端。
事件与命令的完整协议见 `docs/DESIGN.md` 附录 A。

### 本地 TTS（GPU / CPU）

- **本地 GPU · CosyVoice3 GGUF（audio.cpp 服务，实测 RTX 5080 可用）**
  - 文件都在 `D:/AIDJ/models/audiocpp/`：`bin/audiocpp_server.exe`（CUDA 版，cudart DLL 已放齐；`bin_vulkan/` 是 Vulkan 备用版）、`cosyvoice3-q8_0.gguf`（2.26GB）、`server.json`、`voices/azhe.wav|xiaoman.wav` + `prompt_text`（参考音色，用豆包 3.0 合成后克隆）。
  - 启动服务：双击 `scripts/start_local_gpu_tts.bat`（监听 `http://127.0.0.1:9880`，`/health` `/v1/models` `/v1/audio/speech`）。首次请求加载模型 + CUDA graph warmup 约 35s（Vulkan 版约 11s），之后每句 ~0.6s（RTX 5080）。
  - AIDJ 设置页「语音引擎」→ 选「本地 GPU（OpenAI 兼容 /v1/audio/speech）」；配置在 `config.toml` 的 `[tts.local_gpu]`（base_url / model=cosyvoice3 / voice=azhe 默认）。**双主持双音色**：`[[persona.hosts]]` 里每人有 `local_voice`（阿哲=`azhe`，小满=`xiaoman`），合成时自动切到各自参考音色。服务没起时该项显示「未配置」，强切会被拒绝并提示原因。
- **本地 CPU · Kokoro 82M（已内置 sidecar）**
  - `sherpa_onnx` 已打进 `aidj-engine.exe`（sidecar 44MB）；模型在 `D:/AIDJ/models/kokoro`（`[tts] model_dir` 指向它）。
  - 设置页选「Kokoro 82M（本地 CPU）」；实测合成 3.3s 音频约 4.6s（CPU），比 GPU 慢 5 倍左右，适合作离线兜底。

### 打包安装包（M3）

```bash
python scripts/build_sidecar.py          # ① PyInstaller → build/sidecar/aidj-engine.exe（约 34MB 单文件）
cd apps/desktop && npm run tauri build   # ② NSIS 安装包 → apps/desktop/src-tauri/target/release/bundle/nsis/
```

- 安装包是**当前用户安装**（无需管理员），包含桌面壳 + `aidj-engine.exe` sidecar + `config.toml`
- `secrets.toml`（API key）不打进安装包：装好后把它放到安装目录（与 `config.toml` 同目录）或 `%APPDATA%\aidj\`
- 桌面端行为：**点 X = 退出并停止播放**（引擎随之退出）；最小化不退出，托盘左键恢复主窗，右键菜单「播放/暂停 · 跳过这段话 · 下一首 · 显示主窗口 · 退出 AIDJ」；引擎子进程意外退出会被看门狗自动拉起并重连；单实例（已在运行时再打开只会把旧窗口叫到前面）；引擎带父进程看护（桌面壳崩溃/被强杀时引擎 2 秒内自行退出，不留孤儿进程）
- 首次启动没 key 会弹「首次配置」窗（LLM Base URL / API Key / 模型 / 豆包 3.0 Key）→ `save_secrets` 写入 `secrets.toml` 并热重建 LLM/TTS
- 设置页可改节目名 / 城市（`persona.show/city`）、切换已配置的 TTS 引擎（豆包 3.0 / 本地 GPU / 本地 CPU Kokoro / Windows SAPI / Edge）；本地 GPU 引擎见 `config.toml` 里 `[tts.local_gpu]`（OpenAI 兼容 `/v1/audio/speech`，先起 `scripts/start_local_gpu_tts.bat`）
- 串场词/来信在 `config.toml`：`[radio] talk_lines_min/talk_lines_max`（短串场句数范围）、`long_lines_min/long_lines_max`（长聊句数范围）；`[llm] temperature` 调创造力；来信没点歌时引擎会让 LLM 按来信内容从曲库里挑最贴的一首（`letters.pick_song_for_letter`）
- 电台页有「导出节目」（`export_show` 离线渲染 N 首到 `out/exports/*.mp3`）与「台标 / 报时」按钮（QuickCart：`quick_cart {ident|hour|thanks}`，文案可在 `config.toml` 的 `[carts]` 自定义）
- **歌词**：电台页点大封面可切到「歌词」面板（再点切回），根据进度自动高亮滚动。取词顺序：音频内嵌标签（ID3 USLT / Vorbis LYRICS）→ 同目录同名 `.lrc` → 网易云在线搜索（结果缓存到 `%APPDATA%\aidj\lyrics_cache`）。对应 WS 命令 `lyrics {title, artist, path}` → `{lrc, synced, source}`

## 6. 已知限制

- 曲库要**本地文件**。汽水音乐的缓存是加密的，不能直接当曲库用（见 `docs/ANALYSIS.md` 的三个场景结论）。
- 每首歌的响度统一用的是 RMS，遇到动态极大的古典乐可能压得不够均匀；要更准可以接 `pyloudnorm`。
- 首次启动要 6–10 秒（加载语音模型 + 写开场词），之后每首的准备工作都在上一首播放期间完成。
- 交叉淡化是等功率线性淡入淡出，不做 beat matching。真要接歌（DJ 打碟那种），得另做 BPM/节拍对齐。
