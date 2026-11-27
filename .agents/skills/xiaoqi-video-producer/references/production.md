# 旧制作接口（按需读取）

现行低额度入口见 executor.md。根目录AGENTS优先，禁止自动发布包；影视默认尾停24帧，清单每页27帧，允许逐步教学例句，画布须逐素材测量。

旧工程仍支持episode.py的init/inspect/recognize/films/bind/render；保持冻结模板指纹保护。新一期优先pipeline.py，不每次读取完整实现。

bind需要实际媒体指纹、连续整数帧、完整来源资产、对应模板画布；旧render串行执行audit_layout/audit_captions、mix_audio、prepare_delivery_audio、render_episode及finish_video。恢复已导出工程先补真实QA，不重新渲染。

模板runtime是既有执行实现，text6只是接口样本，不套其句子、电影、秒数或坐标。原片中文复用work/original_dialogue，原声、OCR、ASR和字幕须交叉核对，不猜说话人。

完整旧文归档：docs/video-editing/archive/production-before-executor-20261118.md（相对工作区根目录）。仅查历史实现与接口时读取，旧文中自动发布包、取消影视尾停等冲突内容已失效。
