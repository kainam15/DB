<script setup>
import { ref } from 'vue'
import { useRequest } from '../../api.js'
import { NAME_MAX_LENGTH } from '../../validation.js'
import RequestStatus from '../RequestStatus.vue'

const props = defineProps({ api: Function, categories: Array, listState: Object })
const { state, run } = useRequest()
const categoryId = ref(null)
const categoryName = ref('')

function resetCategory() {
  categoryId.value = null
  categoryName.value = ''
}

function editCategory(row) {
  categoryId.value = row.id
  categoryName.value = row.name
}

function saveCategory() {
  return run(async () => {
    const id = categoryId.value
    await props.api(id ? `/categories/${id}` : '/categories', id ? 'PUT' : 'POST', { name: categoryName.value })
    resetCategory()
  }, '分类已保存')
}

function deleteCategory(row) {
  if (!window.confirm(`删除分类“${row.name}”？`)) return
  return run(async () => {
    await props.api(`/categories/${row.id}`, 'DELETE')
    if (categoryId.value === row.id) resetCategory()
  }, '分类已删除')
}
</script>

<template>
  <div class="section-gap">
    <h2>图书分类</h2>
    <form class="toolbar" :aria-busy="state.loading" @submit.prevent="saveCategory">
      <label>分类名称<input v-model="categoryName" required :maxlength="NAME_MAX_LENGTH"></label>
      <button :disabled="state.loading">{{ categoryId ? '保存分类' : '添加分类' }}</button>
      <button v-if="categoryId" type="button" class="ghost" :disabled="state.loading" @click="resetCategory">取消编辑</button>
    </form>
    <RequestStatus :state="state" />
    <RequestStatus :state="listState" />
    <div class="table-wrap" :aria-busy="listState.loading">
      <table>
        <thead><tr><th>分类名称</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in categories" :key="row.id">
            <td>{{ row.name }}</td>
            <td class="actions">
              <button class="ghost" :disabled="state.loading" @click="editCategory(row)">编辑</button>
              <button class="ghost danger" :disabled="state.loading" @click="deleteCategory(row)">删除</button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
