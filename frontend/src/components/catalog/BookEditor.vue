<script setup>
import { reactive, watch } from 'vue'
import { useRequest } from '../../api.js'
import RequestStatus from '../RequestStatus.vue'

const props = defineProps({ api: Function, book: Object, categories: Array })
const emit = defineEmits(['deleted', 'status-changed'])
const { state, run } = useRequest()
const draft = reactive({})

function resetBook() {
  const book = props.book
  Object.assign(draft, {
    isbn: book?.isbn ?? '', title: book?.title ?? '', author: book?.author ?? '',
    publisher: book?.publisher ?? '', category_id: book?.category_id ?? props.categories[0]?.id ?? null,
  })
}

resetBook()
watch(() => props.categories, categories => {
  if (!props.book && !categories.some(category => category.id === draft.category_id)) {
    draft.category_id = categories[0]?.id ?? null
  }
})

function saveBook() {
  return run(async () => {
    const id = props.book?.id
    await props.api(id ? `/books/${id}` : '/books', id ? 'PUT' : 'POST', draft)
    if (!id) resetBook()
  }, '图书已保存')
}

function toggleBook() {
  return run(async () => {
    const book = props.book
    const updated = await props.api(`/books/${book.id}/status`, 'PATCH', { is_active: !book.is_active })
    emit('status-changed', book.id, updated.is_active)
  }, '图书状态已更新')
}

function deleteBook() {
  if (!window.confirm(`删除《${draft.title}》？`)) return
  return run(async () => {
    const id = props.book.id
    await props.api(`/books/${id}`, 'DELETE')
    emit('deleted', id)
  }, '图书已删除')
}
</script>

<template>
  <form class="panel" :aria-busy="state.loading" @submit.prevent="saveBook">
    <h2>{{ book ? '编辑书目' : '添加书目' }}</h2>
    <label>ISBN<input v-model="draft.isbn" required maxlength="20"></label>
    <label>书名<input v-model="draft.title" required maxlength="200"></label>
    <label>作者<input v-model="draft.author" required maxlength="120"></label>
    <label>出版社<input v-model="draft.publisher" maxlength="120"></label>
    <label>分类<select v-model="draft.category_id" required>
      <option :value="null" disabled>请选择</option>
      <option v-for="row in categories" :key="row.id" :value="row.id">{{ row.name }}</option>
    </select></label>
    <div class="actions">
      <button :disabled="state.loading || !draft.category_id">保存图书</button>
      <button v-if="book" type="button" class="ghost" :disabled="state.loading" @click="toggleBook">
        {{ book.is_active ? '停用' : '启用' }}
      </button>
      <button v-if="book" type="button" class="ghost danger" :disabled="state.loading" @click="deleteBook">删除</button>
    </div>
    <RequestStatus :state="state" />
  </form>
</template>
