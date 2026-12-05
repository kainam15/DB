// 公共请求模块：统一添加 /api 前缀、认证令牌并解析 JSON 与错误响应。
import { reactive } from 'vue'

export const DEFAULT_PAGE_SIZE = 20

// 有库存、当前借阅状态和审计记录的页面在短时切换中复用数据。
const CACHE_TTL = {
  books: 15_000, copies: 15_000, loans: 15_000, reservations: 15_000,
  stats: 30_000, 'audit-logs': 15_000, readers: 60_000, rules: 120_000, categories: 300_000,
}
const CACHE_LIMIT = 160
const SHARED_LOOKUPS = new Set(['/categories', '/rules'])
const INVALIDATES = {
  loans: ['loans', 'copies', 'books', 'reservations', 'stats'],
  books: ['books', 'copies', 'loans', 'reservations', 'stats'],
  copies: ['copies', 'books', 'loans', 'stats'],
  readers: ['readers', 'loans', 'reservations'],
  reservations: ['reservations'],
  categories: ['categories', 'books'],
  rules: ['rules'],
}

function resourceOf(path) {
  return path.slice(1).split(/[/?]/, 1)[0]
}

function cacheKey(path) {
  const separator = path.indexOf('?')
  if (separator === -1) return path
  const name = path.slice(0, separator)
  const params = new URLSearchParams(path.slice(separator + 1))
  params.sort()
  return params.size ? `${name}?${params}` : name
}

// App.vue 注入令牌与登录失效回调，页面通过 props.api 发起请求。
export function createApi(getToken, onUnauthorized) {
  const cache = new Map()
  const pending = new Map()
  const revisions = reactive({})
  let sessionVersion = 0

  async function request(path, method, body, signal) {
    const token = getToken()
    const version = sessionVersion
    const headers = { Accept: 'application/json' }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`
    let response
    try {
      response = await fetch(`/api${path}`, {
        method, headers, signal, cache: 'no-store',
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    } catch {
      signal?.throwIfAborted()
      throw new Error('无法连接服务，请检查网络后重试')
    }
    const data = await response.json().catch(() => null)
    signal?.throwIfAborted()
    if (version !== sessionVersion) throw new DOMException('会话已结束', 'AbortError')
    if (response.status === 401 && token && getToken() === token) onUnauthorized?.()
    if (!response.ok) {
      const detail = data?.detail
      if (typeof detail === 'string') throw new Error(detail)
      if (response.status === 422) throw new Error('输入格式或范围有误，请检查表单')
      throw new Error(`请求失败（${response.status}）`)
    }
    if (data === null) throw new Error('服务返回了无效的数据')
    return data
  }

  function cached(key) {
    const entry = cache.get(key)
    if (!entry) return
    cache.delete(key)
    if (entry.expires <= Date.now()) return
    // 访问频繁的键留在尾部，优先淘汰较早使用的搜索结果。
    cache.set(key, entry)
    return entry.data
  }

  function stop(key) {
    const flight = pending.get(key)
    pending.delete(key)
    flight.controller.abort()
    for (const settle of flight.listeners) settle(false, flight.controller.signal.reason)
  }

  function start(key) {
    const flight = { controller: new AbortController(), listeners: new Set() }
    pending.set(key, flight)
    function finish(succeeded, value) {
      if (pending.get(key) !== flight) return
      pending.delete(key)
      const ttl = CACHE_TTL[resourceOf(key)]
      if (succeeded && ttl) {
        cache.delete(key)
        cache.set(key, { data: value, expires: Date.now() + ttl })
        if (cache.size > CACHE_LIMIT) cache.delete(cache.keys().next().value)
      }
      for (const settle of flight.listeners) settle(succeeded, value)
    }
    void request(key, 'GET', undefined, flight.controller.signal)
      .then(data => finish(true, data), error => finish(false, error))
    return flight
  }

  async function get(path, { signal, reload = false } = {}) {
    signal?.throwIfAborted()
    const key = cacheKey(path)
    const existing = pending.get(key)
    if (!existing && !reload) {
      const data = cached(key)
      if (data !== undefined) return data
    }
    const flight = existing ?? start(key)
    return new Promise((resolve, reject) => {
      function settle(succeeded, value) {
        flight.listeners.delete(settle)
        signal?.removeEventListener('abort', cancel)
        if (succeeded) resolve(value)
        else reject(value)
      }
      function cancel() {
        settle(false, signal.reason)
        if (!flight.listeners.size && !SHARED_LOOKUPS.has(key) && pending.get(key) === flight) stop(key)
      }
      flight.listeners.add(settle)
      signal?.addEventListener('abort', cancel, { once: true })
      if (signal?.aborted) cancel()
    })
  }

  function invalidate(resources) {
    for (const key of cache.keys()) if (resources.includes(resourceOf(key))) cache.delete(key)
    for (const key of pending.keys()) if (resources.includes(resourceOf(key))) stop(key)
    for (const resource of resources) revisions[resource] = (revisions[resource] ?? 0) + 1
  }

  async function api(path, method = 'GET', body) {
    if (method === 'GET') return get(path)
    const version = sessionVersion
    const data = await request(path, method, body)
    const resources = INVALIDATES[resourceOf(path)]
    if (resources && version === sessionVersion) invalidate([...resources, 'audit-logs'])
    return data
  }

  api.get = get
  api.peek = path => {
    const key = cacheKey(path)
    return pending.has(key) ? undefined : cached(key)
  }
  api.revision = path => path ? revisions[resourceOf(path)] ?? 0 : 0
  api.clear = () => {
    sessionVersion++
    cache.clear()
    for (const key of pending.keys()) stop(key)
  }
  return api
}

// 管理加载、成功与错误状态；请求执行期间避免重复提交。
export function useRequest() {
  const state = reactive({ loading: false, error: '', notice: '' })
  async function run(operation, notice = '') {
    if (state.loading) return
    Object.assign(state, { loading: true, error: '', notice: '' })
    try {
      await operation()
      state.notice = notice
    } catch (error) {
      state.error = error.message
    } finally {
      state.loading = false
    }
  }
  return { state, run }
}

// 把非空筛选条件转换为 URL 查询参数。
export function query(params) {
  const values = Object.entries(params).filter(([, value]) => value !== '' && value != null)
  return new URLSearchParams(values).toString()
}

export function displayDate(value) {
  return value ? String(value).replace('T', ' ').slice(0, 19) : '—'
}
