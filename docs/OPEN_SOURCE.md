# 开源发布计划 · AIDJ

> 目标：一个陌生人 clone 下来，10 分钟内能听到声音；一个开发者 30 分钟内能跑起来改代码。

---

## 1. 定位与命名

- 仓库名：`aidj`（够短，能搜到；README 第一行解释是什么）
- 一句话：**Local music library + two AI hosts = your own radio station.**
- 中文副标题：用你硬盘里的歌，做一个真的在说话的电台。
- 许可证：**MIT**（最大化被使用；这个项目靠"豆包/网关的 key"赚钱轮不到我们，开放更划算）

## 2. 仓库结构

```
aidj/
├─ aidj/                    Python 引擎（现在的代码，原样保留）
│  ├─ engine.py  mixer.py  llm.py  dialogue.py  tts*.py
│  ├─ letters.py library.py config.py cli.py
├─ apps/desktop/            Tauri 2 + React 前端
│  ├─ src/                  React + TS + Tailwind + Framer Motion
│  ├─ src-tauri/            Rust 外壳 + sidecar 启动逻辑
│  └─ package.json
├─ docs/
│  ├─ PRD.md  DESIGN.md  PRODUCT_PLAN.md  TTS.md  ANALYSIS.md
│  └─ ui/prototype.html     可直接打开的 HTML 原型
├─ scripts/                 调试与探测脚本（bench_models / npu_bench / volc_voice_menu …）
├─ config.toml              默认配置（不含任何 key）
├─ secrets.example.toml     模板：LLM / TTS key 填这里
├─ requirements.txt
├─ LICENSE  README.md  CONTRIBUTING.md
```

**为什么不把 Python 塞进 `src-tauri/`**：引擎要能被 CLI 单独使用（`python -m aidj play`），
这是一条重要的降级路径——GUI 崩了用户还能用命令行。

## 3. 密钥与隐私（发布前必须过）

| 事项 | 状态 |
|---|---|
| key 只存在 `secrets.toml`（`config.py` 启动时覆盖到配置上） | ✅ 已改 |
| `secrets.toml` 在 `.gitignore` 里 | ✅ |
| 仓库里只保留 `secrets.example.toml` | ✅ |
| `letters.jsonl`（个人来信）、`out/`、`models/` 不入库 | ✅ |
| README 里明确写：曲库和来信不出本机，只有歌名/歌手/时间来文会发给 LLM | 待写 |

**发布前自查**：`git log -p | grep -iE "sk-|api_key = \"[^\"]"` 必须为空。

## 4. CI（GitHub Actions）

```yaml
# .github/workflows/ci.yml
jobs:
  py:        # ubuntu-latest: pip install -r requirements.txt && ruff check && pytest
  web:       # windows-latest: npm ci && npm run typecheck && npm run build
  tauri:     # windows-latest: tauri build（只在 tag 上跑，产物上传 Release）
```

- **lint**：`ruff`（Python）+ `eslint/prettier`（前端）
- **test**：引擎侧只测纯函数（`sanitize` / `find_requested` / `_safe_cut` / `_normalize`），不测音频
- **release**：打 tag `v0.2.0` → `tauri-action` 自动构建 `.msi` + `.exe`，附到 Release

## 5. 打包与更新

- PyInstaller 把 `aidj` 打成 `aidj-engine.exe`（onedir，去掉 torch），放 `src-tauri/binaries/aidj-engine-<target-triple>.exe`
- Tauri 用 **sidecar** 拉起它，通过 **本地 WebSocket（127.0.0.1 随机端口 + token）** 通信
  - 不用 stdout：日志会污染；不用 HTTP REST：事件推送要双向
- 自动更新：`tauri-plugin-updater` + GitHub Releases 的 latest.json（公钥在仓库，私钥只在你本机）

## 6. 社区

| 文件 | 内容 |
|---|---|
| `README.md` | 30 秒看懂：一张截图 + 三条命令 + 一句"为什么要做这个" |
| `CONTRIBUTING.md` | 开发环境（Python 3.11+/Node 20+/Rust 1.77+）、跑测试、提交信息格式 |
| `.github/ISSUE_TEMPLATE/` | bug / feature 两个模板；bug 模板要求贴 `out/logs/` 最近 200 行 |
| `docs/` | 不写 wiki，全放仓库，PR 可评审 |

**贡献点设计**（让新人第一天就能提 PR）：
- 新增 TTS 供应商（`aidj/tts_providers.py` 里按 `BaseEngine` 加一个类）
- 新增主持人音色预设（一个 toml 片段）
- 新增来信模板 / 节目单模板
- 文档翻译（英文 README）

## 7. 首次发布 checklist

- [ ] `secrets.toml` 不在仓库里，`secrets.example.toml` 在
- [ ] README 有截图/GIF（录 15 秒：切歌 + 两个主持人斗嘴）
- [ ] `python -m aidj scan --dir 示例目录` 能跑（给一个 3 首示例音频，或用 CC0 曲目）
- [ ] LICENSE / CONTRIBUTING / CI 齐全
- [ ] Release 附 Windows 安装包，写明"需要自己的 LLM/TTS key"
- [ ] 明确声明：**不提供、不内置任何受版权保护的音乐**；豆包 key 自备
- [ ] 在 README 顶部写清降级路径：没有 key 也能用本地 Kokoro 跑

## 8. 版本节奏

| 版本 | 内容 | 对外说法 |
|---|---|---|
| v0.1 | 现在的 CLI | 内部 |
| v0.2 | 桌面版 MVP（R1–R12） | 第一次公开发布 |
| v0.3 | 录音导出 + QuickCart | "能录一段节目发给朋友" |
| v0.4 | 节目单 + 手机点歌 | "它开始像一个台了" |

## 9. 风险

| 风险 | 对策 |
|---|---|
| 有人 fork 后把 key 写进代码再公开 | README 醒目标注；CI 加 secret 扫描（gitleaks） |
| 豆包 API 变更导致大范围不可用 | 供应商抽象层 + Edge/Kokoro 兜底；README 写清降级链 |
| 安装包太大（Python 运行时） | 首版接受 120MB；后续可考虑把引擎用 Rust 重写关键路径（P2，不承诺） |
| 版权争议 | 不内置音乐，不抓流媒体，只在 README 强调"用你自己的文件" |
