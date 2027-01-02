// Run against the same two builds as upgrade.cjs, with no request routing.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const http = require('node:http')
const os = require('node:os')
const path = require('node:path')
const { chromium } = require('playwright')
const [oldDir, newDir] = process.argv.slice(2).map(dir => path.resolve(dir))
const prefix = '/DS-White-Inter/'
const legacy = 'white-inter-pwa-inter-v3.2.1'
const current = 'white-inter-pwa-inter-v3.3.1-favorites'
const other = 'ibw1-white-inter-pwa-inter-v3.3.1-favorites'
const favorite = 'white:inter:reply-favorites:v1'
const groups = 'white:inter:reply-favorite-groups:v1'
const types = { '.js': 'text/javascript', '.css': 'text/css', '.html': 'text/html',
  '.png': 'image/png', '.svg': 'image/svg+xml', '.webmanifest': 'application/manifest+json' }

async function until(page, predicate, arg, label) {
  const start = Date.now()
  while (Date.now() - start < 45000) {
    if (await page.evaluate(predicate, arg)) return
    await new Promise(resolve => setTimeout(resolve, 100))
  }
  throw Error('Timeout: ' + label + ' ' + JSON.stringify(await page.evaluate(() => caches.keys())))
}

async function data(page, seed = false) {
  return page.evaluate(async ({ seed, favorite, groups }) => {
    const db = await new Promise((resolve, reject) => {
      const req = indexedDB.open('white-inter-chat')
      req.onerror = () => reject(req.error)
      req.onsuccess = () => resolve(req.result)
    })
    try {
      const stores = ['sessions', 'sessionSummaries']
      const tx = db.transaction(stores, seed ? 'readwrite' : 'readonly')
      const done = new Promise((resolve, reject) => {
        tx.oncomplete = resolve
        tx.onabort = () => reject(tx.error)
      })
      if (seed) {
        const meta = { id: 's', title: '离线迁移记录', createdAt: 1700000000000, updatedAt: 1700000000100 }
        tx.objectStore('sessions').put({ ...meta, temperature: 0.7, messages: [
          { role: 'user', id: 'u', content: '约定周六见面', files: [], createdAt: meta.createdAt },
          { role: 'assistant', id: 'a', model: 'deepseek-flash', status: 'done', prefix: false,
            stopReason: 'end_turn', blocks: [{ type: 'text', text: '好的，周六见' }], createdAt: meta.updatedAt }
        ], contextExcluded: ['u'], compaction: { text: '已有手动摘要', msgIds: ['u'], coveredTokens: 4, createdAt: meta.updatedAt } })
        tx.objectStore('sessionSummaries').put({ ...meta, fileIds: [] })
        localStorage.setItem(favorite, JSON.stringify([{ sessionId: 's', messageId: 'a', title: meta.title, text: '好的，周六见', savedAt: 1 }]))
        localStorage.setItem(groups, JSON.stringify({ folders: [{ sessionId: 's', id: 'g', name: '旧版分组', title: meta.title }],
          placements: [{ sessionId: 's', messageId: 'a', groupId: 'g' }] }))
      }
      const reads = stores.map(name => tx.objectStore(name).get('s'))
      await done
      return [...reads.map(r => r.result), ...[favorite, groups].map(k => JSON.parse(localStorage.getItem(k)))]
    } finally { db.close() }
  }, { seed, favorite, groups })
}

