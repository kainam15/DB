import assert from 'node:assert/strict'
import test from 'node:test'
import { createApi } from '../src/api.js'

function deferredFetch(t) {
  const calls = []
  t.mock.method(globalThis, 'fetch', (path, options) => new Promise(resolve => {
    calls.push({
      path,
      ...options,
      respond: (data, status = 200) => resolve(Response.json(data, { status })),
    })
  }))
  return calls
}

test('相同并发 GET 只发送一次，参数顺序不影响去重', async t => {
  const calls = deferredFetch(t)
  const api = createApi(() => 'token')
  const first = api('/books?page=1&size=20')
  const second = api('/books?size=20&page=1')
  assert.equal(calls.length, 1)
  calls[0].respond([])
  assert.deepEqual(await Promise.all([first, second]), [[], []])
  assert.deepEqual(await api('/books?page=1&size=20'), [])
  assert.equal(calls.length, 1)
})

test('仅在最后一个调用者离开时取消网络请求，并丢弃已取消的晚到响应', async t => {
  const calls = deferredFetch(t)
  const api = createApi(() => 'token')
  const first = new AbortController()
  const second = new AbortController()
  const a = api.get('/copies', { signal: first.signal })
  const b = api.get('/copies', { signal: second.signal })
  first.abort()
  await assert.rejects(a, { name: 'AbortError' })
  assert.equal(calls[0].signal.aborted, false)
  second.abort()
  await assert.rejects(b, { name: 'AbortError' })
  assert.equal(calls[0].signal.aborted, true)

  const current = api('/copies')
  calls[1].respond([{ status: 'borrowed' }])
  const records = await current
  calls[0].respond([{ status: 'available' }])
  assert.deepEqual(await api('/copies'), records)
  assert.equal(calls.length, 2)
})

test('流通写入使相关缓存失效，旧会话的 401 不影响下一次登录', async t => {
  const calls = deferredFetch(t)
  let expired = 0
  const api = createApi(() => 'same-token', () => expired++)
  const categories = api('/categories')
  calls[0].respond([1])
  await categories
  const stale = api('/books')
  const rejected = assert.rejects(stale, { name: 'AbortError' })
  const write = api('/loans/1/return', 'POST')
  calls[2].respond({ id: 1 })
  await write
  await rejected
  assert.equal(calls[1].signal.aborted, true)
  assert.deepEqual(await api('/categories'), [1])

  const current = api('/books')
  calls[3].respond([2])
  assert.deepEqual(await current, [2])
  const oldSession = api('/rules')
  const cleared = assert.rejects(oldSession, { name: 'AbortError' })
  api.clear()
  calls[4].respond({ detail: '请先登录' }, 401)
  calls[1].respond([0])
  await cleared
  const nextSession = api('/books')
  calls[5].respond([3])
  assert.deepEqual(await nextSession, [3])
  assert.equal(expired, 0)
})

test('基础规则查询可跨页面共享，流通数据先过期', async t => {
  const calls = deferredFetch(t)
  let now = Date.now()
  t.mock.method(Date, 'now', () => now)
  const api = createApi(() => 'token')
  const page = new AbortController()
  const left = api.get('/rules', { signal: page.signal })
  page.abort()
  await assert.rejects(left, { name: 'AbortError' })
  assert.equal(calls[0].signal.aborted, false)
  const rules = api('/rules')
  calls[0].respond({ max_books: 5 })
  await rules
  const books = api('/books')
  calls[1].respond([1])
  await books
  now += 15_001
  assert.deepEqual(await api('/rules'), { max_books: 5 })
  const later = api('/books')
  calls[2].respond([2])
  assert.deepEqual(await later, [2])
  assert.equal(calls.length, 3)
})
