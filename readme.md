# English Life Simulator · 英语人生模拟器

**中文简介**：一个单文件的英语学习游戏。从 1 岁的看图识词开始，自由练习，通过「全对挑战」逐级长大，18 个阶段从"First Words"一路走到"Graduate"。题库共 3,191 题，全部内嵌在一个 HTML 文件里，离线可用，无需安装。

A single-file English learning game: start at age 1 with picture words, practise at your own pace, and grow one stage at a time by passing a Challenge with a perfect score. Eighteen stages run from "First Words" to "Graduate".

- 在线试玩 / Live demo: <https://dsy690743178.github.io/englisStudy/>
- 单文件、零依赖、离线可用 / One file, no dependencies, works offline
- 题库 3,191 题 / 3,191 questions · 255 项自动化测试 / 255 automated checks

## 技术架构 / Architecture

**中文**：前端是一个静态 `index.html`，部署在 GitHub Pages 上，免费且无需服务器。后续的联网增强（词典代理、动态出题、进度同步等）将以 Cloudflare Workers 微服务的形式按需加入——每个服务一个文件，免费额度内运行。核心原则：前端永远可以离线运行，任何微服务都只是可选增强，失败即自动降级。

The front end is one static `index.html` served by GitHub Pages - free, no server to run. Online enhancements (dictionary proxy, dynamic question generation, progress sync) will be added as Cloudflare Workers microservices, one file per service, inside the free tier. The core rule: the app must always work offline; every worker is an optional enhancement that degrades silently when unavailable.

```
用户浏览器 / Browser
   │
   ├─ GitHub Pages (静态 / static)      ← index.html，当前全部功能
   │
   └─ Cloudflare Workers (规划中 / planned)
        ├─ dict-proxy      词典 API 代理：缓存、限流、规避 CORS
        ├─ question-gen    动态出题（未来）
        └─ progress-sync   跨设备进度同步（未来）
```

## 玩法 / Ways to play

**中文**：「学习」模式不限次数，题目来自当前阶段，答错会进入错题本；「挑战」是升级考试，必须全对才能长大一岁。

- **Study words / 学习** - unlimited practice drawn from your current stage. Nothing here changes your age, and a wrong answer lands in your review list. Within the current session, a missed question is queued for an immediate retry and returns before new random questions; the screen shows the session's unique wrong-question count, pending review count and mastery percentage. Saved future review dates are not forced into Study.
- **Challenge / 挑战** - the graded paper, started from the primary button on the home screen. Finish it without a single mistake to move up one age. The result page adds an in-memory error analysis: accuracy by question type, close versus unfamiliar mistakes, spelling / missing / extra / look-alike / word-order categories, word-level differences, and one-click practice for each category. It never changes the save or the perfect-run rule.
- **Study / 学习** - the home screen also has a secondary Study button above Challenge, both in one column with right arrows. Review, Lookup, Home, Backup & restore and Reset live in the top-right Menu; Study and Challenge are available both at home and in the Menu.

The home screen also shows a quiet review hint when mistakes exist; it opens the Menu, where the Review entry shows the active count. There are no duplicate Challenge buttons or Challenge-ready reminders.

主题与朗读：自动/浅色/深色主题在首帧渲染前生效，无闪烁；浏览器语音合成可用时朗读单词与答案，失败或不可用时由自建 Worker 的 `/tts/` 接口兜底播放音频；仍失败则静默运行。

Themes: Auto / Light / Dark, applied before the first paint. Words and answers use browser speech synthesis when available; otherwise the app falls back to the Worker's `/tts/` audio endpoint, and stays silent if that also fails.

## 挑战规则 / Challenge rules

### 试卷长度 / Paper length

| 阶段 / Stage | 题数 / Questions | 当期 / Current | 复习 / Review |
|---|---|---|---|
| 1 | 20 | 20 | 0 |
| 2-5 | 20 | 16 | 4 |
| 6-12 | 15 | 12 | 3 |
| 13-18 | 10 | 8 | 2 |

