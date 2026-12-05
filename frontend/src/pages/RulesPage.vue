<script setup>
import { reactive, watch } from 'vue'
import { useRequest } from '../api.js'
import { useGet } from '../useGet.js'
import RequestStatus from '../components/RequestStatus.vue'

const props = defineProps({ api: Function })
const { state, run } = useRequest()
const { data, state: ruleState, refresh } = useGet(props.api, '/rules')
const rules = reactive({ max_books: '', loan_days: '', max_renewals: '' })

function matchesDraft(value) {
  return value && Object.keys(rules).every(key => rules[key] === value[key])
}

watch(data, (value, previous) => {
  if (!previous || matchesDraft(previous)) Object.assign(rules, value)
})

function save() {
  return run(async () => {
    const draft = { ...rules }
    const updated = await props.api('/rules', 'PUT', draft)
    if (matchesDraft(draft)) Object.assign(rules, updated)
  }, '借阅规则已更新')
}
</script>

<template>
  <section>
    <RequestStatus :state="state" />
    <RequestStatus :state="ruleState" />
    <form class="panel rules" :aria-busy="ruleState.loading" @submit.prevent="save">
      <label>每人最大借阅数量<input v-model.number="rules.max_books" :disabled="!data" type="number" min="1" max="100" required></label>
      <label>借阅期限（天）<input v-model.number="rules.loan_days" :disabled="!data" type="number" min="1" max="365" required></label>
      <label>每笔最多续借次数<input v-model.number="rules.max_renewals" :disabled="!data" type="number" min="0" max="10" required></label>
      <button :disabled="state.loading || !data">保存规则</button>
      <p class="muted">修改期限后，下一次借阅或续借按新期限计算。</p>
    </form>
    <button v-if="ruleState.error" class="ghost" @click="refresh">重试</button>
  </section>
</template>
