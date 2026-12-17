# AIDJ 路线图（Roadmap）

> 一句话：从「能用的命令行 AI 电台」走到「双击就能开的 Windows 桌面电台」——先让声音**听得见、可调、可恢复**，再补录音导出和节目化。

里程碑口径与 `docs/PRODUCT_PLAN.md`（M0–M4、P0/P1/P2）一致。仓库暂未打版本 tag，下表的「版本」一列以 `git log` 的 commit 为准（最近一次 `6bcbf5c`）。

## 已完成

| 模块 | 内容 | 版本 / commit |
|---|---|---|
| 电台引擎 | 曲库扫描（多目录 · 标签 · 时长）、选歌（`shuffle` / `order` / `smart`）、等功率交叉淡化、说话时 ducking、逐首响度统一 | `23ddc43` |
| 双主持 | 开场 / 串场 / 长聊 / 整点台呼四种说话形状，两位主持人各用各的音色 | `23ddc43` |
| 语音合成 | 默认豆包 3.0（`volc3`）；引擎注册表：`volc3` / `edge` / `kokoro` / `sapi` / `auto` / `openai` / `minimax` / `dashscope` / `azure` / `volc`；Edge 内置重试，Kokoro 本地兜底 | `23ddc43` |
| 情感标签 | 长口播句首的 `[sighs]` / `[gentle]` 等白名单标签；只有 `volc3` 生效，其它引擎自动剥离 | `23ddc43` |
| 听众来信 / 点歌 | `letters.jsonl` 信箱、自动生成来信、点歌只从本地曲库匹配（找不到就只念信） | `23ddc43` |
| 控制面（M0） | `python -m aidj serve` 本地 WebSocket（仅 127.0.0.1 + 一次性 token）；事件 `now_playing` / `progress` / `dialog_line` / `queue_changed` / `error`；命令 `pause` / `resume` / `next` / `skip_talk` / `set_config` / `set_preset` / `get_state` / `shutdown` | `2c09f76` |
| 桌面壳（M0） | Tauri 2 + React 18 + TS，五页：电台 / 曲库 / 来信 / 主持人 / 设置；壳自动拉起引擎并转发 `engine-ready` | `2c09f76` |
| 稳定性 | 引擎输出统一 UTF-8（修 cmd / Explorer 启动乱码）；python 候选链 + `engine_info` 轮询 + 连接失败提示 | `5ea3f64`、`6bcbf5c` |
| 文档 | `docs/PRD.md`、`PRODUCT_PLAN.md`、`DESIGN.md`（附录 A 控制面协议）、`TTS.md`、`OPEN_SOURCE.md` | `23ddc43` |

## 进行中 / 下一步（M2 → M3）

**M2 桌面五页接真实数据（已完成）**

- [x] 主持人音色切换：两位主持人各自的音色都能即时切换（`set_config hosts`）
- [x] 音色试听：`audition` 命令按指定音色合成一句话（base64 WAV 回前端播放）
- [x] 设置持久化：落盘 `settings.json`（已 gitignore），重启自动应用
- [x] 曲库页 / 来信页 / 设置页真实数据：`library_info` / `rescan` / `add_dir` / `remove_dir`、`letters_list` / `letters_generate` / `letters_clear`、`get_config` / `test_llm` / `test_tts`、音量/静音（`set_volume` / `mute`）
- [x] 来信插队：`letters_play` 把选中的信插到下一首就念（准备代际 `_prep_gen` 作废旧的预生成）
- [x] 协议文档：`docs/DESIGN.md` 附录 B

**M3 做成一个能发给朋友的安装包（进行中）**

