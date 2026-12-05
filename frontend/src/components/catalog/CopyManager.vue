<script setup>
import { reactive, ref } from 'vue'
import { useRequest } from '../../api.js'
import { INVENTORY_STATUS_LABELS } from '../../statuses.js'
import { usePagedList } from '../../useGet.js'
import PageNav from '../PageNav.vue'
import RequestStatus from '../RequestStatus.vue'
import StatusBadge from '../StatusBadge.vue'

const props = defineProps({ api: Function, bookId: Number })
const { state, run } = useRequest()
const { result, state: listState, page } = usePagedList(props.api, '/copies', () => ({ book_id: props.bookId }))
const copyId = ref(null)
const originalStatus = ref(null)
const emptyCopy = { barcode: '', location: '', inventory_status: null }
const draft = reactive({ ...emptyCopy })

function resetCopy() {
  copyId.value = null
  originalStatus.value = null
  Object.assign(draft, emptyCopy)
}

function editCopy(row) {
  copyId.value = row.id
  originalStatus.value = row.inventory_status
  Object.assign(draft, { barcode: row.barcode, location: row.location, inventory_status: row.inventory_status })
}

function saveCopy() {
  const id = copyId.value
  if (id && draft.inventory_status === 'retired' && originalStatus.value !== 'retired'
      && !window.confirm(`将馆藏 ${draft.barcode} 标记为报废？`)) return
  return run(async () => {
    const body = id ? draft : { barcode: draft.barcode, location: draft.location, book_id: props.bookId }
    await props.api(id ? `/copies/${id}` : '/copies', id ? 'PUT' : 'POST', body)
    resetCopy()
  }, '馆藏已保存')
}
</script>

<template>
  <form class="panel" :aria-busy="state.loading" @submit.prevent="saveCopy">
    <h2>{{ copyId ? '编辑馆藏' : '添加馆藏' }}</h2>
    <label>馆藏编号<input v-model="draft.barcode" required maxlength="50"></label>
    <label>存放位置<input v-model="draft.location" required maxlength="100"></label>
    <label v-if="copyId">馆藏状态<select v-model="draft.inventory_status">
      <option v-for="(label, value) in INVENTORY_STATUS_LABELS" :key="value" :value="value">{{ label }}</option>
    </select></label>
    <div class="actions">
      <button :disabled="state.loading">保存馆藏</button>
      <button v-if="copyId" type="button" class="ghost" :disabled="state.loading" @click="resetCopy">新增馆藏</button>
    </div>
    <RequestStatus :state="state" />
  </form>

  <div class="copy-list">
    <h2>馆藏列表</h2>
    <RequestStatus :state="listState" />
    <div class="table-wrap" :aria-busy="listState.loading">
      <table>
        <thead><tr><th>编号</th><th>位置</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td>{{ row.barcode }}</td><td>{{ row.location }}</td><td><StatusBadge :status="row.status" /></td>
            <td><button class="ghost" :disabled="state.loading" @click="editCopy(row)">编辑</button></td>
          </tr>
          <tr v-if="!listState.loading && !listState.error && !result.items.length"><td colspan="4">暂无实体馆藏</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total"
             :busy="listState.loading" @change="page = $event" />
  </div>
</template>

<style scoped>
.copy-list { grid-column: 1 / -1; }
</style>
