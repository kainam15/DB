<script setup>
import { onMounted, ref } from 'vue'
import { useRequest } from '../api.js'
import RequestStatus from '../components/RequestStatus.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const rules = ref(null)

async function load() {
  rules.value = await props.api('/rules')
}

function save() {
  return run(async () => {
    rules.value = await props.api('/rules', 'PUT', rules.value)
  }, '借阅规则已更新')
}

onMounted(() => run(load))
</script>

<template>
  <section :aria-busy="state.loading">
    <RequestStatus :state="state" />
    <form v-if="rules" class="panel rules" @submit.prevent="save">
      <label>每人最大借阅数量<input v-model.number="rules.max_books" type="number" min="1" max="100" required></label>
      <label>借阅期限（天）<input v-model.number="rules.loan_days" type="number" min="1" max="365" required></label>
      <label>每笔最多续借次数<input v-model.number="rules.max_renewals" type="number" min="0" max="10" required></label>
      <button :disabled="state.loading">保存规则</button>
      <p class="muted">修改期限后，下一次借阅或续借按新期限计算。</p>
    </form>
    <button v-else-if="state.error" class="ghost" @click="run(load)">重试</button>
  </section>
</template>
