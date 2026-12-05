<script setup>
import { onMounted, ref } from 'vue'
import { query, useRequest } from '../api.js'
import RequestStatus from '../components/RequestStatus.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const data = ref(null)
const start = ref('')
const end = ref('')
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 1 })

async function load() {
  data.value = await props.api(`/stats?${query({ start: start.value, end: end.value })}`)
  start.value = data.value.start
  end.value = data.value.end
}

onMounted(() => run(load))
</script>

<template>
  <section :aria-busy="state.loading">
    <form class="toolbar" @submit.prevent="run(load)">
      <label>借出日期起<input v-model="start" type="date"></label>
      <label>借出日期止<input v-model="end" type="date"></label>
      <button :disabled="state.loading">查询</button>
    </form>
    <RequestStatus :state="state" />
    <template v-if="data">
      <div class="metrics">
        <div class="panel">借阅次数<strong>{{ data.loan_count }}</strong></div>
        <div class="panel">区间借阅逾期率<strong>{{ percent.format(data.overdue_rate) }}</strong><small>{{ data.overdue_count }} 笔逾期 / {{ data.loan_count }} 笔借阅</small></div>
        <div class="panel">当前馆藏利用率<strong>{{ percent.format(data.utilization_rate) }}</strong><small>{{ data.on_loan_count }} 册借出 / {{ data.circulating_count }} 册流通馆藏</small></div>
      </div>
      <h2>热门图书</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th>书名</th><th>借阅次数</th></tr></thead>
          <tbody>
            <tr v-for="row in data.popular" :key="row.book_id"><td>{{ row.title }}</td><td>{{ row.loan_count }}</td></tr>
            <tr v-if="!data.popular.length"><td colspan="2">该区间暂无借阅</td></tr>
          </tbody>
        </table>
      </div>
    </template>
  </section>
</template>
