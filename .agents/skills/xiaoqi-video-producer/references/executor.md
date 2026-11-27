# 本地执行器

用于把确认方案后的机械工作交给本地进程，运行期间不调用模型/API。正常只输出一个JSON摘要，完整日志写本期目录。无需n8n、服务、后台监听或新渲染器。

## 日常命令

Python：`tools/content-director-env/Scripts/python.exe`；脚本：`.agents/skills/xiaoqi-video-producer/scripts/pipeline.py`。

恢复上下文优先运行独立脚本：

```powershell
& tools/content-director-env/Scripts/python.exe .agents/skills/xiaoqi-video-producer/scripts/brief.py --episode episodes/<本期>
```

`brief.py` 只读当前修正版/交付指针、计划、确认快照、收据及QA，返回紧凑JSON：批准表达、实际表达、趣味评论、时长、改动与复用段、失败日志、交付与联系表路径。可用 `--recipe <配方>` 显式定位版本。选定修正版缺失时报告缺项，不静默使用旧成片；不claim、不加锁、不写handoff、不运行媒体任务。

默认缓存为 `not_checked`，收据passed不等于当前缓存已验证。需要决定复用时加 `--verify-cache`，只在本地核对输入、依赖、输出指纹，不执行步骤。入口保持独立，因为pipeline.py本身参与步骤指纹，给主执行器增加无关命令也会使旧缓存失效。

- `configure --episode <本期> --phase analysis`：生成独立取证配方
- `run --episode <本期>`：按配方执行；再次运行核对收据并跳过已成功步骤
- `run --episode <本期> --dry-run`：查看将执行/复用的步骤，不制作媒体
- `run --episode <本期> --through stills`：生产到静态图为止，先查看静态图再继续
- `status --episode <本期>`：只读最新交接摘要
- `handoff --episode <本期>`：为旧任务生成简短交接，不领取新素材、不改完成状态

原片分析输出在 `generated/executor_analysis/<version>/analysis/`，保留既有RapidOCR与faster-whisper实现。旧的 `generated/analysis` 不自动冒充新执行器缓存；新缓存有收据后可复用。已有历史证据可直接继续选题，不为搬缓存重跑分析。

## 生产方案

将本期真实、已确认的方案放在 `<本期>/<新版本目录>/edit_plan.json`。

`configure --episode <本期> --phase production --version generated_video_executor_v001`

配置一次后用 `run --episode <本期>` 执行。首次会返回 needs_layout_review：Codex实际查看静态图后，运行 `review-layout --episode <本期> --reviewer Codex --note "实际观察"`，再继续run；这只是记录实际看图，不能未看图就填写，也不要求用户再批准已确认方案。当前适配器支持1080×1920/30fps的原片、趣味同屏、逐步教学、影视、清单与闭幕；其他画幅或版式须另作布局，不能机械套坐标。

方案使用现有 `xiaoqi-readalong-films/1` 字段（参见已完成当期计划，只参考接口，不复制故事数据）：

下列readalong/recap字段仅解释历史接口，不是当前新任务结构。新任务使用下文retention_v1字段；不得从旧示例复制慢滚动、四阶段、清单和闭幕。

- `media.original` 和实际使用影视：`file`、完整`sha256`、真实`width/height`。输出`folder`由执行器绑定
- `contentSnapshot.path/sha256`：本期真实不可覆盖确认快照
- `segments`：连续整数`startFrame/endFrame`、对应`start/end/duration`、`totalFrames/duration`
- 原片：`source_start`为源时钟、`sourceFrames/sourceAudioFrames`、`sourceOffset`为音轨时钟偏移、`viewport=[x,y,width,height]`；`captionBox={x,y,width,size}`按本期原英文字框测量，`originalCaptions`沿用源时钟投影后的本地cue
- 教学：`point`含真实quote/translation/expression/meaning/usage/example/exampleZh、源截图card及位置、`scroll=[真实源起点,终点]`、真实运动测得`nativeTrack`；`scrollFrames`及`stages`四阶段英文/中文/解释/例句，按本期阅读量分配
- 趣味：`points`各含真实card、布局位置、译文；纯图translation为空
- 影视：真实en/zh/cues、point来源卡、`sourceFrames/sourceAudioFrames`、额外`tailHoldFrames=24`，默认当前适配从影视起点播放，需裁切则先在独立输入副本准备实际范围
- 清单：`blocks=[[文字,字号,gold或white],...]`，每页27帧
- `assets=[{source:真实截图路径,target:assets/xxx.png,crop:[左,上,右,下],eraseRects:[[...]]}]`：crop/eraseRects可省；白色遮除框只用于日期等无关UI，不改正文。`point.box`须与最终card像素大小匹配

执行器不生成故事、翻译、评论选择、时间坐标或nativeTrack；这些仍是模型基于本期证据的方案责任。真实影视导入、源PTS抽帧、字幕/来源资产组装、混音、官方渲染、合成与检查由通用脚本执行，无需再写每期build/mix/finish/check脚本。

## 实验配置

### retention_v1（当前新任务与返剪入口）

