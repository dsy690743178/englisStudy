# Workers · 微服务目录

> **本目录目前只有 dict-proxy 一个服务**（已部署并接入前端，见 `dict-proxy/README.md`）；其余仍是规划文档。/ `dict-proxy` is deployed and wired into the app; everything else here is documentation only.

## 为什么几乎还是空的

**中文**：应用本身是 `index.html` 一个文件，跑在 GitHub Pages 上，离线可用。Worker 是**可选增强**，不是必需品。dict-proxy 已经部署并绑定自定义域名（`dict.englisstudy.us.ci`），但它只服务内置库之外的查词，题库词仍然零请求。其余服务继续遵循「等真实需求出现再落第一行代码」。

The app is a single `index.html` served by GitHub Pages and it works offline. A worker is an **optional enhancement**, not a requirement. dict-proxy is deployed on a custom domain (`dict.englisstudy.us.ci`), but it only serves lookups the built-in library cannot answer; bank words still cost no request. Every other service waits for its first real need.

**触发条件**：当且仅当出现「本来就必须联网、且在浏览器里直接调第三方已经明显不够用」的功能时，才写下一个 Worker。词典查询曾是最接近的一条，但内置释义库（见 dict-proxy 一节）已把题库词的查询变成零请求，Worker 降级为可选。

## 目标架构

```
用户浏览器 / Browser
   │
   ├─ GitHub Pages (静态 / static)      ← index.html，全部学习功能，永远可离线
   │
   └─ Cloudflare Workers (本目录 / this directory)
        ├─ dict-proxy      词典 API 代理 + TTS 兜底：缓存、限流、规避 CORS   ← 已部署 dict.englisstudy.us.ci；仅服务内置库之外的词与朗读兜底
        ├─ question-gen    动态出题（远期，属 Route D）
        └─ progress-sync   跨设备进度同步（远期）
```

## 边界：什么进 Worker，什么永远不进

**中文**：这条线是硬的，任何 Worker 都不得越界。

| 内容 / Content | 归属 / Lives in | 原因 / Why |
|---|---|---|
| 判分逻辑 `normalizeAnswer()` / `isAnswerCorrect()` | 前端 `index.html` | 必须离线可用；判分不能依赖网络 |
| 题库 DSL（`EMOJI_DSL` / `SPELL_DSL` / `SENTENCE_DSL`） | 前端，构建期内联 | 运行时永不请求题库 |
| 存档 `els_state`（年龄、错题、语言） | 用户设备 localStorage | 学习进度留在本机，Worker 不得接管 |
| 查词缓存 `els_def_cache` | 用户设备 localStorage | 释义是可选装饰，不是进度 |
| 词典查询、TTS、限流、缓存、清洗 | Worker | 本来就要联网 |
| 未来的动态出题、进度同步 | Worker | 本来就要联网 |

**不可越界的三条** / Three non-negotiables:

1. **前端永远可离线运行。** 任何一个 Worker 挂掉、被墙、被限流，学习功能都不能受影响，只能少一块装饰（比如没有释义卡片、图片退回 emoji）。
2. **Worker 失败必须静默降级。** 不弹错误、不阻塞做题、不重试到把第三方打死。现有 `els_def_cache` 的「失败即不显示」就是范本。
3. **不让应用变重。** 单文件、零依赖、无构建步骤这三条对 `index.html` 始终成立。Worker 是另一个部署单元，不改变前端形态。

## 免费额度（Cloudflare Workers Free）

以官网为准，数字会变：<https://developers.cloudflare.com/workers/platform/limits/>

