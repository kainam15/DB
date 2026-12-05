<script setup>
import { onMounted, reactive, ref } from 'vue'
import { DEFAULT_PAGE_SIZE, displayDate, query, useRequest } from '../api.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const result = ref({ page: 1, size: DEFAULT_PAGE_SIZE, total: 0, items: [] })
const filters = reactive({ table: '', action: '', row_id: '' })
const tables = {
  books: '图书', book_copies: '馆藏', categories: '分类', users: '账号',
  loans: '借阅', reservations: '预约', borrowing_rules: '借阅规则',
}
const actions = { insert: '新增', update: '修改', delete: '删除' }
let applied = { ...filters }

async function load(page = 1, options = applied) {
  result.value = await props.api(`/audit-logs?${query({ ...options, page })}`)
  applied = options
}

onMounted(() => run(load))
</script>

<template>
  <section :aria-busy="state.loading">
    <form class="toolbar" @submit.prevent="run(() => load(1, { ...filters }))">
      <label>变更对象<select v-model="filters.table">
        <option value="">全部</option><option v-for="(label, key) in tables" :key="key" :value="key">{{ label }}</option>
      </select></label>
      <label>操作<select v-model="filters.action">
        <option value="">全部</option><option v-for="(label, key) in actions" :key="key" :value="key">{{ label }}</option>
      </select></label>
      <label>记录编号<input v-model.number="filters.row_id" type="number" min="1" max="2147483647"></label>
      <button :disabled="state.loading">查询</button>
    </form>
    <RequestStatus :state="state" />
    <div class="table-wrap">
      <table>
        <thead><tr><th>时间</th><th>对象</th><th>操作</th><th>操作者</th><th>数据快照</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td>{{ displayDate(row.changed_at) }}</td><td>{{ tables[row.table_name] }} #{{ row.row_id }}</td><td>{{ actions[row.action] }}</td>
            <td>{{ row.actor_id == null ? '数据库会话' : `账号 #${row.actor_id}` }}<small>{{ row.db_account }}</small></td>
            <td><details><summary>查看快照</summary>
              <small>修改前</small><pre>{{ JSON.stringify(row.before_data, null, 2) }}</pre>
              <small>修改后</small><pre>{{ JSON.stringify(row.after_data, null, 2) }}</pre>
            </details></td>
          </tr>
          <tr v-if="!state.loading && !state.error && !result.items.length"><td colspan="5">暂无匹配的审计记录</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total" :busy="state.loading"
             @change="page => run(() => load(page))" />
  </section>
</template>
