<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { query, useRequest } from '../api.js'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const books = ref([])
const categories = ref([])
const copies = ref([])
const editingBook = ref(null)
const selectedBook = computed(() => editingBook.value?.id ?? null)
const categoryId = ref(null)
const copyId = ref(null)
const keyword = ref('')
const categoryName = ref('')
const book = reactive({ isbn: '', title: '', author: '', publisher: '', category_id: null })
const copy = reactive({ barcode: '', location: '', inventory_status: 'circulating' })

function resetCopy() {
  copyId.value = null
  Object.assign(copy, { barcode: '', location: '', inventory_status: 'circulating' })
}

function newBook() {
  editingBook.value = null
  Object.assign(book, { isbn: '', title: '', author: '', publisher: '', category_id: categories.value[0]?.id ?? null })
  copies.value = []
  resetCopy()
}

async function loadBooks() {
  books.value = await props.api(`/books?${query({ q: keyword.value, limit: 200 })}`)
}

async function loadCatalog() {
  const [groupList] = await Promise.all([props.api('/categories'), loadBooks()])
  categories.value = groupList
  if (!selectedBook.value && !categories.value.some(category => category.id === book.category_id)) {
    book.category_id = categories.value[0]?.id ?? null
  }
}

async function selectBook(row) {
  const availableCopies = await props.api(`/copies?book_id=${row.id}`)
  editingBook.value = row
  Object.assign(book, { isbn: row.isbn, title: row.title, author: row.author, publisher: row.publisher, category_id: row.category_id })
  copies.value = availableCopies
  resetCopy()
}

function saveBook() {
  return run(async () => {
    const id = selectedBook.value
    await props.api(id ? `/books/${id}` : '/books', id ? 'PUT' : 'POST', book)
    if (!id) newBook()
    await loadBooks()
  }, '图书已保存')
}

function toggleBook() {
  const row = editingBook.value
  return run(async () => {
    const result = await props.api(`/books/${row.id}/status`, 'PATCH', { is_active: !row.is_active })
    row.is_active = result.is_active
    copies.value = await props.api(`/copies?book_id=${row.id}`)
    await loadBooks()
  }, '图书状态已更新')
}

function removeBook() {
  if (!window.confirm(`删除《${book.title}》？`)) return
  return run(async () => {
    await props.api(`/books/${selectedBook.value}`, 'DELETE')
    newBook()
    await loadBooks()
  }, '图书已删除')
}

function editCopy(row) {
  copyId.value = row.id
  Object.assign(copy, { barcode: row.barcode, location: row.location, inventory_status: row.inventory_status })
}

function saveCopy() {
  const id = copyId.value
  if (id && copy.inventory_status === 'retired' && copies.value.find(row => row.id === id)?.inventory_status !== 'retired'
      && !window.confirm(`将馆藏 ${copy.barcode} 标记为报废？`)) return
  return run(async () => {
    const body = id ? copy : { barcode: copy.barcode, location: copy.location, book_id: selectedBook.value }
    await props.api(id ? `/copies/${id}` : '/copies', id ? 'PUT' : 'POST', body)
    resetCopy()
    copies.value = await props.api(`/copies?book_id=${selectedBook.value}`)
    await loadBooks()
  }, '馆藏已保存')
}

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
    await loadCatalog()
  }, '分类已保存')
}

function removeCategory(row) {
  if (!window.confirm(`删除分类“${row.name}”？`)) return
  return run(async () => {
    await props.api(`/categories/${row.id}`, 'DELETE')
    if (categoryId.value === row.id) resetCategory()
    await loadCatalog()
  }, '分类已删除')
}

onMounted(() => run(loadCatalog))
</script>

