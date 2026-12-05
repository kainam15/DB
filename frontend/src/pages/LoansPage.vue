<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { DEFAULT_PAGE_SIZE, displayDate, query, useRequest } from '../api.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

// 同一组件服务借阅记录和办理借还；circulation 控制借书表单及馆藏刷新。
const props = defineProps({ api: Function, isAdmin: Boolean, circulation: Boolean })
const { state, run } = useRequest()
const result = ref({ items: [], page: 1, size: DEFAULT_PAGE_SIZE, total: 0 })
const readers = ref([])
const copies = ref([])
const rules = ref(null)
const activeReaders = computed(() => readers.value.filter(reader => reader.is_active))
const borrow = reactive({ user_id: null, copy_id: null })
const filters = reactive({ status: props.circulation ? 'current' : '', q: '', user_id: '', borrowed_from: '', borrowed_through: '', sort: 'id', order: 'desc' })
let applied = { ...filters }

// 查询分页记录；若当前页消失，则回到最后一页。
async function loadLoans(page = 1, options = applied) {
  const filterQuery = target => query({ ...options, page: target, size: result.value.size })
  let data = await props.api(`/loans?${filterQuery(page)}`)
  const last = Math.max(1, Math.ceil(data.total / data.size))
  if (last < page) data = await props.api(`/loans?${filterQuery(last)}`)
  result.value = data
  applied = options
}

async function loadCopies() {
  const records = await props.api('/copies')
  copies.value = records.filter(copy => copy.status === 'available')
}

// 根据角色和页面模式并行加载记录、读者、可借馆藏和规则。
async function initialize() {
  await Promise.all([
    loadLoans(),
    props.isAdmin ? props.api('/readers').then(data => { readers.value = data }) : undefined,
    props.circulation ? loadCopies() : undefined,
    props.circulation ? props.api('/rules').then(data => { rules.value = data }) : undefined,
  ])
  if (props.circulation && !borrow.user_id) borrow.user_id = activeReaders.value[0]?.id ?? null
}

// 借书表单提交：POST /api/loans，然后刷新馆藏与借阅记录。
function lend() {
  return run(async () => {
    await props.api('/loans', 'POST', borrow)
    borrow.copy_id = null
    await Promise.all([loadCopies(), loadLoans()])
  }, '借阅成功')
}

// 归还与续借共用请求函数，action 对应后端 return 或 renew 路由。
function changeLoan(id, action, message) {
  return run(async () => {
    await props.api(`/loans/${id}/${action}`, 'POST')
    await Promise.all([loadLoans(result.value.page), props.circulation ? loadCopies() : undefined])
  }, message)
}

onMounted(() => run(initialize))
</script>

<template>
  <section :aria-busy="state.loading">
    <RequestStatus :state="state" />
    <form v-if="circulation" class="panel toolbar" @submit.prevent="lend">
      <label>读者<select v-model="borrow.user_id" required>
        <option :value="null" disabled>请选择</option>
        <option v-for="row in activeReaders" :key="row.id" :value="row.id">{{ row.name }}（{{ row.username }}）</option>
      </select></label>
      <label>在架馆藏<select v-model="borrow.copy_id" required>
        <option :value="null" disabled>请选择</option>
        <option v-for="row in copies" :key="row.id" :value="row.id">{{ row.barcode }} · {{ row.title }}</option>
      </select></label>
      <button :disabled="state.loading || !borrow.user_id || !borrow.copy_id">办理借书</button>
    </form>
    <p v-if="rules" class="muted">每人最多借 {{ rules.max_books }} 本，借期 {{ rules.loan_days }} 天。预约按排队顺序办理。</p>
    <form class="toolbar filters" @submit.prevent="run(() => loadLoans(1, { ...filters }))">
      <label>状态<select v-model="filters.status">
        <option value="">全部</option><option value="current">未归还</option><option value="borrowed">借出</option>
        <option value="overdue">逾期</option><option value="returned">已归还</option>
      </select></label>
      <label v-if="isAdmin">读者<select v-model="filters.user_id">
        <option value="">全部</option><option v-for="row in readers" :key="row.id" :value="row.id">{{ row.name }}</option>
      </select></label>
      <label>关键词<input v-model="filters.q" :maxlength="SEARCH_MAX_LENGTH" placeholder="书名、馆藏编号或读者"></label>
      <label>借出日期起<input v-model="filters.borrowed_from" type="date"></label>
      <label>借出日期止<input v-model="filters.borrowed_through" type="date"></label>
      <label>排序字段<select v-model="filters.sort">
        <option value="id">记录编号</option><option value="borrowed_at">借出时间</option>
        <option value="due_at">到期时间</option><option value="returned_at">归还时间</option><option value="title">书名</option>
      </select></label>
      <label>方向<select v-model="filters.order"><option value="desc">倒序</option><option value="asc">正序</option></select></label>
      <button :disabled="state.loading">查询</button>
    </form>
    <div class="table-wrap">
      <table>
        <thead><tr><th>图书 / 馆藏</th><th>读者</th><th>借出</th><th>应还</th><th>实还</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td><strong>{{ row.title }}</strong><small>{{ row.barcode }}</small></td><td>{{ row.reader }}</td>
            <td>{{ displayDate(row.borrowed_at) }}</td><td>{{ displayDate(row.due_at) }}</td><td>{{ displayDate(row.returned_at) }}</td>
            <td><StatusBadge :status="row.status" /><small v-if="row.overdue_days">逾期 {{ row.overdue_days }} 天</small></td>
            <td class="actions">
              <button v-if="row.status === 'borrowed'" class="ghost" :disabled="state.loading"
                      @click="changeLoan(row.id, 'renew', '续借成功')">续借</button>
              <button v-if="isAdmin && !row.returned_at" class="ghost" :disabled="state.loading"
                      @click="changeLoan(row.id, 'return', '归还成功')">归还</button>
              <span v-if="row.returned_at || (!isAdmin && row.status !== 'borrowed')">—</span>
            </td>
          </tr>
          <tr v-if="!state.loading && !state.error && !result.items.length"><td colspan="7">暂无借阅记录</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total" :busy="state.loading"
             @change="page => run(() => loadLoans(page))" />
  </section>
</template>
