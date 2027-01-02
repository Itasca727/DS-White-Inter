# WHITE Inter 3.3.1

构建从 [WHITE 的固定版本](https://github.com/christinemal721-spec/DS-WHITE/commit/953d2ff0b7e1d3e0c0bee0a6ab1a1937da081ac0) 开始，依次应用 Min V3 和 Inter 3.2.1，再从 [WHITE 12 月 21 日的提交](https://github.com/christinemal721-spec/DS-WHITE/commit/158a9b0593844641337d8dc9f0628cb0e6a3fe1a) 接入新功能。三个来源的提交编号均固定在部署工作流中。构建保留原项目许可证与署名。

## 深度思考

- 在聊天输入框旁点击思考按钮。开关沿用原来的全局设置，手机上第三方模型会显示开或关。百炼 deepseek-v4.1-flash-1017 关闭时明确发送 `enable_thinking: false`。
- 设置 → 数据管理 → 思考参数可为当前来源、地址和模型选择兼容格式。未知协议默认不传参数。自定义模型请按服务商文档选择格式。可恢复自动识别。
- OpenRouter 会读取公开模型目录中的能力信息。已知强制思考或非思考模型不会发送开关参数。若关闭后接口仍返回思考片段，页面会提示，不会自动重发。隐藏思考文本不能证明已停止推理或计费。
- 测试可运行 `node tests/thinking.cjs base/dist`，与升级测试共用 Node 版 Playwright 环境。仅使用本地模拟接口。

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

从本仓库根目录开始，确认下列子目录尚不存在。用 Bash 执行，需 Git、Python 3.10+、Node.js 22.14+ 和 pnpm 10。覆盖脚本会修改 `base/`，重复构建请从干净的固定提交重新开始。以下命令与 [GitHub Actions](.github/workflows/deploy.yml) 的源码构建顺序一致。

```bash
set -euo pipefail
python3 -m venv .venv
source .venv/bin/activate
python -m pip install cairosvg
checkout_pin() {
  git clone --no-checkout "https://github.com/$1.git" "$2"
  git -C "$2" checkout --detach "$3"
}
checkout_pin christinemal721-spec/DS-WHITE base 953d2ff0b7e1d3e0c0bee0a6ab1a1937da081ac0
checkout_pin Itasca727/DS-White-Min min-source 2300d2bdc8709511bac98b0e8853db78780b2617
checkout_pin christinemal721-spec/DS-WHITE upstream 158a9b0593844641337d8dc9f0628cb0e6a3fe1a
python patch/apply_min.py min-source/.github/workflows/deploy.yml base
python patch/apply.py base
cp -a base baseline
python patch/upstream.py base upstream
git -C base apply ../dependencies.patch
git -C baseline apply ../dependencies.patch
test ! -e base/tests/browser-archive.test.mjs
cp tests/generated/browser-archive.test.mjs base/tests/browser-archive.test.mjs
python -m pip install playwright==1.66.1
export NODE_PATH="$(mktemp -d)/node_modules"
npm install --prefix "$(dirname "$NODE_PATH")" --ignore-scripts --no-save playwright@1.66.1
python -m playwright install --with-deps --no-shell chromium
export CHROMIUM="$(node -p "require('playwright').chromium.executablePath()")"
export CHROMIUM_PATH="$CHROMIUM"
python tests/favorites.py --source base/src/services/favorites.ts
node --experimental-strip-types --test tests/inter-core.test.mjs
(
  cd base
  pnpm install --frozen-lockfile
  node --experimental-strip-types --test tests/*.test.mjs
  pnpm type
  pnpm build
)
(cd baseline && pnpm install --offline --frozen-lockfile && pnpm build)
node tests/thinking.cjs base/dist
node tests/upgrade.cjs baseline/dist base/dist
node tests/pwa-upgrade.cjs baseline/dist base/dist
```

`dependencies.patch` 同时更新生成项目的依赖声明与锁文件，每个目录各应用一次。收藏测试使用 Python Playwright，打开真实 Chromium 标签页和框架，检查 Web Locks 写入排队、跨页同步、并发导入和失败回滚。已有兼容 Chromium 时可跳过浏览器安装，在运行测试前设置 `export CHROMIUM=/实际路径/chromium`。 构建输出位于 `base/dist/`。请勿把依赖检出目录、虚拟环境或构建产物一起提交。

思考开关和升级测试是发布前的必跑项。3.2.1 样本在应用上游功能补丁前独立复制，两次构建共享 pnpm 依赖缓存，分别生成 dist。原有 thinking 和 upgrade 测试使用模拟接口并禁用 Service Worker，与收藏测试共用 Chromium。使用已有浏览器时请将 CHROMIUM 和 CHROMIUM_PATH 都设为其可执行文件路径。只发布 base/dist。

新增的 pwa-upgrade 测试在本机同一子路径上切换两份真实构建，等待 Chromium 更换控制器并清除旧缓存，再关闭服务器和浏览器。它使用同一临时配置目录离线重启 Chromium，验证新版脚本、模拟会话、摘要和收藏分组，并用同 URL 的其他应用缓存检查隔离。脚本结束后删除临时目录。

ZIP 回归用例取自 [DS-WHITE dd54d65](https://github.com/Itasca727/DS-WHITE/commit/dd54d65b37bae7f6661f6682d81a83319f5a34d0) 的测试思路。固定的功能提交没有这份测试，构建在覆盖脚本完成后将用例复制到 `base/tests/`，随已有测试一起运行。它使用生成源码中的 ZIP 读写器和图片识别模块，核对中文会话、附件路径和 PNG 原始字节。可在 `base/` 下单独执行 `node --experimental-strip-types --test tests/browser-archive.test.mjs`。