- [x] 托盘常驻 + 关窗不退出（右键菜单：播放/暂停 · 下一首 · 跳过这段话 · 显示主窗口 · 退出 AIDJ）
- [x] 引擎看门狗：子进程意外退出 → 自动拉起 + 前端重连（换端口也能自动跟上）
- [x] PyInstaller 把引擎打成 `aidj-engine.exe` sidecar（`scripts/build_sidecar.py`，~34MB）
- [x] NSIS 安装包（`npx tauri build` → `aidj-desktop_0.1.0_x64-setup.exe`，~34.5MB；resources 打 sidecar + config.toml；当前用户安装；secrets.toml 由用户放到安装目录或 `%APPDATA%\aidj\`）

## 规划（M4 / P1）

- [x] **录音导出（G-09）**：`export_show {tracks}` 离线渲染当前配置的 N 首节目到 `out/exports/show_*.mp3`（Radio 页面「导出节目」按钮，完成弹 toast）
- [x] **QuickCart 音效垫片（G-10）最小版**：`quick_cart {ident|hour|thanks}` 立刻在音乐上叠一句台标/报时/致谢（TTS 合成 + duck；文案可用 `[carts]` 自定义）
- [~] **节目单 / 整点台呼定制（G-11）**：节目名 / 城市（`persona.show/city`）可在设置页改并落盘；按时段切人设、台呼文案还未做
- [ ] **更多 mixer 参数暴露**：ducking 曲线、淡化时长、限幅阈值给到设置页。
- [ ] **汽水音乐伴播**：SMTC 作为第二个音源，和本地曲库混播（场景②原型见 `D:\Code\qishui_ai_radio_v2.py`）。

- [x] **首次启动引导**：没 key 时弹窗填 LLM Base URL / API Key / 模型 / 豆包 3.0 Key → `save_secrets` 写入 `secrets.toml` 并热重建 LLM/TTS

**更远（P2，不排期）**：声音克隆 GUI、多主持阵容 / 嘉宾串场、场景模式（工作 / 睡前 / 开车）、播客化导出。

## 更多 TTS 引擎（含本地 GPU 部署）

> 对应 issue #1 的第二点：「希望支持更多种语音模型，比如说本地显卡可以部署的」。
> **状态：待办路线项，尚未实现**——下面写的是计划，不是已完成。

### 现状

- 引擎注册表在 `aidj/tts_providers.py` 的 `REGISTRY`：`volc3` / `edge` / `kokoro` / `sapi` / `auto` / `openai` / `local_gpu` / `minimax` / `dashscope` / `azure` / `volc`；
  所有引擎实现同一个接口（`synth(text) -> np.float32`），混音、ducking、预生成都不用动。
- 切换方式：改 `config.toml` 的 `tts.engine`（或桌面端设置页），换引擎只改一行。
- 本地目前有 Kokoro（CPU，RTF ≈ 0.83）；**本地 GPU 接入**：已新增 `local_gpu` 引擎（OpenAI 兼容 `POST /v1/audio/speech`，配置 `[tts.local_gpu]` 的 `base_url/api_key/model/voice/speed`，默认 `http://127.0.0.1:9880`）；把 CosyVoice2 / GPT-SoVITS / Fish Speech / IndexTTS2 等任意带 OpenAI 兼容接口的服务起在本地即可在设置页切过去（具体模型部署未随仓库分发，待补各模型启动示例）。

### 计划

1. **接入本地 GPU 推理的开源 TTS**：CosyVoice2 / IndexTTS2 / GPT-SoVITS / Fish Speech（`docs/TTS.md` 里 5080 级显卡可跑，支持 3 秒克隆）。
2. **接入方式（不重写引擎）**：
   - 优先走 **OpenAI 兼容的 `/v1/audio/speech`** 或各自 HTTP API——模型权重由独立的本地推理服务加载（例如 `http://127.0.0.1:9880`），AIDJ 只做 HTTP 客户端，不把 5–10 GB 模型塞进 sidecar；
   - 在 `tts_providers.py` 里**新增一个引擎类**（继承 `BaseEngine`，填 `name` 与 `synth()`），注册进 `REGISTRY` 即可接入；
   - 配置形态建议 `[tts.local_gpu]`：`base_url` / `voice` / `ref_audio`（克隆参考音）/ `speed`；设置页加一档「本地 GPU」。
3. **兼容与降级**：不支持的引擎由 `supports_tags=False` 自动剥掉情感标签；本地服务没起时沿既有降级链（`auto` → Edge → Kokoro）回退，并在界面给出提示。
4. **验收**：各引擎的延迟 / RTF / 听感进 `python -m aidj bench-tts --blind` 对比表，结论补写到 `docs/TTS.md`。

### 暂不做

- Intel NPU 跑 TTS：`docs/TTS.md` 已实测是断的（算子形态不匹配），NPU 只留给 VAD、降噪、Whisper 这类常驻小模型。

---

问题与想法请开 [Issue](https://github.com/psj2012/aidj/issues)；本文件随每个里程碑更新。