- 一张试卷不会出现重复题目；当期题池不足时，缺口自动变成复习题。
- 复习位优先放错题本里**到期**的题：等待最久的先考，刚答错、还没到复习时间的题不占复习位；不够才从低龄题池补足。
- 挑战没有时间表：毕业前随时可以开始，失败可以立即重考。

- A paper never contains the same question twice; if a stage's pool is too small, the gap becomes extra review questions.
- Review slots are filled from the **due** mistakes first - the longest-waiting question comes first, and a question you just missed (not yet due) never takes a slot; only a shortfall is topped up from younger stages.
- The Challenge has no schedule: it stays open until you graduate, and a failed paper can be retried immediately.

### 通过标准 / Passing

**中文**：必须全对（20/20、15/15 或 10/10）才能升级。没有部分得分，也不记录"已考过"，答错的题照常进入错题本。18 岁全对即毕业，解锁可填写姓名、保存图片和分享的毕业证书。

A pass is a perfect run: your score must equal the paper length. Anything less leaves your age where it is - no partial credit, retry straight away - but the missed questions still update your review list. A perfect paper at age 18 graduates you and unlocks the certificate, which can be saved as an image or shared.

### 为什么试卷越来越短 / Why papers get shorter

**中文**：一题答错即失败，长试卷在高难度阶段会变成耐力与运气的考验。随难度缩短试卷，把标准锚定在"你是否全都会"。

Because one mistake ends the run, a long paper at a hard stage turns the test into endurance and luck. Shortening the paper keeps the bar at "do you know all of this?".

### 判分规则 / Answer checking

**中文**：输入会经过一条宽容的归一化路径——转小写、统一弯引号、展开缩写（`it's` = `it is`）、去标点、忽略独立的 a/an/the、合并空格——再与标准答案及所有可接受变体比较，所以 `Hi` 和 `Hello` 都算对。

Typed answers go through one forgiving path: lowercase, unify curly apostrophes, expand common contractions, strip punctuation, drop standalone `a` / `an` / `the`, collapse spaces. The result is compared with the stored answer and every accepted alternative, so `Hi` and `Hello` both count.

## 错题本 / Results and the review list

**中文**：结果页显示本次试卷的得分与逐题回顾。答错的题进入首页的错题本，按等待时间排序，每行显示到期标签（该复习了 / 明天 / N 天后）。答对一次销一账，并按剩余错误次数安排下次复习——剩得越少等得越久（还剩 4-5 次错 1 天后回来，剩 3 次 2 天，剩 2 次 4 天，剩 1 次 7 天），归零即移除。错题本有两个练习按钮：「练习到期的 N 题」只练到期的，「全部练习 M 题」整组重练；挑战试卷里的复习位也只放到期的题。每道错题保存完整题目快照，即使后来题库更新也依然可以复习。

The result screen shows the score and a question-by-question review. Mistakes feed the home-screen review list, ordered by how long they have been waiting and tagged with a due label (due now / tomorrow / in N days). A right answer removes one count and schedules the next review by what the count becomes - the closer to mastery, the longer the wait (4-5 misses left returns in 1 day, 3 in 2 days, 2 in 4 days, 1 in 7 days) - and deletes the entry at zero. The list has two practice buttons: "Practise the due N" for just the due questions and "Practise all M" for the whole list; the Challenge's review slots also only take due questions. Each mistake stores a full question snapshot, so it stays practisable even after the bank changes.

## 题库 / Word bank

| 年龄 / Ages | 题型 / Type | 每级 / Per stage | 小计 / Total |
|---|---|---|---|
| 1-5 | 看图识词 / Emoji match | 50 | 250 |
| 6-12 | 中译英拼写 / Spelling | 300–301 | 2,101 |
| 13-18 | 句子翻译 / Translation | 140 | 840 |
| | | | **3,191** |

