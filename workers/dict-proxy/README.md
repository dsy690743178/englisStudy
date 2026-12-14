# dict-proxy · 可选词典缓存代理

> **已部署并接入前端。** 内置释义库覆盖题库 1,612 个可查词与前 1.2 万高频词的合并集合（去重后 12,104 词，全部带中文释义）；这个 Worker 只服务库外词与浏览器朗读兜底，走自定义域名 `https://dict.englisstudy.us.ci/`，国内直连可用。

Deployed and wired into the app. The built-in library still answers every bank word offline; this worker only serves words the library does not know and the browser speech fallback, through the custom domain `https://dict.englisstudy.us.ci/`, reachable from mainland China.

## TTS 兜底

`/tts/<text>` 代理浏览器朗读兜底：主站和查词页在 `speechSynthesis` 不可用或朗读失败时，用 `Audio` 播放这里的音频。Worker 依次尝试 Google TTS 与有道 TTS，只返回真实音频；上游失败返回 502，前端静默降级。该路由不写 KV，音频响应带 7 天边缘缓存。

## 它解决什么

浏览器直连 Free Dictionary API（`api.dictionaryapi.dev`）有三个问题，Worker 都能修：

1. **CORS / 可达性不稳** —— 部分网络下浏览器直连失败，Worker 侧转发更稳；
2. **重复请求** —— 同一个词每个学习者各查一次；KV 缓存后全站只查一次；
3. **上游限流** —— 上游 429 时透传不缓存，该词之后还能重试。

设计约束见 `../README.md`：**读多写少**（KV 免费额度每天只有 1,000 次写，只在未命中时写）、**已知 miss 也缓存**（404 同样只付一次上游请求）、**失败静默**（Worker 挂了前端就不显示释义卡，其他一切照旧）。

## 文件

```
dict-proxy/
  worker.js       ← 全部逻辑，一个文件，无框架、无构建
  wrangler.toml   ← Worker 名称与 KV 绑定
  README.md       ← 本文件
```

## 部署步骤

前置：一个 Cloudflare 账号（免费套餐即可），本机有 Node.js。

```bash
npm install -g wrangler        # 或全程用 npx wrangler 代替
wrangler login                 # 浏览器里完成授权

# 创建 KV 命名空间，把输出的 id 填进 wrangler.toml
wrangler kv namespace create DEFINITIONS

wrangler deploy
```

本地先试：`wrangler dev`，然后 `curl http://localhost:8787/shoe`，应返回 Free Dictionary API 的 JSON（或缓存后的同一份）。

## 中国大陆网络注意事项

`*.workers.dev` 域名在境内**长期被墙**（`dict-proxy.dsyenglishstudy.workers.dev` 直连超时）。要让境内用户真正用上这个代理，必须绑定自定义域名——本服务已绑定 `dict.englisstudy.us.ci`，实测国内直连正常返回 JSON。

1. 把自己的域名托管到 Cloudflare（NS 切换）；
2. 在 Cloudflare 控制台给该 Worker 添加 Custom Domain；
3. 自定义域名未生效之前，境内请求会失败——前端静默降级为无释义卡，**内置库覆盖的 12,104 个词完全不受影响**。

换句话说：在境内场景下，这个 Worker 永远只是锦上添花；真正的国内通道是构建期内联的内置释义库。

## 前端接入（已接入）

`index.html` 只改一个常量（[index.html](../../index.html)）：

```js
var DEF_API = "https://dict.englisstudy.us.ci/";
```

注意结尾是**根路径**：前端拼请求的方式是 `DEF_API + encodeURIComponent(word)`，而 Worker 把整个路径当作单词，所以不要保留 `/api/v2/entries/en/` 这段路径。缓存与限流行为由 Worker 负责，前端代码零改动。

独立查词页 `lookup.html` 指向同一个根路径（常量名 `API`，超时 3 秒）。两个页面都是先查内置库，未收录的词才请求本 Worker。

## 免费额度（以官方为准）

| 项目 | 免费额度 | 本服务用量 |
|---|---|---|
| Worker 请求 | 100,000 次/天 | 每次库外查词 1 次 |
| KV 读 | 100,000 次/天 | 每次查词 1 次 |
| KV 写 | 1,000 次/天 | 仅未命中时 1 次 |
| KV 存储 | 1 GB/账号 | 每词约 1-2 KB，7 天 TTL |

库外词很少（当前题库为零），实际用量远低于额度。

## 边界

- 不碰判分、题库、`els_state`——Worker 只返回释义数据；
- 不缓存 429 与上游故障——只有 settled 答案（200 / 404）进 KV；
- 不存任何个人信息——键只有 `w:<单词>`；
- 服务条款：接入前核实 Free Dictionary API 允许代理与缓存。
