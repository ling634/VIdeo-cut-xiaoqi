# 把英语录屏剪成可发布短视频

我用 Codex 和本地工具，把「原视频＋真实评论＋用户提供的影视例句」整理成带中英字幕、分步讲解和配乐的竖屏视频，减少反复找素材、排版、对时间轴和导出的机械工作

**流水线：** 原片与评论分析 → 人工确认选题 → 剪辑计划与双语字幕 → Adu 浏览器逐帧渲染 → FFmpeg 混音、编码与检查

### 一条真实跑通的案例

2026-11-26 完成的案例 `20261126_112045_397019_c42538071417`，使用 `retention_v1` 结构

| 输入 / 输出 | 实测结果 |
| --- | --- |
| 原始录屏 | 26.65 秒，720×1600，含故事和评论浏览 |
| 最终成片 | 43.97 秒，1080×1920，30 fps，1319 帧 |
| 内容 | 2 个表达讲解：get sth right、behind the scenes；4 段影视例句 |
| 演示 | 约 55 秒：原片故事片段 → 完整成片；保持正常速度 |

原片、成片、演示和 SHA256 配对记录保存在本地 `episodes/<案例>/portfolio_v001/`，不进入 GitHub；查看演示时先看原始画面，再看中文翻译、评论讲解和影视例句的处理结果

### 我负责什么，Codex 和工具负责什么

| 角色 | 工作 |
| --- | --- |
| 我 | 提供录屏与影视素材，提出内容和视觉规则，选择要讲的表达，反馈修改并决定是否发布 |
| Codex | 理解故事与真实评论，提出选题和译文，编写剪辑计划及执行脚本，检查实际抽帧并按反馈修改 |
| 本地工具 | OCR / ASR 辅助取证，SHA256 素材去重，按计划剪辑、字幕排版、逐帧渲染、混音、导出与技术检查 |

OCR / ASR 需要交叉核对；选题确认保留人工决策。已有成片通过完整解码与技术检查，人工试听、手机实播和最终用户验收仍需分别确认。没有统计过制作耗时或节省比例，不把成片时长当成效率数据

### 代码与运行边界

- 执行入口：`.agents/skills/xiaoqi-video-producer/scripts/pipeline.py`；恢复摘要：同目录 `brief.py`
- 排版与渲染适配：`templates/xiaoqi-english-mobile-v2/`；演示制作脚本：`portfolio/build_showcase.py`
- 本仓库是已有本地流程的代码展示，尚非开箱即用安装包：需要 Python、Node.js、FFmpeg、Adu、FFmpeg skill、本地模型及自备素材，部分脚本仍绑定本机路径
- **Remotion：尚未接入此案例**，当前渲染器是 Adu；不把两者混称。环境与恢复方式见 [运行说明](docs/portfolio/RUNNING.md)
- `.gitignore` 采用代码目录白名单，并排除视频、音频、截图、模型、环境、密钥和历史工程；D 盘素材仅在本机使用

### English

A human-directed video editing workflow built with Codex and local tools. It turns screen recordings and real comments into bilingual English-learning videos. I provide footage, select teaching points and review edits; Codex helps with analysis, translation, planning and code. Adu renders frames and FFmpeg mixes audio, encodes and checks the output. One completed case is 43.97 seconds at 1080×1920 / 30 fps. Remotion is not used in this case. Media stays local; GitHub contains code and documentation only.
