# WHITE Inter 3.3.1

构建从 [WHITE 的固定版本](https://github.com/christinemal721-spec/DS-WHITE/commit/953d2ff0b7e1d3e0c0bee0a6ab1a1937da081ac0) 开始，依次应用 Min V3 和 Inter 3.2.1，再从 [WHITE 12 月 21 日的提交](https://github.com/christinemal721-spec/DS-WHITE/commit/158a9b0593844641337d8dc9f0628cb0e6a3fe1a) 接入新功能。三个来源的提交编号均固定在部署工作流中。构建保留原项目许可证与署名。

## 深度思考

- 在聊天输入框旁点击思考按钮。开关沿用原来的全局设置，手机上第三方模型会显示开或关。百炼 deepseek-v4.1-flash-1017 关闭时明确发送 `enable_thinking: false`。
- 设置 → 数据管理 → 思考参数可为当前来源、地址和模型选择兼容格式。未知协议默认不传参数。自定义模型请按服务商文档选择格式。可恢复自动识别。
- OpenRouter 会读取公开模型目录中的能力信息。已知强制思考或非思考模型不会发送开关参数。若关闭后接口仍返回思考片段，页面会提示，不会自动重发。隐藏思考文本不能证明已停止推理或计费。
- 测试可运行 `node tests/thinking.cjs base/dist`，与升级测试共用 Playwright 环境。仅使用本地模拟接口。

## 使用新版

- 在设置中选择五套主题、聊天背景图和各层透明度。图片保存在本机。
- 在对话顶部调整当前窗口的温度。默认沿用服务商设置，开启深度思考时不发送温度参数。
- 在输入框切换 Flash / Pro，或到数据管理选择其他 API 来源。切换来源后需重新填写对应密钥。使用第三方时，对话和需要压缩的内容会交给所选服务商和模型。请先确认对方的数据政策、上下文限制和价格。
- 同一设备、同一浏览器存储、原网址直接升级即可。历史记录仍在 white-inter-chat，收藏与分组使用 3.2.1 的存储键和格式。换设备前请分别导出对话 ZIP 和收藏 JSON。

## 保留的 Inter 功能

- 保留逐批事件提取和原有提示词。每批最多 10 轮，已有摘要和手动修改保留，新事件追加在后面。原文仍存于会话。压缩会产生额外模型调用，事件筛选可能遗漏信息。
- 保留 1M 上下文估算、96k 输出预留、默认 880k 自动触发线和最近四轮保护。估算值不等于真实计费量，第三方模型的实际窗口可能小于 1M。
- 原有 ZIP 与 Markdown 导出从会话原文生成。收藏分组与合并导入沿用 3.2.1。大窗口导入后仍可打开上下文面板。

## 构建与回归检查

按照 .github/workflows/deploy.yml 检出三个固定来源。使用 Python 3、CairoSVG、Node.js 22 和 pnpm 10。仓库根目录执行以下命令。

```sh
python patch/apply_min.py min-source/.github/workflows/deploy.yml base
python patch/apply.py base
python patch/upstream.py base upstream
node --experimental-strip-types --test tests/inter-core.test.mjs
cd base
pnpm install --frozen-lockfile
node --experimental-strip-types --test tests/*.test.mjs
pnpm type
pnpm build
```

第三个脚本会核对压缩、预估、原文导出和收藏相关模块。升级测试分支只构建和测试，main 通过后才能发布 Pages。

另有本地浏览器回归测试。先在执行第三个脚本前构建一次并另存旧版 dist，再构建新版。在装有 Playwright 和 Chromium 的环境里，从仓库根目录运行 `node tests/upgrade.cjs 旧版dist路径 新版dist路径`。可用 CHROMIUM_PATH 指定浏览器可执行文件。测试使用临时浏览器、合成数据和模拟接口，不使用真实密钥。