| 项目 | 免费额度 | 超额后果 |
|---|---|---|
| Worker 请求 | 100,000 次/天（所有 Worker 合计，UTC 0 点重置） | 报 `Error 1027`，请求失败 |
| CPU 时间 | 10 ms/次（等待 `fetch` / KV 不计入） | 该次请求被终止 |
| 内存 | 128 MB/隔离环境 | 新建隔离环境 |
| 单次调用的子请求 | 50 个 | 后续 `fetch` 直接抛错 |
| Worker 脚本数 | 100 个 | — |
| Workers Logs | 200,000 条/天，保留 3 天 | — |
| KV 读 | 100,000 次/天 | — |
| KV 写 | 1,000 次/天 | **最紧的一条** |
| KV 同键写入 | 1 次/秒 | — |
| KV 存储 | 1 GB/账号 | — |

**关键约束**：KV 每天只有 1,000 次写，而请求预算是 10 万次。**任何「每次访问写一次 KV」的设计（计数器、会话、限流键）都会在 1% 的用量处把写额度耗尽。** 缓存必须读多写少：只有缓存未命中时才写，且写入应能容忍丢失。静态资源请求不计入额度——这也说明为什么应用本身不该挪到 Worker 上托管。

对照用量：应用每天活跃用户即使上千人，每人触发的查词也远低于 10 万次请求/天。免费额度在这个规模下是够用的，**前提是不滥用写操作**。

## 规划中的服务

### dict-proxy（已部署并接入 / deployed and wired in）

- **现状**：2026-12 起释义改为「内置库优先」——`tools/build/build_dict.py` 在构建期把题库全部可查词（1,612 个）与前 1.2 万高频词合并（去重后 12,104 词，全部带中文释义）从 ECDICT 提取并冻结进 `index.html`，这些词查词零请求、离线可用。内置库未收录的词走本 Worker（自定义域名 `dict.englisstudy.us.ci`，国内直连可用），上游仍是 Free Dictionary API。Worker 同时提供 `/tts/`：浏览器语音合成失败或不可用时，前端用它播放单词/答案音频，上游依次尝试 Google TTS 与有道 TTS，失败静默降级。
- **为什么需要它**：`*.workers.dev` 在境内被墙，浏览器直连上游也不稳；一个 KV 缓存代理解决可达性、重复请求与限流。
- **做法**：`dict-proxy/worker.js` —— KV 缓存已查过的词（读多写少，只在未命中时写），已知 miss（404）同样缓存，429 透传不缓存，上游故障返回 502。前端 `index.html` 的 `DEF_API` 指向 Worker 根路径，每个请求带 `AbortController`，超过 `DEF_TIMEOUT_MS`（1.5 秒）即放弃。
- **明确不做**：不缓存进用户的 `els_state`，不改判分，不存个人信息。
- **失败降级**：超时、被拦或任何失败都静默回落到内置库——不弹窗、不报错、不阻塞界面，其他一切照旧。
- **前置条件**：第三方 API 的服务条款允许代理与缓存（接入前必须先核实）。

### question-gen（远期 / far future）

- **触发条件**：Route D 真正启动时。在那之前不做任何设计承诺。
- **不变的底线**：出题结果必须是纯数据，前端照常走 `isAnswerCorrect()` 判分；Worker 不参与判分。

### progress-sync（远期 / far future）

- **触发条件**：用户明确提出跨设备同步需求时。
- **不变的底线**：本地 `els_state` 仍是主副本，云端只是副本；同步失败不得影响学习。

## 目录规划

```
workers/
  README.md            ← 本文件
  dict-proxy/          ← 已建，代码就绪未部署
    worker.js
    wrangler.toml
    README.md
  ...                  ← 其余服务等真实需求
```

每个服务一个目录、一个入口文件、一份配置。不引入构建步骤，不引入共享的公共库——服务之间没有耦合，任何一个都可以单独删掉而不影响其他。

## 接入 Worker 时的改动范围

写第一个 Worker 时，`index.html` 的改动应被限制在**一个常量**（查词的 base URL）和**一处错误分支**。如果为了接 Worker 需要动判分、题库、存档或启动顺序，说明边界划错了，停下来重新设计。

---

*本文档属于项目文档，不是应用的一部分。`netlify.toml` 仅把 `/tools/*` 重写到 `/`；`workers/` 与 `readme.md` 一样随仓库发布。*
