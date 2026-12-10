# Route F — 项目加固与双语化（执行计划）

## 目标架构（长期）
```
用户浏览器
   │
   ├─ GitHub Pages (静态)          ← index.html 单文件，当前离线可用
   │
   └─ Cloudflare Workers (微服务)  ← 后续按需增加，免费额度
        ├─ dict-proxy     词典 API 代理（解决 CORS / 限流 / 缓存）
        ├─ question-gen   动态出题（未来 Route D）
        └─ progress-sync  跨设备同步（未来）
```
- 现状：只有 GitHub Pages，Works 暂不写生产代码。
- 原则：前端始终可离线运行；任何 Worker 都是可选增强，失败即降级。

## 五个需求 → 四个阶段

### Phase 1 — 清理 + 重新定位 + 架构文档（含需求 1、4）✅ 已完成

| # | 动作 | 文件 | 状态 |
|---|------|------|------|
| 1.1 | 废弃脚本标注 `DEPRECATED` 注释（E2 sprite 已回退） | `tools/build/pictures.py`、`tools/build/inject_sprite.py` | ✅ |
| 1.2 | `restore_iconify.py` 标注为「历史回退工具」 | `tools/build/restore_iconify.py` | ✅ |
| 1.3 | readme.md 全量重写：**中英双语**结构 | `readme.md` | ✅ |
| 1.4 | 新增「技术架构」章节（GitHub Pages + Workers 图 + 原则） | `readme.md` | ✅ |
| 1.5 | 修正「Pictures」章节：AI sprite → Iconify 运行时模式 | `readme.md` | ✅ |
| 1.6 | 新增「数据来源与许可」章节 | `readme.md` | ✅ |
| 1.7 | 新增「支持这个项目 / Donate」章节（占位） | `readme.md` | ✅ |
| 1.8 | 顶部加中文项目简介（GitHub 首页第一屏可见） | `readme.md` | ✅ |
| 1.9 | 同步架构与清理结论 | `agents.md` | ✅ |

commit `78f2da5`（与 Phase 2 合并提交）。

### Phase 2 — 出处 + 打赏（需求 2、3）✅ 已完成

| # | 动作 | 文件 | 状态 |
|---|------|------|------|
| 2.1 | footer 数据来源行：Wiktionary (CC BY-SA 3.0) · Tatoeba (CC BY 2.0 FR) · Fluent Emoji (MIT via Iconify) | `index.html` | ✅ |
| 2.2 | footer 打赏入口 | `index.html` | ✅ |
| 2.3 | 打赏按钮样式：低调小字链接，不干扰学习界面 | `index.html` CSS | ✅ |
| 2.4 | 打赏方式：微信支付二维码弹窗 | `index.html`、`readme.md` | ✅ |

commit `78f2da5`（2.1–2.3）与后续（2.4）。

**2.4 的实际形态**：不做外链，改为点击页脚「支持这个项目」弹出微信支付收款二维码。二维码裁掉微信分享模板的绿色横幅，只留白色卡片（560x564 WebP，~22 KB base64），与封面图一样内联在 `SUPPORT_SRC` 中，保持单文件、零额外请求。弹窗 `#supportOverlay` 复用 `#confirmOverlay` 的焦点陷阱、`inert` 背景与 Escape/背景点击关闭。原计划的爱发电（中国大陆）与 Ko-fi（国际）链接保留为后续项——注册后再补，届时与二维码并列。

### Phase 3 — 双语 UI（需求 5）✅ 已完成

**范围**：
| 内容 | 双语？ |
|------|--------|
| 工具栏按钮、对话框、反馈语、结果页、证书、首页文案、footer | ✅ 翻译 |
| 学习内容：英文题面、中文提示数据、例句、词典释义 | ❌ 保持原样（学习本体） |

**状态**：`state.lang` 新字段，三种取值（实际落地比计划多一个 `zh`）
- `"bilingual"`（默认；旧存档无 `lang` 时按浏览器语言推断，`zh-*` 走这个）→ 短标签中英同排、长文案中文
- `"en"`（高阶模式）→ 全英文界面
- `"zh"` → 全中文界面

**实现（已落地）**：
- 一张 `UI` 表存 `[en, zh]` 键值对（不是计划里写的两张表），`t(key, ...args)` 读 `state.lang`
- 三种模式：`bilingual`（默认）/ `en`（高阶模式）/ `zh`，header 按钮循环 `en → bilingual → zh`
- `loadState()` 校验 `lang`（非法值回退 `bilingual`），`save()` 持久化
- 向后兼容：旧存档无 `lang` → 按浏览器语言推断

**渲染方式（已定：方案 A 的变体）**：
- 短标签（英文 < 25 字符）同排：`学习 Study`
- 长文案只显示中文（不是计划里写的中英两行）——双语模式下的长句两行会撑破卡片，只留中文更稳
- `en` 模式全英文，`zh` 模式全中文

commit `ab06e06`（基础设施 + header/home/footer）与 `9e00d1c`（全部屏幕）。

### Phase 4 — Workers 骨架（需求 1 的落地）✅ 已完成

| # | 动作 | 状态 |
|---|------|------|
| 4.1 | 新建 `workers/README.md`（中文说明未来服务边界与免费额度） | ✅ |
| 4.2 | 不创建生产代码，等第一个真实需求（建议 dict-proxy） | ✅ |

交付物只有 `workers/README.md` 一个文件：目标架构图、边界表（判分/题库/存档永不进 Worker）、Cloudflare Workers 免费额度与「KV 每天 1,000 次写」这条最紧约束、三个规划服务的触发条件与不变底线、以及接第一个 Worker 时的改动范围验收标准。`index.html` 未动。

## 执行顺序与验证
1. Phase 1 → 跑 QA（162 绿）
2. Phase 2 → 浏览器目检 footer
3. Phase 3 → QA 绿 + 浏览器验证中英切换、旧存档兼容
4. Phase 4 → 仅文档
5. 每阶段结束单独 commit；最后统一 push 并确认 Pages 200

**进度**：Phase 1–4 全部完成。剩余待办：补爱发电 / Ko-fi 两个真实链接（等注册，与二维码并列）、push 后确认 Pages 返回 200。

## 风险控制
- 每阶段只动一个关注点，可独立回退
- 双语改造不触碰题库 DSL 与判分逻辑
- footer/readme 改动零逻辑风险
- `state.lang` 走 `loadState()` 校验，坏存档不会破坏启动