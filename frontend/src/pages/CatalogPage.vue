<script setup>
import { nextTick, ref, watch } from 'vue'
import { useGet, usePagedList } from '../useGet.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import BookEditor from '../components/catalog/BookEditor.vue'
import CategoryManager from '../components/catalog/CategoryManager.vue'
import CopyManager from '../components/catalog/CopyManager.vue'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function })
const editingBook = ref(null)
const selectionVersion = ref(0)
const editorPanel = ref(null)
const notice = ref('')
const keyword = ref('')
const applied = ref({ q: '' })
const { result, state, page, refresh } = usePagedList(props.api, '/books', applied)
const { data: categories, state: categoryState } = useGet(props.api, '/categories', [])

function search() {
  page.value = 1
  applied.value = { q: keyword.value.trim() }
  refresh()
}

function selectBook(book = null) {
  notice.value = ''
  editingBook.value = book
  selectionVersion.value++
}

async function openBook(book = null) {
  selectBook(book)
  await nextTick()
  editorPanel.value?.scrollIntoView({ block: 'start' })
  editorPanel.value?.querySelector('input')?.focus({ preventScroll: true })
}

function closeBook(id) {
  if (editingBook.value?.id === id) {
    selectBook()
    notice.value = '图书已删除'
  }
}

function updateBookStatus(id, isActive) {
  if (editingBook.value?.id === id) editingBook.value = { ...editingBook.value, is_active: isActive }
}

watch(result, value => {
  const selected = value.items.find(row => row.id === editingBook.value?.id)
  if (selected) editingBook.value = selected
})
</script>

<template>
  <section>
    <RequestStatus :state="state" />
    <form class="toolbar" @submit.prevent="search">
      <label>检索书目<input v-model="keyword" :maxlength="SEARCH_MAX_LENGTH" placeholder="书名、作者或 ISBN"></label>
      <button>搜索</button>
      <button type="button" class="ghost" @click="openBook()">新建书目</button>
    </form>
    <div class="table-wrap" :aria-busy="state.loading">
      <table>
        <thead><tr><th>书名 / ISBN</th><th>分类</th><th>在架 / 馆藏</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="row in result.items" :key="row.id">
            <td>{{ row.title }}<small>{{ row.isbn }}</small></td><td>{{ row.category }}</td><td>{{ row.available }} / {{ row.total }}</td>
            <td class="actions"><StatusBadge v-if="!row.is_active" status="inactive" />
              <button class="ghost" @click="openBook(row)">编辑与馆藏</button></td>
          </tr>
          <tr v-if="!state.loading && !result.items.length"><td colspan="4">暂无书目</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :next="result.page * result.size < result.total" :busy="state.loading"
             :total="result.total" @change="page = $event" />

    <p v-if="notice" class="notice" role="status">{{ notice }}</p>
    <div ref="editorPanel" class="panels section-gap">
      <BookEditor :key="`book-${selectionVersion}`" :api="api" :book="editingBook" :categories="categories"
                  @status-changed="updateBookStatus" @deleted="closeBook" />
      <CopyManager v-if="editingBook" :key="`copy-${selectionVersion}`" :api="api" :book-id="editingBook.id" />
    </div>

    <CategoryManager :api="api" :categories="categories" :list-state="categoryState" />
  </section>
</template>
