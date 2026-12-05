<script setup>
import { onMounted, ref } from 'vue'
import { query, useRequest } from '../api.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function, isAdmin: Boolean })
const { state, run } = useRequest()
const books = ref([])
const page = ref(1)
const next = ref(false)
const keyword = ref('')
const mode = ref('contains')
const pageSize = 30
let committedSearch = { q: '', match: 'contains' }

// 多查一条记录来判断是否还有下一页；实际展示最多 pageSize 条。
function load(target = 1, search = committedSearch) {
  return run(async () => {
    const records = await props.api(`/books?${query({ ...search, limit: pageSize + 1, offset: (target - 1) * pageSize })}`)
    books.value = records.slice(0, pageSize)
    next.value = records.length > pageSize
    page.value = target
    committedSearch = search
  })
}

// 按书目 id 创建预约，后端负责检查业务规则。
function reserve(book) {
  return run(() => props.api('/reservations', 'POST', { book_id: book.id }), `已预约《${book.title}》`)
}

onMounted(() => load())
</script>

<template>
  <section :aria-busy="state.loading">
    <form class="toolbar" @submit.prevent="load(1, { q: keyword, match: mode })">
      <label>关键词<input v-model="keyword" :maxlength="SEARCH_MAX_LENGTH" placeholder="书名、作者或 ISBN"></label>
      <label>匹配方式<select v-model="mode">
        <option value="contains">包含关键词</option>
        <option value="prefix">从开头匹配</option>
        <option value="isbn">精确 ISBN</option>
        <option value="fulltext">书名及作者全文</option>
      </select></label>
      <button :disabled="state.loading">搜索</button>
    </form>
    <RequestStatus :state="state" />
    <div class="table-wrap">
      <table>
        <thead><tr><th>书名 / ISBN</th><th>作者</th><th>分类</th><th>在架 / 馆藏</th><th v-if="!isAdmin">操作</th></tr></thead>
        <tbody>
          <tr v-for="book in books" :key="book.id">
            <td><strong>{{ book.title }}</strong><small>{{ book.isbn }}</small><StatusBadge v-if="!book.is_active" status="inactive" /></td>
            <td>{{ book.author }}</td><td>{{ book.category }}</td><td>{{ book.available }} / {{ book.total }}</td>
            <td v-if="!isAdmin"><button class="ghost" :disabled="state.loading || !book.circulating" @click="reserve(book)">预约</button></td>
          </tr>
          <tr v-if="!state.loading && !state.error && !books.length"><td :colspan="isAdmin ? 4 : 5">暂无匹配图书</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="page" :next="next" :busy="state.loading" @change="load" />
  </section>
</template>
