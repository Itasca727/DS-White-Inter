const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const dist = path.resolve(process.argv[2]);
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    const errors = [];
    const cases = [
      ["dashscope", "deepseek-v4.1-flash-1017", "enable_thinking", false, true],
      ["tencent", "deepseek-v4-pro", "thinking", { type: "disabled" }, { type: "enabled" }],
      ["ark", "ep-test", "thinking", { type: "disabled" }, { type: "enabled" }],
      ["openrouter", "example/chat", "reasoning", { effort: "none" }, { enabled: true }],
      ["siliconflow", "Pro/deepseek-ai/DeepSeek-V3.2", "enable_thinking", false, true],
      ["custom", "example", "enable_thinking", false, true],
      ["dashscope", "glm-5.4", "always"],
      ["dashscope", "qwen2.5-7b-instruct", "never"],
    ];
    async function run([api, model, field, off, on]) {
      const page = await browser.newPage({
        serviceWorkers: "block",
        locale: "zh-CN",
        viewport: { width: 375, height: 812 },
        isMobile: true,
        hasTouch: true,
      });
      page.setDefaultTimeout(7500);
      const requests = [];
      page.on("pageerror", (e) => {
        errors.push(e.message);
        console.error(api, e.message);
      });
      await page.route("**/*", async (r) => {
        const req = r.request();
        if (req.url().startsWith("http://127.0.0.1:8123/"))
          return r.fulfill({
            path: path.join(dist, new URL(req.url()).pathname.slice(1) || "index.html"),
          });
        if (req.url().endsWith("/models"))
          return r.fulfill({ json: { data: [{ id: model, reasoning: { mandatory: false } }] } });
        if (!req.url().endsWith("/chat/completions")) return r.abort();
        const body = req.postDataJSON();
        requests.push(body);
        const delta = { content: "回复完成" };
        if (api === "dashscope" && field === "enable_thinking" && !body.enable_thinking)
          delta.reasoning_content = "服务端忽略了参数";
        return r.fulfill({
          contentType: "text/event-stream",
          body:
            "data: " +
            JSON.stringify({ model, choices: [{ delta, finish_reason: "stop" }] }) +
            "\n\ndata: [DONE]\n\n",
        });
      });
      await page.addInitScript(
        ({ api, model }) => {
          const prefix = ["dashscope", "tencent", "ark"].includes(api) ? api + "-" : "";
          if (localStorage.getItem("white-inter:api-source")) return;
          for (const [k, v] of Object.entries({
            "intro-ack": "1",
            "update-notice-latest": "3.3.0",
            locale: "zh-CN",
            "api-source": api,
            "api-base-url": "https://mock.invalid/v1",
            [prefix + "api-key"]: "test-only",
            [prefix + "model"]: model,
            thinking: "true",
          }))
            localStorage.setItem("white-inter:" + k, v);
        },
        { api, model },
      );
      await page.goto("http://127.0.0.1:8123/");
      await page.locator("#white-splash").waitFor({ state: "detached" });
      const toggle = page.locator("[data-thinking-toggle]:visible").first();
      await toggle.waitFor();
      if (api === "dashscope" && field === "enable_thinking")
        await toggle.getByText("思考 · 开", { exact: true }).waitFor();
      if (api === "custom") {
        await toggle.tap();
        await page.getByRole("button", { name: "思考参数" }).tap();
        await page.getByText("enable_thinking", { exact: true }).last().tap();
        await page.reload();
        await page.locator("#white-splash").waitFor({ state: "detached" });
        await toggle.waitFor();
      }
      const fixed = field === "always" || field === "never";
      if (fixed) assert.equal(await toggle.getAttribute("aria-disabled"), "true");
      for (const enabled of fixed ? [field === "always"] : [false, true]) {
        if (!fixed) await toggle.tap();
        assert.equal(await toggle.getAttribute("aria-pressed"), String(enabled), api + " " + model);
        const n = requests.length;
        await page
          .locator("textarea:visible")
          .first()
          .fill("测试" + n);
        await page.locator("[data-send-control]:visible").last().tap();
        await page.waitForTimeout(850);
        assert.equal(requests.length, n + 1, api + " " + model);
        const data = requests.at(-1);
        assert.equal(data.model, model);
        const keys = Object.keys(data).filter((k) => /thinking|reasoning/.test(k));
        assert.deepEqual(keys, fixed ? [] : [field]);
        if (!fixed) assert.deepEqual(data[field], enabled ? on : off);
        if (!enabled && field === "enable_thinking" && api === "dashscope")
          await page
            .getByText(/模型仍返回/)
            .first()
            .waitFor();
      }
      console.log("ok", api, model, field, requests.length);
      await page.close();
    }
    for (let i = 0; i < cases.length; i += 3) await Promise.all(cases.slice(i, i + 3).map(run));
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
