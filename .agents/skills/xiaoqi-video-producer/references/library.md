# 素材与旧接口

Python：tools/content-director-env/Scripts/python.exe。所有脚本在本Skill的scripts目录，工作目录为项目根目录。

- library.py claim：领取/恢复唯一未完成期；按文件SHA256去重，不凭名字猜历史
- library.py stage awaiting_review/awaiting_films/editing/failed --note "真实进度"：保存状态
- library.py complete --video "本期实际MP4" --qa "本期真实QA"：实际解码/检查通过才完成
- library.py status：完整历史通常不需要打印；优先pipeline.py status或generated/handoff.md
- episode.py films --episode ...：既有本期影视分析；已有缓存按SHA复用
- film_library.py sync --episode ...：扫描共享目录并固定本期候选副本
- sync --include-new：仅用户明确本期补片时加入新增素材
- sync --sha256 <完整哈希>：明确精选/跨期复用；不自动混入其他期片子

共享源目录与配置见video_library.json。film_manifest.json只记候选归属，实际使用以film_preparation及最终edit_plan为准。删除或改名共享原件不破坏本期独立副本，源内容变化拒绝错用旧缓存；无后台监听。

发布包默认关闭，普通claim不应为了补历史发布包重开已完成任务，不自动发布。用户明确另行要求发布包时才读取对应Skill。

完整旧文归档到docs/video-editing/archive/library-before-executor-20261118.md，仅历史排障时读取，不加载过期的发布包默认规则。