看图题固定四选一：答案加三个同阶段干扰项。拼写与翻译题带可接受变体列表；拼写答案可以是短语（如 `half of the day`）。

Emoji questions always offer four options. Spelling and translation questions carry accepted alternatives; a spelling answer may be a short phrase.

### 题库构建 / Building the bank

**中文**：图片阶段由 `build_pictures.py` 从 `curated/pictures.txt` 生成，每级 50 词，每条同时保存 emoji 码点与 Fluent Emoji 图标名，并校验唯一性、四选一结构和图标名称。拼写阶段每级含 20 条手写底稿，翻译阶段每级含 30 条人工审校锚点（`tools/build/curated/`）。句子生成器会过滤中文提示残缺、英文语法错误、习语误译、时间标记冲突和改变语义的接受变体，并检查全库答案碰撞；其余由离线流水线从公开语料生成，结果冻结回 `index.html` 的紧凑 DSL，构建幂等。只需重写句子题时使用 `build_bank.py --sentences-only --inject`，不会改动拼写题库。

The picture stages are generated by `build_pictures.py` from `curated/pictures.txt`: fifty words per age, each with its fallback emoji codepoints and Fluent Emoji icon name, validated for uniqueness, four-option integrity and icon names. Every spelling stage has twenty curated anchors, and every translation stage has thirty audited ones (`tools/build/curated/`). The sentence builder rejects broken Chinese prompts, ungrammatical English, literal translations of idioms, conflicting time markers and meaning-changing alternatives, then checks answers and variants for bank-wide collisions. The rest is generated offline from public sources and frozen into the compact DSL inside `index.html`. The build is idempotent; `build_bank.py --sentences-only --inject` replaces only the sentence bank and leaves spelling untouched.

```
python tools/build/fetch.py                 # 下载语料 / download sources
python tools/build/build_pictures.py --report # 校验看图词库 / validate pictures
python tools/build/build_pictures.py --inject # 写入看图词库 / inject pictures
python tools/build/build_bank.py --report   # 预览 / preview
python tools/build/build_bank.py --inject   # 写入 index.html / inject
```

构建期语料 / Build-time sources:

- **HSK 3.0** - 难度阶梯：词级、词性、读音 / the difficulty ladder
- **CC-CEDICT** - 中文提示的英文释义与义项顺序 / English glosses and sense order
- **WordNet** - 词性与同义关系 / part of speech and synonymy
- **wordfreq** - 词频 / word frequency
- **Tatoeba** - 中英句对，供翻译题使用 / sentence pairs for translation stages

**中文**：一个中文提示对应的英文答案由评分决定（词频、义项距离、词性匹配等），而不是取第一个命中。语料不提交入库，`tools/build/cache/` 已被 git 忽略，`fetch.py` 可随时重新下载。

The English for a Chinese prompt is chosen by a score (frequency, sense distance, part-of-speech match), not by the first hit. Sources are not committed; `tools/build/cache/` is gitignored and `fetch.py` restores it.

## 词典释义 / Word meanings

**中文**：学习模式答对后，应用显示初学者友好的释义卡：中文释义优先，英文释义更简短自然，考试标签、常用搭配和双语例句分层展示，目标词在搭配与例句中高亮；题目本身已有例句时，词典卡不会重复显示第二句。顶部的三条杠按钮展开「主目录 / 查单词」导航，进入独立的查词页 `lookup.html`，可以随时查任意单词、朗读、收藏生词、查看查询历史。释义先查**内置词典库**——构建期从 ECDICT 提取题库全部 1,612 个可查单词，并纳入前 1.2 万高频词（合并题库词后共 12,104 词，全部带中文释义），同时冻结进 `index.html` 与 `lookup.html`，因此这些词零网络请求、离线可用。其中 181 个常用词有人工精简英文释义与精选搭配，11,476 词带英文例句（4,273 条同时有中文翻译）。内置库未收录的词才走自建 dict-proxy 代理（自定义域名 `dict.englisstudy.us.ci`，KV 缓存，上游为 Free Dictionary API）：主站每次请求限时 1.5 秒、查词页 3 秒，超时、被拦截或失败一律静默降级，不弹窗、不报错、不阻塞界面；在线结果没有中文时会明确标注「仅英文释义」。完全可选：仅查单词、本地缓存且限流，绝不影响进度数据。

