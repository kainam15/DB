<script setup>
import { ref } from 'vue'
import { useRequest } from '../api.js'
import { PASSWORD_MAX_LENGTH, USERNAME_MAX_LENGTH } from '../validation.js'
import RequestStatus from '../components/RequestStatus.vue'

const props = defineProps({ api: { type: Function, required: true }, message: String })
const emit = defineEmits(['signed-in'])
const username = ref('')
const password = ref('')
const showDemo = import.meta.env.VITE_SHOW_DEMO === '1'
const { state, run } = useRequest()

function login() {
  return run(async () => {
    emit('signed-in', await props.api('/login', 'POST', { username: username.value, password: password.value }))
  })
}
</script>

<template>
  <div class="login">
    <section class="login-card">
      <h1>校园图书借阅管理系统</h1>
      <p v-if="message && !state.loading && !state.error" role="status" class="muted">{{ message }}</p>
      <form @submit.prevent="login">
        <label>用户名<input v-model="username" required :maxlength="USERNAME_MAX_LENGTH" autocomplete="username"></label>
        <label>密码<input v-model="password" required type="password" :maxlength="PASSWORD_MAX_LENGTH" autocomplete="current-password"></label>
        <button :disabled="state.loading">登录</button>
      </form>
      <RequestStatus :state="state" />
      <p v-if="showDemo" class="muted">本地演示账号 admin 或 student，密码 demo1234</p>
    </section>
  </div>
</template>
