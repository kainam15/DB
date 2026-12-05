<script setup>
import { ref } from 'vue'
import { displayDate, useRequest } from '../api.js'
import { RESERVATION_STATUS_LABELS } from '../statuses.js'
import { usePagedList } from '../useGet.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function, isAdmin: Boolean })
const { state, run } = useRequest()
const status = ref('waiting')
const applied = ref({ status: status.value })
const { result, state: listState, page, refresh } = usePagedList(props.api, '/reservations', applied)

function search() {
  page.value = 1
  applied.value = { status: status.value }
  refresh()
}

function cancel(id) {
  return run(() => props.api(`/reservations/${id}/cancel`, 'POST'), '预约已取消')
}
</script>

<template>
  <section>
    <form class="toolbar" @submit.prevent="search">
      <label>预约状态<select v-model="status">
        <option value="">全部</option>
        <option v-for="(label, value) in RESERVATION_STATUS_LABELS" :key="value" :value="value">{{ label }}</option>
      </select></label>
      <button>查询</button>
    </form>
    <RequestStatus :state="state" />
    <RequestStatus :state="listState" />
    <div class="table-wrap" :aria-busy="listState.loading">
      <table>
        <thead><tr><th>图书</th><th v-if="isAdmin">读者</th><th>预约时间</th><th>状态</th><th>排队位置</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td>{{ row.title }}</td><td v-if="isAdmin">{{ row.reader }}</td><td>{{ displayDate(row.created_at) }}</td>
            <td><StatusBadge :status="row.status" /></td><td>{{ row.queue_position ?? '—' }}</td>
            <td>
              <button v-if="row.status === 'waiting'" class="ghost" :disabled="state.loading" @click="cancel(row.id)">取消预约</button>
              <span v-else>{{ displayDate(row.closed_at) }}</span>
            </td>
          </tr>
          <tr v-if="!listState.loading && !listState.error && !result.items.length"><td :colspan="isAdmin ? 6 : 5">暂无预约</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total"
             :busy="listState.loading" @change="page = $event" />
  </section>
</template>
