import assert from 'node:assert/strict'
import { createRequire } from 'node:module'
import { appendFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import { setTimeout as pause } from 'node:timers/promises'

const require = createRequire(new URL('../.local/tab-benchmark/package.json', import.meta.url))
const { chromium } = require('playwright')
const [base, size, report, mode] = process.argv.slice(2)
const tabs = ['借阅管理', '预约记录', '图书检索', '读者账号']
const warmTabs = ['图书与馆藏', '借阅规则', '流通统计', '审计日志', ...tabs]
const browser = await chromium.launch({ channel: 'chrome', headless: true })

function percentile(values, fraction) {
  const ordered = [...values].sort((a, b) => a - b)
  return ordered[Math.ceil(ordered.length * fraction) - 1]
}

async function saveTrace(client, path) {
  const done = new Promise(resolve => client.once('Tracing.tracingComplete', resolve))
  await client.send('Tracing.end')
  const { stream } = await done
  try {
    for (;;) {
      const { data, base64Encoded, eof } = await client.send('IO.read', { handle: stream, size: 1048576 })
      await appendFile(path, Buffer.from(data, base64Encoded ? 'base64' : 'utf8'))
      if (eof) break
    }
  } finally {
    await client.send('IO.close', { handle: stream })
  }
}

async function login(page, username) {
  await page.getByLabel('用户名').fill(username)
  await page.getByLabel('密码', { exact: true }).fill('demo1234')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.getByRole('navigation').waitFor()
}

async function verify(page, show, settle, requests, memory) {
  const button = name => page.getByRole('button', { name, exact: true })
  const row = text => page.getByRole('row').filter({ hasText: text })
  const text = (label, parent = page) => parent.getByText(label, { exact: true })
  const keyword = page.getByLabel('关键词', { exact: true })
  const demoBook = row('计算机网络')

  await show('图书检索')
  await keyword.fill('模拟第')
  await button('搜索').click()
  await button('下一页').click()
  await settle()
  await text('第 2 页').waitFor()
  await keyword.fill('保留未提交的搜索词')
  await show('借阅管理')
  await show('图书检索')
  assert.equal(await keyword.inputValue(), '保留未提交的搜索词')
  await text('第 2 页').waitFor()

  const oldQuery = url => url.pathname === '/api/books' && url.searchParams.get('q') === '过期查询'
  await page.route(oldQuery, async route => {
    await pause(600)
    await route.fulfill({ json: [] }).catch(() => {})
  })
  const started = page.waitForRequest(request => oldQuery(new URL(request.url())))
  await keyword.fill('过期查询')
  await button('搜索').click()
  await started
  await keyword.fill('计算机网络')
  await button('搜索').click()
  await text('2 / 2', demoBook).waitFor()
  await pause(650)
  await page.unroute(oldQuery)
  assert.ok(requests.some(entry => oldQuery(new URL(entry.path, 'http://127.0.0.1')) && entry.canceled))
  await text('2 / 2', demoBook).waitFor()

  const leaveQuery = url => url.pathname === '/api/books' && url.searchParams.get('q') === '离开页面'
  await page.route(leaveQuery, async route => {
    await pause(600)
    await route.fulfill({ json: [] }).catch(() => {})
  })
  const leaving = page.waitForRequest(request => leaveQuery(new URL(request.url())))
  await keyword.fill('离开页面')
  await button('搜索').click()
  await leaving
  await show('借阅规则')
  await settle()
  assert.ok(requests.some(entry => leaveQuery(new URL(entry.path, 'http://127.0.0.1')) && entry.canceled))
  await page.unroute(leaveQuery)

  const rule = page.getByLabel('每人最大借阅数量')
  const original = await rule.inputValue()
  await show('借阅管理')
  await page.getByText(`每人最多借 ${original} 本`, { exact: false }).waitFor()
  await show('借阅规则')
  await rule.fill('12')
  await show('图书与馆藏')
  await demoBook.getByRole('button', { name: '编辑与馆藏' }).click()
  await text('在馆', row('B001')).waitFor()
  await page.getByLabel('出版社').fill('标签页保留测试')
  await show('借阅规则')
  assert.equal(await rule.inputValue(), '12')
  await button('保存规则').click()
  await text('借阅规则已更新').waitFor()
  await show('借阅管理')
  await page.getByText('每人最多借 12 本', { exact: false }).waitFor()
  await show('借阅规则')
  await rule.fill(original)
  await button('保存规则').click()
  await text('借阅规则已更新').waitFor()
  await show('图书与馆藏')
  assert.equal(await page.getByLabel('出版社').inputValue(), '标签页保留测试')
  await show('图书检索')
  await keyword.fill('计算机网络')
  await button('搜索').click()
  await text('2 / 2', demoBook).waitFor()

  await show('借阅管理')
  assert.equal(await page.getByRole('navigation').getByRole('button', { name: '办理借还', exact: true }).count(), 0)
  assert.equal(await page.getByRole('navigation').getByRole('button', { name: '借阅记录', exact: true }).count(), 0)
  assert.equal(await button('全部记录').getAttribute('aria-pressed'), 'true')
  await button('办理借阅 ＋').click()
  const reader = page.getByRole('button', { name: /^借书读者/ })
  const copy = page.getByRole('button', { name: /^在架馆藏/ })
  await reader.click()
  await page.getByLabel('搜索借书读者').fill('student')
  await page.getByRole('button', { name: /（student）$/ }).click()
  await copy.click()
  await page.getByLabel('搜索在架馆藏').fill('B001')
  await button('B001 · 计算机网络').waitFor()
  await page.screenshot({ path: join(report, 'copy-picker.png') })
  await button('B001 · 计算机网络').click()
  await show('图书检索')
  await show('借阅管理')
  assert.match(await reader.innerText(), /student/)
  assert.match(await copy.innerText(), /B001/)
  await button('办理借书').click()
  await text('借阅成功').waitFor()
  await row('B001').waitFor()

  await show('图书检索')
  await text('1 / 2', demoBook).waitFor()
  await show('图书与馆藏')
  await text('借出', row('B001')).waitFor()

  await show('借阅管理')
  const due = await row('B001').getByRole('cell').nth(3).innerText()
  await row('B001').getByRole('button', { name: '续借' }).click()
  await text('续借成功').waitFor()
  await settle()
  assert.notEqual(await row('B001').getByRole('cell').nth(3).innerText(), due)

  await show('读者账号')
  await page.getByLabel('检索读者').fill('student')
  await button('搜索').click()
  await page.getByRole('row').filter({ has: text('student') }).getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('姓名', { exact: true }).fill('验收改名读者')
  await button('保存').click()
  await text('验收改名读者', row('student')).waitFor()
  await show('借阅管理')
  await text('验收改名读者', row('B001')).waitFor()
  await row('B001').getByRole('button', { name: '归还' }).click()
  await text('归还成功').waitFor()
  await text('已归还', row('B001')).waitFor()
  await button('已归还').click()
  await settle()
  await row('B001').waitFor()
  assert.equal(await button('已归还').getAttribute('aria-pressed'), 'true')
  await button('未归还').click()
  await settle()
  assert.equal(await row('B001').count(), 0)
  await button('全部记录').click()
  await show('图书检索')
  await text('2 / 2', demoBook).waitFor()
  await show('图书与馆藏')
  await text('在馆', row('B001')).waitFor()
  await row('B001').getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('存放位置').fill('验收书架')
  await button('保存馆藏').click()
  await text('验收书架', row('B001')).waitFor()

  const renamedBook = '计算机网络验收'
  await page.getByLabel('书名', { exact: true }).fill(renamedBook)
  await button('保存图书').click()
  await text('图书已保存').waitFor()
  await show('图书检索')
  await text(renamedBook, demoBook).waitFor()

  const beforeLogout = await memory()
  await button('退出登录').click()
  await button('登录').waitFor()
  await settle()
  const afterClick = await memory()
  // 新的定位器动作会释放 Playwright 和 Blink 对上一个目标的引用。
  await page.getByRole('heading', { name: '校园图书借阅管理系统', exact: true }).hover()
  const afterLogout = await memory()
  assert.ok(afterLogout.nodes < beforeLogout.nodes, JSON.stringify({ beforeLogout, afterLogout }))
  await login(page, 'student')
  assert.equal(await keyword.inputValue(), '')
  assert.equal(await page.getByRole('navigation').getByRole('button').count(), 3)
  await show('借阅记录')
  assert.equal(await button('办理借阅 ＋').count(), 0)
  assert.equal(await button('归还').count(), 0)
  await show('预约记录')
  await text('暂无预约').waitFor()
  await show('图书检索')
  await demoBook.getByRole('button', { name: '预约' }).click()
  await text(`已预约《${renamedBook}》`).waitFor()
  await show('预约记录')
  await demoBook.getByRole('button', { name: '取消预约' }).click()
  await text('暂无预约').waitFor()
  return { beforeLogout, afterClick, afterLogout, canceledGets: requests.filter(entry => entry.canceled).length }
}

try {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } })
  const page = await context.newPage()
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const client = await context.newCDPSession(page)
  const requests = []
  const pending = new Map()
  let peakPending = 0
  await client.send('Network.enable')
  await client.send('Network.setCacheDisabled', { cacheDisabled: true })
  await client.send('Performance.enable')
  client.on('Network.requestWillBeSent', ({ requestId, request, timestamp }) => {
    if (request.method !== 'GET' || !request.url.startsWith(base + '/api/')) return
    const entry = { path: request.url.slice(base.length), start: timestamp }
    pending.set(requestId, entry)
    requests.push(entry)
    peakPending = Math.max(peakPending, pending.size)
  })
  client.on('Network.responseReceived', ({ requestId, response }) => {
    if (pending.has(requestId)) pending.get(requestId).status = response.status
  })
  client.on('Network.loadingFinished', ({ requestId, encodedDataLength, timestamp }) => {
    const entry = pending.get(requestId)
    if (!entry) return
    entry.bytes = encodedDataLength
    entry.ms = (timestamp - entry.start) * 1000
    pending.delete(requestId)
  })
  client.on('Network.loadingFailed', ({ requestId, canceled, errorText }) => {
    const entry = pending.get(requestId)
    if (!entry) return
    entry.failure = errorText
    entry.canceled = canceled
    pending.delete(requestId)
  })

  async function settle() {
    const deadline = performance.now() + 90_000
    while (performance.now() < deadline) {
      await pause(70)
      if (pending.size === 0) {
        await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'))
        if (pending.size === 0) return
      }
    }
    throw new Error('Chrome Network 仍有未完成的 GET')
  }

  async function show(name) {
    await page.getByRole('navigation').getByRole('button', { name, exact: true }).click()
    await page.getByRole('heading', { name, level: 1, exact: true }).waitFor()
  }

  async function memory() {
    await client.send('HeapProfiler.collectGarbage')
    const { usedSize } = await client.send('Runtime.getHeapUsage')
    return { heapBytes: usedSize, ...await client.send('Memory.getDOMCounters') }
  }

  async function metrics() {
    const { metrics } = await client.send('Performance.getMetrics')
    return Object.fromEntries(metrics.map(({ name, value }) => [name, value]))
  }

  async function switchTabs(trace = false) {
    requests.length = 0
    peakPending = 0
    if (trace) {
      await client.send('Tracing.start', {
        transferMode: 'ReturnAsStream', categories: 'devtools.timeline,blink.user_timing,toplevel',
      })
    }
    const before = await metrics()
    const timings = await page.evaluate(async ({ tabs, count }) => {
      const timings = []
      const menu = [...document.querySelectorAll('nav button')]
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve))
      for (let i = 0; i < count; i++) {
        const name = tabs[i % tabs.length]
        const start = performance.now()
        menu.find(button => button.textContent.trim() === name).click()
        await frame()
        await frame()
        if (document.querySelector('main h1')?.textContent !== name) throw new Error(name)
        timings.push(performance.now() - start)
      }
      return timings
    }, { tabs, count: 100 })
    const drainStart = performance.now()
    await settle()
    const drainMs = performance.now() - drainStart
    const after = await metrics()
    if (trace) await saveTrace(client, join(report, `chrome-${size}.json`))
    const mainThreadMs = Object.fromEntries(
      ['TaskDuration', 'ScriptDuration', 'LayoutDuration', 'RecalcStyleDuration']
        .map(name => [name, (after[name] - before[name]) * 1000]),
    )
    return {
      p95Ms: percentile(timings, 0.95), maxMs: Math.max(...timings), timings, mainThreadMs,
      peakPending, drainMs, network: [...requests], memory: await memory(),
    }
  }

  await page.goto(base)
  await login(page, 'admin')
  if (mode === '--verify') {
    const verification = await verify(page, show, settle, requests, memory)
    await writeFile(join(report, 'verification.json'), JSON.stringify(verification, null, 2))
    console.log('PASS: 标签状态、取消 GET、忽略旧结果、借出续借归还、库存、书目读者规则更新、退出和预约')
  } else {
    for (const name of warmTabs) {
      await show(name)
      await settle()
    }
    const warm = { network: [...requests], memory: await memory() }
    const first = await switchTabs(true)
    const second = await switchTabs()
    const result = { chrome: browser.version(), size: Number(size), warm, first, second, errors }
    await writeFile(join(report, `tabs-${size}.json`), JSON.stringify(result, null, 2))
    console.log(JSON.stringify({
      size, p95Ms: first.p95Ms, get: first.network.length, peakPending: first.peakPending, drainMs: first.drainMs,
      mainThreadMs: first.mainThreadMs.TaskDuration, heap: [warm, first, second].map(row => row.memory.heapBytes),
      nodes: [warm, first, second].map(row => row.memory.nodes), errors,
    }))
  }
  assert.deepEqual(errors, [])
} finally {
  await browser.close()
}
