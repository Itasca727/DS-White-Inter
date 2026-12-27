const { chromium } = require("playwright"),
  assert = require("node:assert/strict");
const path = require("node:path");
const [oldDist, newDist] = process.argv.slice(2).map((p) => path.resolve(p));
if (!oldDist || !newDist) throw Error("Expected 3.2.1 and 3.3 dist directories");
(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    const page = await browser.newPage({
      locale: "zh-CN",
      serviceWorkers: "block",
      viewport: { width: 1250, height: 800 },
    });
    page.setDefaultTimeout(8000);
    let version = oldDist;
    const errors = [],
      posts = [];
    page.on("pageerror", (e) => {
      errors.push(e);
      console.error(e.message);
    });
    await page.route("**/*", async (r) => {
      const req = r.request();
      if (req.url().startsWith("http://127.0.0.1:8123/"))
        return r.fulfill({
          path: version + "/" + (new URL(req.url()).pathname.slice(1) || "index.html"),
        });
      if (req.method() !== "POST") return r.abort();
      const data = req.postDataJSON();
      posts.push(data);
      if (req.url().endsWith("/chat/completions")) {
        assert.equal(req.url(), "https://mock.invalid/v1/chat/completions");
        return r.fulfill({
          contentType: "text/event-stream",
          body:
            "data: " +
            JSON.stringify({
              model: data.model,
              choices: [{ delta: { content: "第三方正常" }, finish_reason: "stop" }],
            }) +
            "\n\ndata: [DONE]\n\n",
        });
      }
      const s = Array.from({ length: 10 }, (_, i) =>
        i ? i + 1 + "|SKIP" : "1|EVENT|约定周六见面",
      ).join("\n");
      const events = [
        {
          type: "message_start",
          message: { id: "x", model: data.model, usage: { input_tokens: 2500, output_tokens: 0 } },
        },
        { type: "content_block_start", index: 0, content_block: { type: "text", text: "" } },
        { type: "content_block_delta", index: 0, delta: { type: "text_delta", text: s } },
        { type: "content_block_stop", index: 0 },
        { type: "message_delta", delta: { stop_reason: "end_turn" }, usage: { output_tokens: 60 } },
        { type: "message_stop" },
      ];
      await r.fulfill({
        contentType: "text/event-stream",
        body: events
          .map((e) => "event: " + e.type + "\ndata: " + JSON.stringify(e) + "\n\n")
          .join(""),
      });
    });
    await page.addInitScript(() => {
      if (localStorage.getItem("seed")) return;
      for (const [key, value] of Object.entries({
        "intro-ack": "1",
        "update-notice-latest": "3.3.0",
        "api-key": "test-only",
        locale: "zh-CN",
      }))
        localStorage.setItem("white-inter:" + key, value);
      localStorage.setItem(
        "white:inter:reply-favorites:v1",
        JSON.stringify([
          { sessionId: "s", messageId: "a1", title: "回归测试", text: "收藏原话", savedAt: 1 },
        ]),
      );
      localStorage.setItem(
        "white:inter:reply-favorite-groups:v1",
        JSON.stringify({
          folders: [{ sessionId: "s", id: "g", name: "旧版分组", title: "回归测试" }],
          placements: [{ sessionId: "s", messageId: "a1", groupId: "g" }],
        }),
      );
      localStorage.setItem("seed", "1");
    });
    await page.goto("http://127.0.0.1:8123/");
    await page.waitForTimeout(1000);
    await page.evaluate(
      async () =>
        new Promise((ok, no) => {
          const q = indexedDB.open("white-inter-chat");
          q.onsuccess = () => {
            const db = q.result,
              t = db.transaction(["sessions", "sessionSummaries"], "readwrite");
            const meta = {
              id: "s",
              title: "回归测试",
              createdAt: 1700000000000,
              updatedAt: 1700000500000,
            };
            t.objectStore("sessions").put({
              ...meta,
              messages: Array.from({ length: 14 }, (_, i) => [
                {
                  role: "user",
                  id: "u" + i,
                  content: "原文标记" + i + "这次我们约定周六见面。".repeat(15),
                  files: [],
                  createdAt: meta.createdAt + i * 1000,
                },
                {
                  role: "assistant",
                  id: "a" + i,
                  model: "deepseek-flash",
                  status: "done",
                  prefix: false,
                  stopReason: "end_turn",
                  blocks: [
                    { type: "text", text: "回复标记" + i + "没问题，到时候见！".repeat(12) },
                  ],
                  createdAt: meta.createdAt + i * 1000 + 1,
                },
              ]).flat(),
              compaction: {
                text: "已有手动摘要",
                msgIds: ["u0"],
                coveredTokens: 200,
                createdAt: 1700000000000,
              },
              contextExcluded: ["u13"],
            });
            t.objectStore("sessionSummaries").put({ ...meta, fileIds: [] });
            t.oncomplete = () => {
              db.close();
              ok();
            };
            t.onabort = no;
          };
        }),
    );
    version = newDist;
    await page.reload();
    await page.waitForTimeout(2100);
    const click = async (name) => page.getByRole("button", { name, exact: true }).first().click();
    await page.getByText("回归测试", { exact: true }).first().click();
    await page.waitForTimeout(400);
    const read = () =>
      page.evaluate(
        () =>
          new Promise((ok) => {
            let q = indexedDB.open("white-inter-chat");
            q.onsuccess = () => {
              const r = q.result.transaction("sessions").objectStore("sessions").get("s");
              r.onsuccess = () => ok(r.result);
            };
          }),
      );
    await click("对话参数");
    const input = page.locator("input[type=text]:visible").first();
    await input.fill("0.7");
    await input.press("Enter");
    await page.keyboard.press("Escape");
    await page.waitForTimeout(450);
    assert.equal((await read()).temperature, 0.7);
    console.log("temperature saved");
    await click("上下文");
    const estimated = () =>
      page
        .getByText(/下一轮输入预估/)
        .first()
        .evaluate((n) =>
          Number(n.nextElementSibling.firstElementChild.innerText.replaceAll(",", "")),
        );
    const sw = page.getByRole("switch", { name: "自动压缩", exact: true });
    assert((await sw.boundingBox()).width >= 48);
    await sw.click();
    await click("开启");
    assert.equal(await sw.getAttribute("aria-checked"), "true");
    await page.waitForTimeout(350);
    await sw.click();
    assert.equal(await sw.getAttribute("aria-checked"), "false");
    console.log("automatic switch ok");
    const before = await estimated();
    await page.getByText("开始压缩 10 轮").click();
    await page.waitForTimeout(900);
    const after = await estimated();
    console.log("input estimate", before, after);
    assert(before > after && after > 0);
    const result = await read();
    console.log("summary", result.compaction.text, posts.length);
    assert.equal(result.messages.length, 28);
    assert.equal(result.compaction.msgIds.length, 11);
    assert.match(result.compaction.text, /已有手动摘要[\s\S]*周六见面/);
    assert.equal(posts.length, 1);
    assert(!JSON.stringify(posts[0]).includes("已有手动摘要"));
    assert.equal(posts[0].model, "deepseek-flash");
    assert.equal(posts[0].temperature, undefined);
    assert.equal(posts[0].thinking.type, "disabled");
    await page.getByRole("button", { name: "关闭", exact: true }).last().click();
    await page.waitForTimeout(500);
    await page
      .getByRole("button", { name: /我的收藏/ })
      .first()
      .click();
    await page.locator("[role=dialog]").getByText("回归测试", { exact: false }).first().click();
    await page
      .getByText(/旧版分组/)
      .first()
      .click();
    await page.locator("summary").filter({ hasText: "收藏原话" }).first().waitFor();
    console.log("legacy groups ok");
    await page.keyboard.press("Escape");
    await page.waitForTimeout(450);
    await click("设置");
    assert.equal(await page.locator(".palette-options button").count(), 5);
    await page.locator(".palette-options button").nth(3).click();
    await page.waitForFunction(() => document.documentElement.dataset.palette === "nordic");
    await page
      .locator('input[accept*="image/png"][accept*="image/gif"]')
      .first()
      .setInputFiles(path.join(newDist, "icons/icon-inter-192.png"));
    await page.locator("body[data-gm-photo] img.gm-chat-photo").waitFor();
    console.log("palette + photo ok");
    await page.getByText("数据管理", { exact: true }).first().click();
    const wait = page.waitForEvent("download", { timeout: 6000 });
    await click("下载");
    const file = await wait;
    const archive = await file.path();
    console.log("export ok");
    await page.keyboard.press("Escape");
    await page.waitForTimeout(500);
    await click("切换模型");
    await page.getByText("Pro", { exact: true }).last().click();
    const send = async () => {
      const box = page.locator("textarea:visible").first();
      await box.fill("新消息");
      await box.press("Enter");
      await page.waitForTimeout(1000);
    };
    await send();
    const pro = posts.at(-1);
    assert.equal(pro.model, "deepseek-v4-pro");
    assert.equal(pro.temperature, 0.7);
    assert.deepEqual(pro.tools, []);
    assert(!pro.messages.some((m) => m.role === "latest_reminder"));
    assert.match(pro.system, /已有手动摘要[\s\S]*周六见面/);
    assert(!JSON.stringify(pro.messages).includes("原文标记13"));
    assert(!JSON.stringify(pro.messages).includes("原文标记0"));
    assert(JSON.stringify(pro.messages).includes("原文标记11"));
    console.log("pro request + saved summary + exclusions ok");
    await page.setViewportSize({ width: 375, height: 812 });
    await page.waitForTimeout(500);
    for (const name of ["对话参数", "上下文", "我的收藏"]) {
      let btn = page.getByRole("button", { name, exact: true }).first();
      await btn.waitFor();
      let b = await btn.boundingBox();
      assert(b.x >= 0 && b.x + b.width <= 375);
      await btn.click({ trial: true });
    }
    console.log("mobile header ok");
    await page.setViewportSize({ width: 1250, height: 810 });
    await page.evaluate(() => {
      localStorage.setItem("white-inter:api-source", "custom");
      localStorage.setItem("white-inter:api-base-url", "https://mock.invalid/v1");
      localStorage.setItem("white-inter:model", "custom-example");
    });
    await page.reload();
    await page.waitForTimeout(2100);
    await page.getByText("回归测试", { exact: true }).first().click();
    await page.locator("body[data-gm-photo] img.gm-chat-photo").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.palette), "nordic");
    await send();
    assert.equal(posts.at(-1).model, "custom-example");
    assert.equal(posts.at(-1).temperature, 0.7);
    await page.getByText("第三方正常", { exact: true }).first().waitFor();
    console.log("custom provider + persisted settings ok");
    await click("设置");
    await page.getByText("数据管理", { exact: true }).first().click();
    await page.locator('input[accept*=".zip"]').first().setInputFiles(archive);
    await click("确认导入");
    await page.waitForTimeout(1300);
    const restored = await read();
    assert.equal(restored.messages.length, 28);
    const content = (m) => (m.role === "user" ? m.content : m.blocks[0].text);
    assert.deepEqual(restored.messages.map(content), result.messages.map(content));
    assert.equal(restored.messages[0].content, "原文标记0" + "这次我们约定周六见面。".repeat(15));
    assert.equal(
      restored.messages.at(-1).blocks[0].text,
      "回复标记13" + "没问题，到时候见！".repeat(12),
    );
    console.log("ZIP reimport ok");
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
