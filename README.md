# WHITE Inter — 独立构建版

基于 DS-White-Min `2300d2bdc8709511bac98b0e8853db78780b2617` 和它固定引用的 WHITE `953d2ff0b7e1d3e0c0bee0a6ab1a1937da081ac0`。本仓库只有补丁和独立部署工作流，构建时取回这两个固定版本；不会推送或更改这两个来源仓库。保留其许可证及原有资源。

## 部署（不要上传到 Min 仓库）

1. 新建独立 GitHub 仓库，例如 `DS-White-Inter`，默认分支为 `main`。
2. 将此压缩包解压后的全部文件（包含隐藏目录 `.github`）放到新仓库根目录，提交到 `main`。
3. 在新仓库 Settings → Pages → Build and deployment → Source 中选择 GitHub Actions。
4. Actions → Build and deploy WHITE Inter → Run workflow。如第一次推送已触发，查看运行结果即可。构建产物名 `WHITE-Inter-dist`。部署完成后使用 Actions 或 Pages 显示的真实 URL。

本地开发：联网环境安装 Python、Node 22、pnpm 10、CairoSVG（`python -m pip install cairosvg`），分别 checkout 两个上述固定 commit 到 `base`、`min-source`，执行 `python patch/apply_min.py min-source/.github/workflows/deploy.yml base`、`python patch/apply.py base`，再在 `base` 中 `pnpm install --frozen-lockfile`、`pnpm type`、`pnpm build` 或 `pnpm dev`。补丁只允许匹配固定版本中的精确锚点；不匹配会停止构建。不要对已打过补丁的目录重复运行。

## 修改内容

- 保留原本自动压缩设置、1M 窗口、880k 默认触发线、最近四轮保护及原始发送/分支机制。每次处理至少十个完整早期轮次；可处理不足十轮时提示失败。
- 通过实际 API 流式调用进行逐批事件筛选（非本地关键词猜测）；无事件的轮次省略，有明确事件的亲密互动只记事件。旧摘要和新事件使用同一个大小上限（8000 本地估算 tokens）。目标减少 90%，最低 80%，不满足时重试或停止。已覆盖原文不再进入真实请求；聊天历史仍在数据库中。
- 以 Min V3 的请求测量函数分别检查应用候选摘要之前与之后的完整请求（包括附件估值、系统提示和原有手动压缩）；只有新请求更小、且低于安全触发线才提交。实际模型 tokenizer 未开放，数字是估算而非精确计费。纯无事件批次可生成空摘要；已有有效事件不因当前批次为空而删除。
- 实际执行阶段驱动进度条；状态卡显示处理/跳过轮次、本批压缩率、整个请求减少量、成果和失败原因。保存失败提示并尝试回退。失败不会假装压缩成功。原有手动压缩功能保留。没有新增独立长期记忆、画像或召回机制；原来的系统人格提示词不改。
- 原有 WHITE 签名、光晕、动画、欢迎语、布局保留，换手写 Inter 后缀和图标。Inter 的 IndexedDB 名称、设置键、缓存命名空间隔离，因此初次进入需要重新输入 API key、设置及按需要导入 Min 历史（请先在 Min 导出备份）。
- 大段单轮输入保留首尾、丢弃中间；模型筛选不能保证每次都识别全部事件。每十轮一次筛选 API 请求，长历史可能消耗更多压缩调用；原始轮次可供人工核对。达到上限后的精简不保证模型性格完全不受历史丢失影响。

## 当前验证状态

`node --experimental-strip-types --test tests/inter-core.test.mjs` 四组单元测试通过；两个 Python 补丁通过语法检查。实际完整仓库构建、部署及真实 DeepSeek API 验证尚未运行：制作环境无法访问外网 GitHub，GitHub 连接对创建分支返回 403。GitHub Actions 中已包含依赖安装、Min V3 测试、Inter 测试、类型检查及实际构建；只有通过这些步骤才部署。本文件不是已经部署的网页，也不是仅有外观的模拟页面。