After a correct answer in Study the app shows a beginner-friendly definition card: Chinese first, a short natural English sense, exam tags, common phrases and an optional bilingual example, with the target word highlighted. If the question already has an example, the dictionary card does not print a second one. The **Lookup** link inside the three-bar page-nav dropdown opens the standalone `lookup.html` page, where any word can be looked up, spoken, saved and revisited from the history. Lookups hit the **built-in library** first - the 1,612 words the bank can look up plus the 12,000 most frequent words (12,104 unique entries after merging with the bank, all with Chinese glosses) were extracted from ECDICT at build time and frozen into both `index.html` and `lookup.html`, so a card costs no request and works offline. The library includes 181 curated short definitions with common phrases, 11,476 English examples, and Chinese translations for 4,273 of those examples. Only words the library does not know fall back to the self-hosted dict-proxy (`dict.englisstudy.us.ci`, KV-cached, upstream [Free Dictionary API](https://dictionaryapi.dev)): every request is abandoned after 1.5 s on the app and 3 s on the lookup page, and a timeout, a block or any failure falls back silently - no alert, no console error, nothing that blocks the page. Online entries without Chinese are clearly marked "English only". This is an extra, never a requirement: only single words are looked up, results are cached in a separate key (`els_def_cache` in the app, `els_lookup_cache` on the lookup page), and a lookup can never change the save.

内置库由 `tools/build/build_dict.py` 生成（数据源 [ECDICT](https://github.com/skywind3000/ECDICT)，MIT 许可），并读取 `curated/simple_definitions.txt`、`curated/collocations.txt` 与 Tatoeba 例句；没有精选内容的词回退到保守清理后的 ECDICT 首义。构建幂等：

The library is generated by `tools/build/build_dict.py` from [ECDICT](https://github.com/skywind3000/ECDICT) (MIT), with short definitions and collocations from `curated/simple_definitions.txt` and `curated/collocations.txt`, plus Tatoeba examples. Entries without curated content fall back to a conservatively cleaned ECDICT first sense. The build is idempotent:

```
python tools/build/fetch.py --with-ecdict      # 下载 ECDICT 语料 / fetch ECDICT
python tools/build/build_dict.py --report      # 预览 / preview
python tools/build/build_dict.py --inject      # 写入 index.html / inject
```

## 图片 / Pictures

**中文**：看图题（1-5 岁）在联网时显示 Microsoft Fluent Emoji 3D 图片，离线时自动回退为系统 emoji。图片只是装饰：emoji 始终保留在 DOM 中作为无障碍名称，判分比较的也是 emoji 本身，所以有没有图片，得分、年龄与错题本的行为完全一致。单词、备用 emoji 与图标名共用一条内联记录，不重复保存映射。

Picture questions (ages 1-5) show a Microsoft Fluent Emoji 3D picture while online and fall back to the system emoji offline. Pictures are decoration only: the emoji stays in the DOM as the accessible name, grading compares the emoji itself, and scoring behaves identically with or without pictures. Each word, fallback glyph and icon name shares one inline record, so the mapping is not stored twice.

## 数据来源与许可 / Data sources and licenses

**中文**：本项目的内容来自以下开放数据源，谨致谢意：

| 内容 / Content | 来源 / Source | 许可 / License |
|---|---|---|
| 内置词典库 / Built-in definitions | [ECDICT](https://github.com/skywind3000/ECDICT) | MIT |
| 在线词典释义 / Online definitions | [Wiktionary](https://www.wiktionary.org)（经 Free Dictionary API） | CC BY-SA 3.0 |
| 例句 / Example sentences | [Tatoeba](https://tatoeba.org) | CC BY 2.0 FR |
| 图片 / Pictures | Microsoft Fluent Emoji（经 Iconify 提供） | MIT |

题库构建另使用 HSK 3.0、CC-CEDICT、WordNet、wordfreq 与 Tatoeba 语料，许可见各项目主页。

This project is built on open data: the built-in definition library comes from ECDICT (MIT), online definitions from Wiktionary (CC BY-SA 3.0, via the Free Dictionary API), example sentences from Tatoeba (CC BY 2.0 FR), and pictures from Microsoft Fluent Emoji (MIT, served by Iconify). The offline bank build additionally uses HSK 3.0, CC-CEDICT, WordNet and wordfreq - see each project for its license.

## 支持这个项目 / Support the project

**中文**：这个项目免费、开源、无广告。如果它对你有帮助，点击页脚的「支持这个项目」按钮，会弹出微信支付收款二维码，请作者喝杯咖啡。二维码和封面图一样内嵌在 `index.html` 里（base64 WebP），不产生额外请求。

The app is free, open source and ad-free. If it helps you, the **Support** button in the footer opens a WeChat Pay QR code - inlined as base64 WebP in `index.html`, exactly like the cover art, so it costs no request.

后续会补上爱发电（中国大陆）与 Ko-fi（国际）两个链接，届时替换页脚的二维码弹窗。

A mainland-China 爱发电 link and an international Ko-fi link will be added alongside the QR code later.

## 封面 / Cover

首页封面是一张 AI 生成的插画（读书的孩子），以 base64 WebP 内嵌在 `index.html` 中，不产生额外请求。它仅作装饰：作为半透明背景位于文字和按钮下层，不再单独占据一块内容区域。

The home screen uses an AI-generated cover illustration, inlined as a base64 WebP data URI, as a translucent decorative background beneath the text and buttons. It costs no request and no longer occupies a standalone content block.

## 单文件、无构建 / One file, no build

**中文**：整个应用就是 `index.html`：内联样式、标记与脚本；查词页 `lookup.html` 是同样规则的第二个单文件页面，主站不依赖它。无框架、无依赖、无构建步骤。运行时唯一的网络请求是可选的词典查询与图片加载，两者失败都会静默降级。题库本身在构建期内联，永不联网获取。

Everything lives in `index.html`: inline `<style>`, markup, and one inline `<script>`; `lookup.html` is a second single-file page built the same way, and the app never depends on it. No framework, no dependencies, no build step. The only runtime network traffic is the optional dictionary lookup and picture loading, both of which degrade silently. The word bank is generated offline and never fetched.

## 本地运行 / Run it locally

用现代浏览器直接打开 `index.html`。无需服务器、安装或构建。

Open `index.html` in a modern browser. No server, install or build needed.

启动时会先显示双语加载遮罩，等待题库解析和首屏渲染完成后再淡出，避免看到半加载的界面。万级内置词典不阻塞首屏，而是在遮罩关闭后的浏览器空闲时间解析；若用户提前查词，会先同步完成解析，仍可离线使用。

A bilingual loading overlay covers the first render while the bank initializes, then fades out so a partially loaded interface is never shown. The 12,104-entry dictionary warms up after the overlay closes, during browser idle time; an early lookup initializes it synchronously and still works offline.

## 质量检查 / Quality checks

**中文**：`tools/qa` 提供 255 项 pytest + hypothesis 检查，直接对 `index.html` 中实际发布的脚本运行（提取脚本→Node 沙箱→DOM 桩），覆盖判分归一化、题库结构、试卷构建、例句系统、内置词典库、挑战结果错误分析、学习模式会话复习、句子质量审查、进度备份与恢复、证书分享文字、启动遮罩与重置入口，包括错误分类、题型统计、差异高亮、文本转义、错题立即重现、掌握度统计、全库句子唯一性、人工锚点保留、已知低质量模式拦截、备份往返、损坏文件拒绝和原型键安全。任何题库或判分改动后必须保持全绿。

`tools/qa` runs 255 pytest + hypothesis checks against the script that actually ships: `tools/qa/harness.js` extracts the code straight out of `index.html` and runs it in a Node sandbox with a small DOM stub, so a test can only pass against the real app. The suite covers grading, bank structure, paper building, example sentences, the built-in dictionary library, Challenge result analysis, in-session Study review, sentence quality, progress backup/restore, certificate text, the boot overlay and reset entry points, including error classification, per-type statistics, answer diffs, escaping, immediate retries, mastery tracking, bank-wide sentence uniqueness, curated-anchor preservation, known-bad-pattern rejection, backup round trips, malformed-file rejection and prototype-key safety, and must stay green after any bank or grading change.

```
pip install -r tools/qa/requirements.txt
python -m pytest tools/qa -q      # 运行检查 / run the checks
python tools/qa/report_bank.py    # 题库报表 / per-age bank report
```

## 存档与重置 / Save data and reset

**中文**：进度保存在 `localStorage` 的单个键 `els_state` 中（年龄、证书姓名、毕业状态与日期、主题、语言、错题——每道错题含错误次数、题目快照与下次复习时间）。读取时逐字段校验，损坏数据自动回退默认值；旧版本存档可正常迁移。重置统一使用目录中的 `Reset`，只删除这一个键；词典缓存是独立的可丢弃键，重置后保留。

Progress is stored in `localStorage` under a single key, `els_state`. Every field is validated on load and malformed data falls back to defaults; older saves migrate cleanly. `Reset` removes that one key; the definition cache (`els_def_cache`) is a separate, disposable key that survives a reset.

### 进度备份与证书分享 / Progress backup and certificate sharing

**中文**：目录中的「备份与恢复」可下载包含全部进度的 JSON 文件，也可选择文件恢复。恢复前会校验文件格式、版本和每个字段，并明确确认是否覆盖当前进度；无效或过大的文件不会改动存档。整个过程完全本地，不上传数据。

毕业证书支持保存为高清 PNG、调用系统分享面板，或复制本地化证书文字。浏览器不支持文件分享时自动改为下载图片；复制不可用时会提示改用保存图片。证书图片由 Canvas 在本地生成，不依赖外部库或网络。

The Menu's **Backup & restore** dialog downloads a JSON file containing all progress or restores one after format, version and field validation plus an explicit overwrite confirmation. Invalid or oversized files leave the save untouched. Everything stays local; no data is uploaded.

The graduation certificate can be saved as a high-resolution PNG, sent through the system share sheet, or copied as localized text. When file sharing is unavailable it falls back to downloading the image; if copying is unavailable the UI suggests saving instead. Canvas renders the image locally with no external library or network request.

## 设计笔记 / Design notes

- **为什么要求全对 / Why perfect runs** - 部分得分会让学习者"糊里糊涂地升级"。全对让年龄真正代表掌握程度。A partial score would let a learner drift upward without knowing the stage; requiring every answer makes the age a real statement about mastery.
- **为什么题库内联 / Why the bank is inlined** - 离线判分一致、无运行时依赖、文件可复现。The same questions grade identically offline, there is no API that can fail mid-session, and the file stays reproducible.
- **为什么没有构建步骤 / Why there is no build step** - 单文件即产品约束，改完刷新即可。The single file is the product constraint; editing and reloading is the whole workflow.
- **为什么图片只是装饰 / Why pictures are decoration** - 学习目标是语言本身，图片增强辨认但不参与判分。The learning target is the language; pictures aid recognition but never touch grading.
