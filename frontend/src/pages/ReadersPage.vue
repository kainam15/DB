<script setup>
import { reactive, ref } from 'vue'
import { useRequest } from '../api.js'
import { usePagedList } from '../useGet.js'
import { NAME_MAX_LENGTH, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, SEARCH_MAX_LENGTH, USERNAME_MAX_LENGTH } from '../validation.js'
import PageNav from '../components/PageNav.vue'
import RequestStatus from '../components/RequestStatus.vue'
import StatusBadge from '../components/StatusBadge.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const selected = ref(null)
const newPassword = ref('')
const draft = reactive({ username: '', name: '', password: '' })
const keyword = ref('')
const applied = ref({ q: '' })
const { result, state: listState, page, refresh } = usePagedList(props.api, '/readers', applied)

function search() {
  page.value = 1
  applied.value = { q: keyword.value.trim() }
  refresh()
}

function edit(reader = null) {
  selected.value = reader
  Object.assign(draft, { username: reader?.username ?? '', name: reader?.name ?? '', password: '' })
  newPassword.value = ''
}

function save() {
  return run(async () => {
    if (selected.value) {
      await props.api(`/readers/${selected.value.id}`, 'PUT', { username: draft.username, name: draft.name })
    } else {
      await props.api('/readers', 'POST', draft)
    }
    edit()
  }, '读者账号已保存')
}

function toggle(reader) {
  return run(() => props.api(`/readers/${reader.id}/status`, 'PATCH', { is_active: !reader.is_active }), '读者状态已更新')
}

function resetPassword() {
  return run(async () => {
    await props.api(`/readers/${selected.value.id}/password`, 'PUT', { password: newPassword.value })
    newPassword.value = ''
  }, '密码已重置')
}

</script>

<template>
  <section>
    <RequestStatus :state="state" />
    <div class="panels" :aria-busy="state.loading">
      <form class="panel" @submit.prevent="save">
        <h2>{{ selected ? '编辑读者' : '添加读者' }}</h2>
        <label>用户名<input v-model="draft.username" required :maxlength="USERNAME_MAX_LENGTH" autocomplete="off"></label>
        <label>姓名<input v-model="draft.name" required :maxlength="NAME_MAX_LENGTH"></label>
        <label v-if="!selected">初始密码<input v-model="draft.password" type="password" required
          :minlength="PASSWORD_MIN_LENGTH" :maxlength="PASSWORD_MAX_LENGTH" autocomplete="new-password"></label>
        <div class="actions">
          <button :disabled="state.loading">保存</button>
          <button v-if="selected" class="ghost" type="button" :disabled="state.loading" @click="edit()">新增读者</button>
        </div>
      </form>
      <form v-if="selected" class="panel" @submit.prevent="resetPassword">
        <h2>重置 {{ selected.username }} 的密码</h2>
        <label>新密码<input v-model="newPassword" type="password" required
          :minlength="PASSWORD_MIN_LENGTH" :maxlength="PASSWORD_MAX_LENGTH" autocomplete="new-password"></label>
        <button :disabled="state.loading">重置密码</button>
      </form>
    </div>
    <form class="toolbar" @submit.prevent="search">
      <label>检索读者<input v-model="keyword" :maxlength="SEARCH_MAX_LENGTH" placeholder="姓名或用户名"></label>
      <button>搜索</button>
    </form>
    <RequestStatus :state="listState" />
    <div class="table-wrap" :aria-busy="listState.loading">
      <table>
        <thead><tr><th>用户名</th><th>姓名</th><th>状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="reader in result.items" :key="reader.id">
            <td>{{ reader.username }}</td><td>{{ reader.name }}</td>
            <td><StatusBadge v-if="!reader.is_active" status="inactive" /><span v-else>启用</span></td>
            <td class="actions">
              <button class="ghost" :disabled="state.loading" @click="edit(reader)">编辑</button>
              <button class="ghost" :disabled="state.loading" @click="toggle(reader)">{{ reader.is_active ? '停用' : '启用' }}</button>
            </td>
          </tr>
          <tr v-if="!listState.loading && !listState.error && !result.items.length"><td colspan="4">暂无读者</td></tr>
        </tbody>
      </table>
    </div>
    <PageNav :page="result.page" :total="result.total" :next="result.page * result.size < result.total"
             :busy="listState.loading" @change="page = $event" />
  </section>
</template>
