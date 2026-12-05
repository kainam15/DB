<script setup>
import { onMounted, ref } from 'vue'
import { displayDate, query, useRequest } from '../api.js'
import { RESERVATION_STATUS_LABELS } from '../statuses.js'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function, isAdmin: Boolean })
const { state, run } = useRequest()
const reservations = ref([])
const status = ref('waiting')

// 查询预约状态和排队位置，用户可见范围由后端决定。
async function load() {
  reservations.value = await props.api(`/reservations?${query({ status: status.value })}`)
}

// 取消成功后重新查询列表，显示数据库返回的最新状态。
function cancel(id) {
  return run(async () => {
    await props.api(`/reservations/${id}/cancel`, 'POST')
    await load()
  }, '预约已取消')
}

onMounted(() => run(load))
</script>

<template>
  <section :aria-busy="state.loading">
    <form class="toolbar" @submit.prevent="run(load)">
      <label>预约状态<select v-model="status">
        <option value="">全部</option>
        <option v-for="(label, value) in RESERVATION_STATUS_LABELS" :key="value" :value="value">{{ label }}</option>
      </select></label>
      <button :disabled="state.loading">查询</button>
    </form>
    <RequestStatus :state="state" />
    <div class="table-wrap">
      <table>
        <thead><tr><th>图书</th><th v-if="isAdmin">读者</th><th>预约时间</th><th>状态</th><th>排队位置</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in reservations" :key="row.id">
            <td>{{ row.title }}</td><td v-if="isAdmin">{{ row.reader }}</td><td>{{ displayDate(row.created_at) }}</td>
            <td><StatusBadge :status="row.status" /></td><td>{{ row.queue_position ?? '—' }}</td>
            <td>
              <button v-if="row.status === 'waiting'" class="ghost" :disabled="state.loading" @click="cancel(row.id)">取消预约</button>
              <span v-else>{{ displayDate(row.closed_at) }}</span>
            </td>
          </tr>
          <tr v-if="!state.loading && !state.error && !reservations.length"><td :colspan="isAdmin ? 6 : 5">暂无预约</td></tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
