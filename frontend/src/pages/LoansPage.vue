<script setup>
import { reactive, ref } from 'vue'
import { displayDate, useRequest } from '../api.js'
import { useGet, usePagedList } from '../useGet.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import SearchPicker from '../components/SearchPicker.vue'
import StatusBadge from '../components/StatusBadge.vue'

// 同一组件分别缓存借阅记录和办理借还的筛选与表单。
const props = defineProps({ api: Function, isAdmin: Boolean, circulation: Boolean })
const { state: borrowState, run: runBorrow } = useRequest()
const { state: loanState, run: runLoan } = useRequest()
const borrowReader = ref(null)
const borrowCopy = ref(null)
const filterReader = ref(null)
const filters = reactive({
  status: props.circulation ? 'current' : '', q: '', borrowed_from: '', borrowed_through: '', sort: 'id', order: 'desc',
})
const applied = ref({ ...filters })
const { result, state: listState, page, refresh } = usePagedList(props.api, '/loans', applied)
const { data: rules, state: ruleState } = useGet(props.api, () => props.circulation ? '/rules' : null)

function search() {
  page.value = 1
  applied.value = { ...filters, q: filters.q.trim(), user_id: filterReader.value?.id }
  refresh()
}

function readerLabel(row) {
  return `${row.name}（${row.username}）`
}

function copyLabel(row) {
  return `${row.barcode} · ${row.title}`
}

function lend() {
  if (!borrowReader.value || !borrowCopy.value) return
  return runBorrow(async () => {
    await props.api('/loans', 'POST', { user_id: borrowReader.value.id, copy_id: borrowCopy.value.id })
    borrowCopy.value = null
  }, '借阅成功')
}

// 归还与续借共用请求函数，action 对应后端 return 或 renew 路由。
function changeLoan(id, action, message) {
  return runLoan(() => props.api(`/loans/${id}/${action}`, 'POST'), message)
}
</script>

<template>
  <section>
    <RequestStatus :state="borrowState" />
    <form v-if="circulation" class="panel toolbar" :aria-busy="borrowState.loading" @submit.prevent="lend">
      <SearchPicker v-model="borrowReader" :api="api" path="/readers" label="借书读者" :format="readerLabel"
                    :filters="{ is_active: true }" :disabled="borrowState.loading" />
      <SearchPicker v-model="borrowCopy" :api="api" path="/copies" label="在架馆藏" :format="copyLabel"
                    :filters="{ status: 'available' }" :disabled="borrowState.loading" />
      <button :disabled="borrowState.loading || !borrowReader || !borrowCopy">办理借书</button>
    </form>
    <RequestStatus v-if="circulation" :state="ruleState" />
    <p v-if="rules" class="muted">每人最多借 {{ rules.max_books }} 本，借期 {{ rules.loan_days }} 天。预约按排队顺序办理。</p>
    <form class="toolbar filters" @submit.prevent="search">
      <label>状态<select v-model="filters.status">
        <option value="">全部</option><option value="current">未归还</option><option value="borrowed">借出</option>
        <option value="overdue">逾期</option><option value="returned">已归还</option>
      </select></label>
      <SearchPicker v-if="isAdmin" v-model="filterReader" :api="api" path="/readers" label="筛选读者"
                    :format="readerLabel" placeholder="全部" />
      <label>关键词<input v-model="filters.q" :maxlength="SEARCH_MAX_LENGTH" placeholder="书名、馆藏编号或读者"></label>
      <label>借出日期起<input v-model="filters.borrowed_from" type="date"></label>
      <label>借出日期止<input v-model="filters.borrowed_through" type="date"></label>
      <label>排序字段<select v-model="filters.sort">
        <option value="id">记录编号</option><option value="borrowed_at">借出时间</option>
        <option value="due_at">到期时间</option><option value="returned_at">归还时间</option><option value="title">书名</option>
      </select></label>
      <label>方向<select v-model="filters.order"><option value="desc">倒序</option><option value="asc">正序</option></select></label>
      <button>查询</button>
    </form>
    <RequestStatus :state="loanState" />
    <RequestStatus :state="listState" />
    <div class="table-wrap" :aria-busy="listState.loading">
      <table>
        <thead><tr><th>图书 / 馆藏</th><th>读者</th><th>借出</th><th>应还</th><th>实还</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td><strong>{{ row.title }}</strong><small>{{ row.barcode }}</small></td><td>{{ row.reader }}</td>
            <td>{{ displayDate(row.borrowed_at) }}</td><td>{{ displayDate(row.due_at) }}</td><td>{{ displayDate(row.returned_at) }}</td>
            <td><StatusBadge :status="row.status" /><small v-if="row.overdue_days">逾期 {{ row.overdue_days }} 天</small></td>
            <td class="actions">
              <button v-if="row.status === 'borrowed'" class="ghost" :disabled="loanState.loading"
                      @click="changeLoan(row.id, 'renew', '续借成功')">续借</button>
              <button v-if="isAdmin && !row.returned_at" class="ghost" :disabled="loanState.loading"
                      @click="changeLoan(row.id, 'return', '归还成功')">归还</button>
              <span v-if="row.returned_at || (!isAdmin && row.status !== 'borrowed')">—</span>
            </td>
          </tr>
          <tr v-if="!listState.loading && !listState.error && !result.items.length"><td colspan="7">暂无借阅记录</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total" :busy="listState.loading"
             @change="page = $event" />
  </section>
</template>
