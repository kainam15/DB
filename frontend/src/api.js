// 公共请求模块：统一添加 /api 前缀、认证令牌并解析 JSON 与错误响应。
import { reactive } from 'vue'

export const DEFAULT_PAGE_SIZE = 20

// App.vue 注入令牌与登录失效回调，页面通过 props.api 发起请求。
export function createApi(getToken, onUnauthorized) {
  return async (path, method = 'GET', body) => {
    const token = getToken()
    const headers = { Accept: 'application/json' }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`
    let response
    try {
      response = await fetch(`/api${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
    } catch {
      throw new Error('无法连接服务，请检查网络后重试')
    }
    const data = await response.json().catch(() => null)
    if (response.status === 401 && token && getToken() === token) onUnauthorized()
    if (!response.ok) {
      const detail = data?.detail
      if (typeof detail === 'string') throw new Error(detail)
      if (response.status === 422) throw new Error('输入格式或范围有误，请检查表单')
      throw new Error(`请求失败（${response.status}）`)
    }
    if (data === null) throw new Error('服务返回了无效的数据')
    return data
  }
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
