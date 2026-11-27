# 本地流程与代码边界

这是从已跑通工作区整理的代码展示，不含媒体、模型、Python 环境或第三方运行器。先读根目录 README；不需要下载素材即可审阅计划验证、缓存、版本隔离和渲染适配代码

## 已有工作区恢复

在项目根目录使用现有 Python 环境，只读查看本期，不重新领取或重制已完成案例：

```powershell
& tools/content-director-env/Scripts/python.exe .agents/skills/xiaoqi-video-producer/scripts/brief.py --episode episodes/20261126_112045_397019_c42538071417
```

本地演示及配对证据位于该期 `portfolio_v001/`。演示不是实时运行录屏，是由真实原片和真实成片剪出的效果演示，没有演示渲染速度

## 在新机器运行前

1. 准备 Python 3.11+、Node.js 18+ 和可用的 FFmpeg / ffprobe
2. 单独安装 Adu 及其 Playwright / 浏览器依赖；当前适配器查找 `tools/adu-source/adu-motion-video-main`
3. 安装 FFmpeg skill；`production_tasks.py` 及模板运行时中的 `SK` 仍是开发者本机绝对路径，使用前按安装位置调整
4. 分析依赖包括 PyAV、Pillow、NumPy、SciPy、RapidOCR 和 faster-whisper，ASR 模型须在本机准备；OCR / ASR 不代表内容已核实
5. 自备有权使用的原片、评论截图、影视、字体及配乐；当前配乐和音效适配器查找 `text3/` 下的文件，这些文件不在仓库中
6. 新素材先建立本地素材库配置和本期记录，再完成内容分析与人工确认。恢复已有案例还需要对应 `episode.json`、确认快照与剪辑计划；这些含素材路径和内容的文件不公开

`pipeline.py configure/run` 负责计划化执行及内容指纹缓存；`production_tasks.py` 动态注入本期路径，模板运行时里历史默认的 `text6` 路径不能单独作为新任务入口。历史模板只为兼容分析入口保留，未迁移或重制历史成片

## 本地重新制作作品演示

```powershell
& tools/content-director-env/Scripts/python.exe portfolio/build_showcase.py --dry-run
& tools/content-director-env/Scripts/python.exe portfolio/build_showcase.py
```

脚本参数 `--help` 可指定另一条已有案例或 FFmpeg skill 位置。它保存完整原始录屏与成片副本、SHA256 配对记录，再调用 skill 的声明式 `render.py`：先播原片故事段，再播完整成片。原片和旧成片不覆盖；本地产物全部被 Git 排除

## 上传 GitHub 前

根目录 `.gitignore` 从默认排除全部目录开始，仅开放选定代码与文档。它只能约束当前仓库内部的路径，不是针对 `D:\` 的全盘过滤器；仓库之外的 D 盘文件原本就不受 Git 跟踪。不要用 `git add -f` 绕过规则

```powershell
git status --short
git ls-files
```

上传前确认列表只有代码及文档。演示和成片通过本地文件单独展示；README 暂不包含公开视频链接。第三方 Adu 和 FFmpeg skill 均不复制入库，按各自安装渠道和许可使用
