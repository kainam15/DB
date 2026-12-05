<script setup>
import { onMounted, ref } from 'vue'
import { DEFAULT_PAGE_SIZE, query, useRequest } from '../api.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import BookEditor from '../components/catalog/BookEditor.vue'
import CategoryManager from '../components/catalog/CategoryManager.vue'
import CopyManager from '../components/catalog/CopyManager.vue'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const result = ref({ items: [], page: 1, total: 0, size: DEFAULT_PAGE_SIZE })
const categories = ref([])
const copies = ref([])
const editingBook = ref(null)
const selectionVersion = ref(0)
const keyword = ref('')
const appliedKeyword = ref('')

function newBook() {
  editingBook.value = null
  copies.value = []
  selectionVersion.value++
}

async function loadBooks(page = result.value.page, q = appliedKeyword.value) {
  const loadPage = target => props.api(`/books?${query({ q, page: target, size: result.value.size })}`)
  const response = await loadPage(page)
  const lastPage = Math.max(1, Math.ceil(response.total / response.size))
  // 删除末页最后一条后，回到仍有记录的最后一页。
  result.value = page > lastPage ? await loadPage(lastPage) : response
  appliedKeyword.value = q
}

async function loadCatalog() {
  const [groupList] = await Promise.all([props.api('/categories'), loadBooks()])
  categories.value = groupList
}

async function selectBook(book) {
  copies.value = await props.api(`/copies?book_id=${book.id}`)
  editingBook.value = { ...book }
  selectionVersion.value++
}

async function reloadInventory() {
  copies.value = await props.api(`/copies?book_id=${editingBook.value.id}`)
  await loadBooks()
}

async function updateBookStatus(isActive) {
  editingBook.value.is_active = isActive
  await reloadInventory()
}

onMounted(() => run(loadCatalog))
</script>

<template>
  <section :aria-busy="state.loading">
    <RequestStatus :state="state" />
    <form class="toolbar" @submit.prevent="run(() => loadBooks(1, keyword.trim()))">
      <label>检索书目<input v-model="keyword" :maxlength="SEARCH_MAX_LENGTH" placeholder="书名、作者或 ISBN"></label>
      <button :disabled="state.loading">搜索</button>
      <button type="button" class="ghost" :disabled="state.loading" @click="newBook">新建书目</button>
    </form>
    <div class="table-wrap">
      <table>
        <thead><tr><th>书名 / ISBN</th><th>分类</th><th>在架 / 馆藏</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td>{{ row.title }}<small>{{ row.isbn }}</small></td><td>{{ row.category }}</td><td>{{ row.available }} / {{ row.total }}</td>
            <td class="actions"><StatusBadge v-if="!row.is_active" status="inactive" />
              <button class="ghost" :disabled="state.loading" @click="run(() => selectBook(row))">编辑与馆藏</button></td>
          </tr>
          <tr v-if="!state.loading && !result.items.length"><td colspan="4">暂无书目</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :next="result.page * result.size < result.total" :busy="state.loading"
             :total="result.total" @change="page => run(() => loadBooks(page))" />

    <div class="panels section-gap">
      <BookEditor :key="`book-${selectionVersion}`" :api="api" :book="editingBook" :categories="categories" :busy="state.loading"
                  :run="run" :reload="loadBooks" :update-status="updateBookStatus" @deleted="newBook" />
      <CopyManager v-if="editingBook" :key="`copy-${selectionVersion}`" :api="api" :book-id="editingBook.id"
                   :copies="copies" :busy="state.loading" :run="run" :reload="reloadInventory" />
    </div>

    <CategoryManager :api="api" :categories="categories" :busy="state.loading" :run="run" :reload="loadCatalog" />
  </section>
</template>
