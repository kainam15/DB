import { computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, reactive, ref, shallowRef, toValue, watch } from 'vue'
import { DEFAULT_PAGE_SIZE, query } from './api.js'

// 读取会话缓存，保留上次展示的结果，仅允许当前路径和版本的响应更新页面。
export function useGet(api, path, initial = null) {
  const data = shallowRef(initial)
  const shownPath = ref(null)
  const state = reactive({ loading: false, error: '', hasData: false })
  const key = computed(() => toValue(path))
  const revision = computed(() => api.revision(key.value))
  const current = computed(() => shownPath.value === key.value ? data.value : null)
  let active = false
  let pending = null

  function show(value, path) {
    shownPath.value = path
    data.value = value
    state.hasData = true
  }

  function cancel() {
    pending?.controller.abort()
    pending = null
    state.loading = false
  }

  async function load(reload = false) {
    if (!active) return
    const path = key.value
    const version = revision.value
    if (pending && pending.path === path && pending.version === version) return
    cancel()
    state.error = ''
    if (!path) return
    const cached = reload ? undefined : api.peek(path)
    if (cached !== undefined) {
      show(cached, path)
      return
    }

    const request = { path, version, controller: new AbortController() }
    pending = request
    state.loading = true
    const isCurrent = () => active && pending === request && key.value === path && revision.value === version
    try {
      const value = await api.get(path, { reload, signal: request.controller.signal })
      if (isCurrent()) show(value, path)
    } catch (error) {
      if (isCurrent() && error.name !== 'AbortError') state.error = error.message
    } finally {
      if (pending === request) {
        pending = null
        state.loading = false
      }
    }
  }

  function activate() {
    if (active) return
    active = true
    void load()
  }

  function deactivate() {
    active = false
    cancel()
  }

  watch([key, revision], () => load())
  onMounted(activate)
  onActivated(activate)
  onDeactivated(deactivate)
  onBeforeUnmount(deactivate)
  return { data, current, state, refresh: () => load(true) }
}

export function usePagedList(api, path, filters, size = DEFAULT_PAGE_SIZE) {
  const page = ref(1)
  const result = shallowRef({ items: [], page: 1, size, total: 0 })
  const { data, current, state, refresh } = useGet(api, () => {
    const params = toValue(filters)
    return params && `${path}?${query({ ...params, page: page.value, size })}`
  })
  watch(data, value => {
    const last = value.total == null ? value.page : Math.max(1, Math.ceil(value.total / size))
    if (value.page > last) page.value = last
    else result.value = value
  })
  return { result, current, state, page, refresh }
}
