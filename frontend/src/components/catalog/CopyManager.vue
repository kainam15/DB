<script setup>
import { reactive, ref } from 'vue'
import { INVENTORY_STATUS_LABELS } from '../../statuses.js'
import StatusBadge from '../StatusBadge.vue'

const props = defineProps({ api: Function, bookId: Number, copies: Array, busy: Boolean, run: Function, reload: Function })
const copyId = ref(null)
const emptyCopy = { barcode: '', location: '', inventory_status: null }
const draft = reactive({ ...emptyCopy })

function resetCopy() {
  copyId.value = null
  Object.assign(draft, emptyCopy)
}

function editCopy(row) {
  copyId.value = row.id
  Object.assign(draft, { barcode: row.barcode, location: row.location, inventory_status: row.inventory_status })
}

function saveCopy() {
  const id = copyId.value
  if (id && draft.inventory_status === 'retired' && props.copies.find(row => row.id === id)?.inventory_status !== 'retired'
      && !window.confirm(`将馆藏 ${draft.barcode} 标记为报废？`)) return
  return props.run(async () => {
    const body = id ? draft : { barcode: draft.barcode, location: draft.location, book_id: props.bookId }
    await props.api(id ? `/copies/${id}` : '/copies', id ? 'PUT' : 'POST', body)
    resetCopy()
    await props.reload()
  }, '馆藏已保存')
}
</script>

<template>
  <form class="panel" @submit.prevent="saveCopy">
    <h2>{{ copyId ? '编辑馆藏' : '添加馆藏' }}</h2>
    <label>馆藏编号<input v-model="draft.barcode" required maxlength="50"></label>
    <label>存放位置<input v-model="draft.location" required maxlength="100"></label>
    <label v-if="copyId">馆藏状态<select v-model="draft.inventory_status">
      <option v-for="(label, value) in INVENTORY_STATUS_LABELS" :key="value" :value="value">{{ label }}</option>
    </select></label>
    <div class="actions">
      <button :disabled="busy">保存馆藏</button>
      <button v-if="copyId" type="button" class="ghost" :disabled="busy" @click="resetCopy">新增馆藏</button>
    </div>
  </form>

  <div class="copy-list">
    <h2>馆藏列表</h2>
    <div class="table-wrap">
      <table>
        <thead><tr><th>编号</th><th>位置</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in copies" :key="row.id">
            <td>{{ row.barcode }}</td><td>{{ row.location }}</td><td><StatusBadge :status="row.status" /></td>
            <td><button class="ghost" :disabled="busy" @click="editCopy(row)">编辑</button></td>
          </tr>
          <tr v-if="!copies.length"><td colspan="4">暂无实体馆藏</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.copy-list { grid-column: 1 / -1; }
</style>
