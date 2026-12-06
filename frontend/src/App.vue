<script setup>
import { computed, ref } from 'vue'
import { createApi } from './api.js'
import AuditPage from './pages/AuditPage.vue'
import BooksPage from './pages/BooksPage.vue'
import CatalogPage from './pages/CatalogPage.vue'
import LoginPage from './pages/LoginPage.vue'
import LoansPage from './pages/LoansPage.vue'
import ReadersPage from './pages/ReadersPage.vue'
import ReservationsPage from './pages/ReservationsPage.vue'
import RulesPage from './pages/RulesPage.vue'
import StatsPage from './pages/StatsPage.vue'

// 根组件维护登录状态、当前菜单和共享 API；各业务页面通过 props 接收它们。
const sessionKey = 'campus-library-session'
const session = ref(readSession())
const sessionMessage = ref('')
const tab = ref('books')
const isAdmin = computed(() => session.value?.user.role === 'admin')
const api = createApi(() => session.value?.token, () => {
  sessionMessage.value = '登录状态已失效，请重新登录'
  setSession(null)
})
// 菜单名称与页面组件的对应表；管理员和读者显示不同的菜单。
const pages = {
  books: ['图书检索', BooksPage],
  loans: ['借阅记录', LoansPage],
  reservations: ['预约记录', ReservationsPage],
  catalog: ['图书与馆藏', CatalogPage],
  readers: ['读者账号', ReadersPage],
  rules: ['借阅规则', RulesPage],
  stats: ['流通统计', StatsPage],
  audit: ['审计日志', AuditPage],
}
const menu = computed(() => isAdmin.value ? Object.keys(pages) : ['books', 'loans', 'reservations'])

function pageTitle(key) {
  return key === 'loans' && isAdmin.value ? '借阅管理' : pages[key][0]
}

// 同一浏览器标签页刷新时，从 sessionStorage 恢复登录状态。
function readSession() {
  try {
    const value = JSON.parse(sessionStorage.getItem(sessionKey))
    if (typeof value?.token === 'string' && typeof value.user?.name === 'string'
        && ['admin', 'reader'].includes(value.user.role)) return value
  } catch {
    // 浏览器禁用存储时仍可在页面内登录。
  }
  return null
}

function setSession(value) {
  api.clear()
  session.value = value
  try {
    if (value) sessionStorage.setItem(sessionKey, JSON.stringify(value))
    else sessionStorage.removeItem(sessionKey)
  } catch {
    // 存储不可用时仍保留页面内的会话状态。
  }
}

function signedIn(value) {
  setSession(value)
  sessionMessage.value = ''
  tab.value = 'books'
}
</script>

<template>
  <LoginPage v-if="!session" :api="api" :message="sessionMessage" @signed-in="signedIn" />
  <div v-else class="layout">
    <aside>
      <div class="brand">校园图书馆</div>
      <nav aria-label="功能菜单">
        <button v-for="key in menu" :key="key" :class="{ selected: tab === key }"
                :aria-current="tab === key ? 'page' : undefined" @click="tab = key">
          {{ pageTitle(key) }}
        </button>
      </nav>
      <div class="account">
        {{ session.user.name }}
        <small>{{ isAdmin ? '管理员' : '读者' }}</small>
        <button class="ghost" @click="setSession(null)">退出登录</button>
      </div>
    </aside>
    <main>
      <header><h1>{{ pageTitle(tab) }}</h1></header>
      <KeepAlive>
        <component :is="pages[tab][1]" :key="tab" :api="api" :is-admin="isAdmin" />
      </KeepAlive>
    </main>
  </div>
</template>