async function main() {
  let dir = oldDir
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, 'http://localhost')
    if (url.pathname === '/seed') return res.writeHead(200, { 'Content-Type': 'text/html' }).end('<title>fixture</title>')
    const file = path.resolve(dir, url.pathname.slice(prefix.length) || 'index.html')
    if (!url.pathname.startsWith(prefix) || !file.startsWith(dir + path.sep) || !fs.statSync(file, { throwIfNoEntry: false })?.isFile())
      return res.writeHead(404).end()
    res.writeHead(200, { 'Cache-Control': 'no-store', 'Content-Type': types[path.extname(file)] || 'application/octet-stream' })
    res.end(fs.readFileSync(file))
  })
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'inter-pwa-'))
  const start = offline => chromium.launchPersistentContext(profile, {
    executablePath: process.env.CHROMIUM_PATH, serviceWorkers: 'allow', locale: 'zh-CN', offline,
    args: ['--no-proxy-server', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
  })
  let context
  try {
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
    const root = 'http://127.0.0.1:' + server.address().port + prefix
    const script = folder => new URL(fs.readFileSync(path.join(folder, 'index.html'), 'utf8')
      .match(/src="([^"]*static\/js\/main\.[^"]+\.js)"/)[1], root).href
    const entry = script(newDir)
    assert.notEqual(entry, script(oldDir))
    context = await start(false)
    const page = await context.newPage()
    await page.goto(new URL('/seed', root).href)
    await page.evaluate(async ({ other, entry }) => {
      for (const [k, v] of Object.entries({ 'intro-ack': '1', 'api-key': 'test-only', locale: 'zh-CN' }))
        localStorage.setItem('white-inter:' + k, v)
      // Earlier cache wins an unscoped caches.match, even for an identical URL.
      await (await caches.open(other)).put(entry, new Response('/* foreign app */'))
    }, { other, entry })
    assert.equal((await page.goto(root)).fromServiceWorker(), false)
    await until(page, async ({ root, legacy }) => {
      const sw = navigator.serviceWorker
      const reg = await sw.getRegistration()
      return reg?.scope === root && reg.active?.state === 'activated' && reg.active === sw.controller &&
        reg.active.scriptURL === root + 'sw.js' && !!await caches.match(root + 'index.html', { cacheName: legacy }) &&
        (await indexedDB.databases()).some(db => db.name === 'white-inter-chat')
    }, { root, legacy }, '3.2.1 control')
    const before = await data(page, true)
    assert.equal(before[0].messages.length, 2)
    const old = await page.evaluateHandle('navigator.serviceWorker.controller')
    dir = newDir
    await page.evaluate(async () => { await (await navigator.serviceWorker.getRegistration()).update() })
    await until(page, async ({ old, root, legacy, current, entry }) => {
      const sw = navigator.serviceWorker
      const reg = await sw.getRegistration()
      if (reg?.scope !== root || reg.active === old || reg.active?.state !== 'activated' ||
          reg.active !== sw.controller || await caches.has(legacy)) return false
      const doc = await caches.match(root + 'index.html', { cacheName: current })
      return doc && (await doc.text()).includes(entry.slice(root.length)) &&
        !!await caches.match(entry, { cacheName: current })
    }, { old, root, legacy, current, entry }, 'replacement controller and 3.3.1 cache')
    await old.dispose()
    assert.deepEqual(await data(page), before)
    console.log('PASS replaced controller, migrated shell and retired 3.2.1 cache')
    await context.close()
    server.close()
    server.closeAllConnections()
    context = await start(true)
    const reboot = await context.newPage()
    const response = await reboot.goto(root)
    assert(response.ok() && response.fromServiceWorker())
    assert.equal(await reboot.evaluate(() => navigator.onLine), false)
    const result = await reboot.evaluate(async ({ current, legacy, other, entry }) => {
      const expected = await caches.match(entry, { cacheName: current })
      const foreign = await caches.match(entry, { cacheName: other })
      return [navigator.serviceWorker.controller?.scriptURL, await caches.has(legacy),
        await foreign?.text(), await (await fetch(entry)).text() === await expected.text()]
    }, { current, legacy, other, entry })
    assert.deepEqual(result, [root + 'sw.js', false, '/* foreign app */', true])
    await reboot.getByText('离线迁移记录', { exact: true }).first().waitFor()
    assert.deepEqual(await data(reboot), before)
    console.log('PASS offline Chromium restart, isolated script, sessions, summary, settings and grouped favorites')
  } finally {
    server.close()
    await context?.close()
    fs.rmSync(profile, { recursive: true, force: true })
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