<template>
  <section :aria-busy="state.loading">
    <RequestStatus :state="state" />
    <form class="toolbar" @submit.prevent="run(loadBooks)">
      <label>检索书目<input v-model="keyword" maxlength="200" placeholder="书名、作者或 ISBN"></label>
      <button :disabled="state.loading">搜索</button>
      <button type="button" class="ghost" :disabled="state.loading" @click="newBook">新建书目</button>
    </form>
    <p v-if="books.length === 200" class="muted">已显示前 200 条书目，可输入关键词缩小范围。</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th>书名 / ISBN</th><th>分类</th><th>在架 / 馆藏</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in books" :key="row.id">
            <td>{{ row.title }}<small>{{ row.isbn }}</small></td><td>{{ row.category }}</td><td>{{ row.available }} / {{ row.total }}</td>
            <td class="actions"><StatusBadge v-if="!row.is_active" status="inactive" />
              <button class="ghost" :disabled="state.loading" @click="run(() => selectBook(row))">编辑与馆藏</button></td>
          </tr>
          <tr v-if="!state.loading && !books.length"><td colspan="4">暂无书目</td></tr>
        </tbody>
      </table>
    </div>

    <div class="panels section-gap">
      <form class="panel" @submit.prevent="saveBook">
        <h2>{{ selectedBook ? '编辑书目' : '添加书目' }}</h2>
        <label>ISBN<input v-model="book.isbn" required maxlength="20"></label>
        <label>书名<input v-model="book.title" required maxlength="200"></label>
        <label>作者<input v-model="book.author" required maxlength="120"></label>
        <label>出版社<input v-model="book.publisher" maxlength="120"></label>
        <label>分类<select v-model="book.category_id" required>
          <option :value="null" disabled>请选择</option>
          <option v-for="row in categories" :key="row.id" :value="row.id">{{ row.name }}</option>
        </select></label>
        <div class="actions">
          <button :disabled="state.loading || !book.category_id">保存图书</button>
          <button v-if="editingBook" type="button" class="ghost" :disabled="state.loading" @click="toggleBook">
            {{ editingBook.is_active ? '停用' : '启用' }}
          </button>
          <button v-if="selectedBook" type="button" class="ghost danger" :disabled="state.loading" @click="removeBook">删除</button>
        </div>
      </form>

      <form v-if="selectedBook" class="panel" @submit.prevent="saveCopy">
        <h2>{{ copyId ? '编辑馆藏' : '添加馆藏' }}</h2>
        <label>馆藏编号<input v-model="copy.barcode" required maxlength="50"></label>
        <label>存放位置<input v-model="copy.location" required maxlength="100"></label>
        <label v-if="copyId">馆藏状态<select v-model="copy.inventory_status">
          <option value="circulating">流通中</option><option value="lost">遗失</option><option value="retired">报废</option>
        </select></label>
        <div class="actions">
          <button :disabled="state.loading">保存馆藏</button>
          <button v-if="copyId" type="button" class="ghost" :disabled="state.loading" @click="resetCopy">新增馆藏</button>
        </div>
      </form>
    </div>

    <div v-if="selectedBook" class="section-gap">
      <h2>馆藏列表</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th>编号</th><th>位置</th><th>状态</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="row in copies" :key="row.id">
              <td>{{ row.barcode }}</td><td>{{ row.location }}</td><td><StatusBadge :status="row.status" /></td>
              <td><button class="ghost" :disabled="state.loading" @click="editCopy(row)">编辑</button></td>
            </tr>
            <tr v-if="!copies.length"><td colspan="4">暂无实体馆藏</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="section-gap">
      <h2>图书分类</h2>
      <form class="toolbar" @submit.prevent="saveCategory">
        <label>分类名称<input v-model="categoryName" required maxlength="80"></label>
        <button :disabled="state.loading">{{ categoryId ? '保存分类' : '添加分类' }}</button>
        <button v-if="categoryId" type="button" class="ghost" :disabled="state.loading" @click="resetCategory">取消编辑</button>
      </form>
      <div class="table-wrap">
        <table>
          <thead><tr><th>分类名称</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="row in categories" :key="row.id">
              <td>{{ row.name }}</td>
              <td class="actions">
                <button class="ghost" :disabled="state.loading" @click="editCategory(row)">编辑</button>
                <button class="ghost danger" :disabled="state.loading" @click="removeCategory(row)">删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>