保留 `xiaoqi-readalong-films/1`；新配方必须显式设置 `editProfile=retention_v1`，configure拒绝缺省或legacy，避免再次误用过时结构。旧配方run/读取仍兼容legacy，不修改历史。2026-11-24起取消单点上限：完整original后进入用户实际选定的一个或多个comment_insight，每个绑定独立真实approved ID与完整帧证据，不重复同一点；2026-11-25取消整片一段film的硬上限，每段紧接它所对应的已选表达或同表达的上一段film，无readalong、recap、outro。趣味fun按用户选择使用；原片后教学前的位置仍沿用真实userInstruction授权。

`comment_insight` 使用已有point/card布局与真实原帧字段，另需：
- `variant` 为 A/B；A的hook空，B的hook是与故事有关的问题；hook不进入original
- `point.contentPointId` 绑定 `contentSnapshot` 里的真实approved候选；point含quote、translation、expression、meaning、example、exampleZh、frame_path/sha256及截图布局
- `insight` 是实际简短讲解；新方案设置 `timingProfile=comments_20261125`，`stages=[{stage:expression,atFrame:48},{stage:explanation,atFrame:96},{stage:example,atFrame:144}]`，分别显示表达释义、语境解释、双语教学例句，间隔48帧/1.6秒；原评和译文局部0帧显示。例句入场后阅读时间另按字量保留。旧档 `comments_20261124`（54/108/162、1.8秒）与历史两段stages仍可读取，不自动改旧计划
- 新timingProfile的每屏fun必须69帧/2.3秒，一屏几条都不累加。长评排不下则分屏或交用户选择，不能缩字号挤字；全部推荐/可选/不推荐项先列完整，不根据执行器旧上限替用户删知识点
- assets的每个源文件声明sha256；截图裁切/去无关UI沿用原接口，不能改原评正文
- `supplementalComments=[{pointId:已确认ID,text:真实补充教学草稿},...]`；assets步骤输出版本内supplemental_comments.md及content_distribution.json，输出纳入收据，不自动发布

已完成一期试验：`configure --episode <本期> --phase production --version <独立版本> --preview`；配方为 `<本期>/<版本>/execution_recipe.json`，run、review-layout、status带该 `--recipe`。配方与交接只写本版本，原generated/current_delivery、原交接和episode状态不更新，仍共用本期执行锁防止并发。不要重新claim或complete。

实验配置和文案在edit_plan指纹内；确认快照、真实评论原帧也声明为依赖。静态与编码后抽帧覆盖评论入口第一帧、解释和例句；来源卡持续可见检查包括comment_insight。无film/recap时对应QA为not_applicable，不能记成已检查通过。

## 缓存与失败（通用）

收据在 `generated/executor/<phase>/<version>/`，包含命令、输入/依赖指纹、输出指纹及日志位置；目录成员也计入指纹。

- 相同输入且输出完整：cached
- 中断或失败、输入未变：保留先前成功步骤，重试当前步骤，沿用既有官方分段渲染恢复
- 无收据的旧输出、输入变化或成功输出被修改：停止，要求新版本，不覆盖也不静默采用
- 同一episode只能有一个执行器；锁保存PID。异常关机遗留锁先核对进程，不能盲删
- 没有自动无限重试；仅用户或Codex明确继续时再次run

改稿复用本期已核实原始分析与影视识别。常规生产适配以新版本为失效边界，不自动跨版本拼接；局部改稿可显式用现有 `splice_existing.py` 复用已渲染画面，计划记录输入指纹、整数帧范围及真实改动授权，再重混音并核对拼接边界。它不等于任意表达局部重渲染；输入确实变化时才重做受影响部分，不直接复用不匹配的声画/来源卡。

正常执行批量到真实判断边界，模型只读摘要；失败只查对应日志。视觉QA优先已有联系表，必要时局部放大，不因减少工具轮次而省略应验内容；普通剪辑不顺带重构工具或重打资料包。

## 验收

`finish`产出actual MP4、technical_check.json、qa.json、visual_review.jpg和qa_report.md。检查完整解码、真实来源卡持续性、影视尾停24帧和清单27帧。默认QA明确人工试听/视觉验收/平台实机仍待核验，不自动library complete。

完成实际查看/听辨后记录真实QA；仅在计划绑定与当前视频核对通过后使用原library complete。执行器不会生成发布包或自动发布。

## 验证

`python scripts/test_pipeline.py`：缓存命中、输入/脚本变化、依赖失败恢复、部分输出、未登记旧文件、篡改、锁、目录指纹及紧凑日志。

`python scripts/test_brief.py`：当前修正版优先、缺项不回退、显式配方、授权范围、定向失败日志、缓存验证及只读保证；仅使用临时夹具，不制作真实视频。

`python scripts/test_retention.py`：多点真实批准、逐点证据、三段时序（新档1.6秒/48帧，旧档1.8秒/54帧兼容）、每屏69帧及历史计划兼容。`node scripts/test_insight_reveal.js`：直接调用实际场景渲染代码，在三段边界和回退时间点验证可见性，不启动浏览器或制作媒体；不冒充实际成片视觉QA。

`python scripts/validate_executor_media.py`：在独立validation目录使用真实素材制作8.53秒验收片，包含全部场景类型；第二次必须全部cached，历史成片/QA/输入指纹不变，不写真实素材库历史。验收片缩短了原片/教学时长，不是可发布新一期。

