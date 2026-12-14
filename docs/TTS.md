# TTS 选型（2026-12 实测 + 公开价格）

用途固定：中文电台口播，一句 20–150 字，每几分钟一句，需要"像真人、能压低音乐说话"。
结论写在最前面：**这个用途上一晚的合成量约 0.5 万字符，云端最贵的一家也就几块钱**，所以按"像不像真人"选，不用按价格选。

## 一张表

| 方案 | 类型 | 中文自然度 | 克隆 | 价格（折人民币） | 本机直连 | 备注 |
|---|---|---|---|---|---|---|
| 火山 豆包 语音合成 **3.0**（Seed TTS 3.0） | 云 | ★★★★★ | 支持（音色设计/注册） | 1.6 元/万字符 ≈ **3.2 元/万汉字**（1 汉字=2 字符） | ✔ voice.cn-beijing 可达 | **首选**。1000+ 音色、80+ 情感标签、17 种方言；`X-Api-Key` 鉴权 |
| 火山 豆包 语音合成 2.0 | 云 | ★★★★☆ | 支持（复刻 2.0 + 音色槽位） | 1.6–6.5 元/万字符 | ✔ openspeech 可达 | 上一代；3.0 没权限时过渡用，appid+token 鉴权 |
| MiniMax Speech 2.8 HD/Turbo | 云 | ★★★★★ | 10 秒克隆 | ¥2–6/万字符，**1 汉字算 2 字符** | ✔ 可达 | 情感标签最细；注意计费换算 |
| 阿里 Qwen-Audio-3.0-TTS / CosyVoice | 云 | ★★★★☆ | 支持 | 1 元/万字符 | ✔ dashscope 可达 | 最便宜，方言强 |
| 讯飞 | 云 | ★★★★ | 支持 | 字符包，几十元起 | ✔ 可达 | 稳，偏播报腔 |
| Azure Neural | 云 | ★★★☆ | 支持 | $15/1M ≈ 1.1 元/万字符（HD ≈1.6）；每月 50 万字符免费 | ✔ 但首包 ~8s | 标准普通话，情感弱 |
| ElevenLabs Multilingual v2 | 云 | ★★★ | 强 | $0.08/1K ≈ 5.7 元/万字符 | ✔ 200 | 中文非母语级，偏贵 |
| OpenAI gpt-4o-mini-tts | 云 | ★★ | 无 | — | ✘ 12s 超时 | 排除 |
| **微软 Edge TTS** | 云（免费） | ★★★★ | 无 | 免费 | ⚠ **时通时不通**（5 次里挂 1 次，见下） | 加 3 次重试后基本可用 |
| **Kokoro 82M** | 本地 CPU | ★★★ | 无 | 免费 | 离线 | 现在的默认，RTF 0.86 |
| IndexTTS2 / CosyVoice3 | 本地 GPU | ★★★★★ | 3 秒克隆 | 免费（模型 5–10 GB） | 离线 | 5080 跑得动，开源第一档 |
| GPT-SoVITS v2 | 本地 GPU | ★★★★★ | 克隆之王（需微调） | 免费 | 离线 | 想克隆自己的声音 |
| Fish Speech / F5-TTS | 本地 GPU | ★★★★ | 支持 | 免费 | 离线 | 省资源 |

## 实测记录（本机，2026-12-14）

**Edge TTS 的连通性**——早先一次调用失败，我据此说"100% 不可用"，这是错的。连打 5 次：

```
#0 OK 22KB 2.0s    #1 OK 22KB 1.9s    #2 OK 22KB 4.0s
#3 OK 22KB 2.9s    #4 FAIL 0.6s ClientConnectorError
```

**4/5 成功，单句 2–4 秒**。失败是连接层随机重置。所以正确结论是：**Flaky，加 3 次重试就能用**（`tts_providers.EdgeEngine` 已内置重试）。YunxiNeural / XiaoxiaoNeural 的自然度明显高于 Kokoro，而且免费。

**同一句话三家对比**（36 字，`python -m aidj bench-tts --blind`）：

| 引擎 | 耗时 | 语音时长 | RTF | 字/秒 |
|---|---|---|---|---|
| **豆包 3.0（悠悠君子）** | **1.14s** | 8.23s | **0.14** | 31.5 |
| Edge TTS | 3.65s | 8.30s | 0.44 | 9.9 |
| Kokoro（本地 CPU） | 6.34s | 7.68s | 0.83 | 5.7 |

豆包 3.0 比本地 Kokoro 快 **5–6 倍**，比 Edge 快 3 倍，音质还更好。

**3.0 行内情感标签实测有效**（同一句话，标签改变语气和时长，且不会被念出来）：

| 输入 | 音频时长 |
|---|---|
| 「这首歌我听了十几年…」 | 5.45s |
| `[sighs]` + 同句 | 6.65s（多一口气） |
| `[happy]` + 同句 | 5.06s（更快、更轻） |
| `[laughs]` + 同句 | 5.66s |

**3.0 中文音色实测（官方 9 个，本 key 全部可用）**：

