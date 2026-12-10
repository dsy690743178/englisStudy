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

### Phase 1 — 清理 + 重新定位 + 架构文档（含需求 1、4）
| # | 动作 | 文件 |
|---|------|------|
| 1.1 | 废弃脚本标注 `DEPRECATED` 注释（E2 sprite 已回退） | `tools/build/pictures.py`、`tools/build/inject_sprite.py` |
| 1.2 | `restore_iconify.py` 标注为「历史回退工具」 | `tools/build/restore_iconify.py` |
| 1.3 | readme.md 全量重写：**中英双语**结构 | `readme.md` |
| 1.4 | 新增「技术架构」章节（GitHub Pages + Workers 图 + 原则） | `readme.md` |
| 1.5 | 修正「Pictures」章节：AI sprite → Iconify 运行时模式 | `readme.md` |
| 1.6 | 新增「数据来源与许可」章节 | `readme.md` |
| 1.7 | 新增「支持这个项目 / Donate」章节（占位） | `readme.md` |
| 1.8 | 顶部加中文项目简介（GitHub 首页第一屏可见） | `readme.md` |
| 1.9 | 同步架构与清理结论 | `agents.md` |

### Phase 2 — 出处 + 打赏链接（需求 2、3）
| # | 动作 | 文件 |
|---|------|------|
| 2.1 | footer 数据来源行：Wiktionary (CC BY-SA 3.0) · Tatoeba (CC BY 2.0 FR) · Fluent Emoji (MIT via Iconify) | `index.html` L915 |
| 2.2 | footer 打赏行：爱发电（中国大陆）+ Ko-fi（国际），占位 URL，`target="_blank" rel="noopener noreferrer"` | `index.html` L915 |
| 2.3 | 打赏按钮样式：低调小字链接，不干扰学习界面 | `index.html` CSS |
| 2.4 | 等用户注册后替换真实链接 | 用户提供 |

### Phase 3 — 双语 UI（需求 5）
**范围**：
| 内容 | 双语？ |
|------|--------|
| 工具栏按钮、对话框、反馈语、结果页、证书、首页文案、footer | ✅ 翻译 |
| 学习内容：英文题面、中文提示数据、例句、词典释义 | ❌ 保持原样（学习本体） |

**状态**：`state.lang` 新字段
- `"bilingual"`（默认，浏览器 `zh-*` 时自动选中）→ 界面中英双语
- `"en"`（高阶模式）→ 全英文界面，与当前一致

**实现**：
- `UI.en` / `UI.zh` 两张 ~80 键的翻译表
- `t(key)` 读当前语言；`en` 模式直接用英文
- header 主题按钮旁加 `中/EN` 切换按钮
- `loadState()` 校验 `lang`（非法值回退 `bilingual`），`save()` 持久化
- 向后兼容：旧存档无 `lang` → 按浏览器语言推断

**渲染方式（待确认）**：
- 方案 A：短标签并排（`学习 Study`…实为 `学习`+`Study` 同排），长文案两行（中文上、英文小字下）
- 方案 B：双语模式只显示中文界面；英文模式只显示英文（更简洁，「双语」指界面中文 + 学习内容英文）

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

## 风险控制
- 每阶段只动一个关注点，可独立回退
- 双语改造不触碰题库 DSL 与判分逻辑
- footer/readme 改动零逻辑风险
- `state.lang` 走 `loadState()` 校验，坏存档不会破坏启动