| 音色 | voice_id | 中位基频 | 时长 | 适合 |
|---|---|---|---|---|
| 悠悠君子 | `multi_male_youyoujunzi_v3_uranus_bigtts` | **100 Hz** | 7.7s | 深夜男声（默认） |
| 云舟 | `multi_male_m191_v3_uranus_bigtts` | 117 Hz | 7.1s | 男声备选，亮一点 |
| 小天 | `multi_male_taocheng_v3_uranus_bigtts` | 129 Hz | 5.9s | 年轻，语速快 |
| 阳光青年 | `multi_male_yangguangqingnian_v3_uranus_bigtts` | 180 Hz | 5.7s | 轻快 |
| 团子 / 温柔小雅 / 知性女声 / 心灵鸡汤 | `multi_female_*_v3_uranus_bigtts` | 200–235 Hz | 6.6–9.1s | 女声各档 |
| 安逸川妹 | `multi_female_sichuandialectfemalevoicedb_3_v3_uranus_bigtts` | 235 Hz | 7.3s | 四川话 |

坑：**2.0 的音色 ID（`zh_female_xiaohe_uranus_bigtts` 这类）打 3.0 接口会 403**
（`resource ID is mismatched with speaker related resource`），必须用 3.0 的 `multi_*_v3_uranus_bigtts`。

## 情感标签怎么接的（`emotion_tags`）

不是随机撒标签，而是一条有节制的产线：

1. **只在长口播里用**（`kind == "long"`），串场和整点台呼不加——短句加标签反而做作。
2. **至少隔两首**（`_last_tag_index` 记账），避免每段都叹气。
3. **只认白名单**：`happy sad sighs laughs curious calm gentle serious tired thoughtful whispering surprised excited`；
   其他标签一律删掉（实测未知标签会被服务端静默忽略，但删掉更可控）。
4. **只认句首**：夹在句子中间的标签会被剥掉，模型被要求把标签放在整段最开头。
5. **不支持的引擎自动剥离**：`BaseEngine.supports_tags=False`，切到 Edge/Kokoro 时 `strip_tags()` 先清一遍，
   否则 Edge 会把 `[sighs]` 念成英文。

关闭开关：`[radio] emotion_tags = false`。

## 怎么用 bench

```bash
# 默认跑 kokoro + sapi + edge（不花钱）
python -m aidj bench-tts --blind

# 指定引擎（需要先在 config.toml 填对应 [tts.xxx] 凭据）
python -m aidj bench-tts --engines volc,minimax,kokoro,edge --blind --text "自定义测试句"
```

产物在 `out/tts_bench/`：`sample_XX.wav`（乱序，先盲听）+ `mapping.json`（对答案）+ `results.json`（延迟/RTF/字数）。

## 为什么这事的瓶颈不是"能不能跑"，是"谁来念"

`aidj/tts.py` 和 `tts_providers.py` 里所有引擎都实现同一个 `synth(text) -> np.float32`，
换引擎改 `config.toml` 一行 `tts.engine = "volc"` 即可，混音、ducking、预生成都不用动。

## Intel NPU 能不能跑

机器上确实有 NPU：`Intel(R) AI Boost`，PCI `VEN_8086&DEV_AD1D`（Arrow Lake 的 13 TOPS 级）。
装上 OpenVINO 2026.5 后实测：

```
可用设备: ['CPU', 'GPU', 'NPU']
  CPU: Intel(R) Core(TM) Ultra 7 265KF
  GPU: NVIDIA GeForce RTX 5080 (dGPU)     ← OpenVINO 能直接用 N 卡
  NPU: Intel(R) AI Boost
```

**小算子（1×512 @ 512×512 matmul，调度开销主导）**

| 设备 | 延迟 |
|---|---|
| CPU | 0.026 ms |
| GPU | 0.112 ms |
| NPU | 0.344 ms |

**大一点（256×2048 @ 2048×2048，2.15 GFLOP，算力主导）**

| 设备 | 吞吐 |
|---|---|
| NPU | 709 GFLOP/s |
| CPU | 562 GFLOP/s |
| GPU | 338 GFLOP/s ← 这个尺寸喂不饱 5080 |

所以 NPU 不是摆设，算力真实存在。但**拿它跑 TTS 这条路是断的**，原因有三个：

1. **模型转不过去**。把 Kokoro 的 ONNX 直接喂给 OpenVINO：
   ```
   FrontEnd API failed with OpConversionFailure:
   SequenceAt: 'position' input must be a scalar
   SplitToSequence: Cannot get length of dynamic dimension
   ```
   连 IR 都生成不了，更谈不上编译到 NPU。
2. **TTS 的算子是"多而小"**。上面那张表已经说明：小算子 NPU 比 CPU 慢 13 倍，
   而自回归声学模型恰恰是一堆小算子串起来的。
3. **主流中文 TTS（CosyVoice / IndexTTS2 / GPT-SoVITS）是 PyTorch + CUDA**，
   要上 NPU 得先过 OpenVINO 转换 + 静态化 shape，工作量远大于收益。

合理分工：NPU 留给 VAD、降噪、Whisper 这种常驻小模型（省电、不占 GPU），
TTS 用 Edge（免费云）或 5080 跑本地大模型。
