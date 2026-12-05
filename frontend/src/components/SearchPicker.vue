<script setup>
import { computed, nextTick, onDeactivated, ref, useId, watch } from 'vue'
import { query } from '../api.js'
import { useGet, usePagedList } from '../useGet.js'
import { SEARCH_MAX_LENGTH } from '../validation.js'
import PageNav from './PageNav.vue'
import RequestStatus from './RequestStatus.vue'

const props = defineProps({
  api: Function, path: String, label: String, format: Function, filters: Object,
  placeholder: { type: String, default: '请选择' }, disabled: Boolean,
})
const selection = defineModel()
const id = useId()
const input = ref(null)
const trigger = ref(null)
const open = ref(false)
const keyword = ref('')
const applied = ref('')
const { current, state, page } = usePagedList(props.api, props.path, () => open.value
  ? { ...props.filters, q: applied.value, include_total: false }
  : null)
const options = computed(() => keyword.value.trim() === applied.value ? current.value : null)

// 已选项也按相同业务条件复查。馆藏借出或读者停用时，清除已不可用的选择。
const { current: selected, state: selectedState } = useGet(props.api, () => selection.value
  ? `${props.path}?${query({ ...props.filters, id: selection.value.id, page: 1, size: 1, include_total: false })}`
  : null)
watch(selected, value => {
  if (value) selection.value = value.items[0] ?? null
})

// 只合并快速键入产生的检索，切换页面和选择选项立即响应。
watch(keyword, (value, _, onCleanup) => {
  const timer = setTimeout(() => {
    page.value = 1
    applied.value = value.trim()
  }, 180)
  onCleanup(() => clearTimeout(timer))
})

async function toggle() {
  open.value = !open.value
  if (open.value) {
    await nextTick()
    input.value?.focus()
  }
}

function close() {
  open.value = false
}

function choose(value) {
  selection.value = value
  close()
  trigger.value?.focus()
}

function leave(event) {
  if (!event.currentTarget.contains(event.relatedTarget)) close()
}

function escape(event) {
  if (!open.value) return
  event.preventDefault()
  event.stopPropagation()
  close()
  trigger.value?.focus()
}

function changePage(target) {
  page.value = target
  input.value?.focus()
}

onDeactivated(close)
</script>

<template>
  <div class="picker" @focusout="leave" @keydown.esc="escape">
    <span :id="`${id}-label`" class="picker-label">{{ label }}</span>
    <button ref="trigger" type="button" class="picker-trigger" :aria-expanded="open" :aria-controls="id"
            :aria-labelledby="`${id}-label ${id}-value`" :disabled="disabled" @click="toggle">
      <span :id="`${id}-value`">{{ selection ? format(selection) : placeholder }}</span>
      <span aria-hidden="true">▾</span>
    </button>
    <RequestStatus v-if="selectedState.error" :state="selectedState" />
    <div v-if="open" :id="id" class="picker-options" :aria-busy="state.loading">
      <input ref="input" v-model="keyword" type="search" :aria-label="`搜索${label}`"
             :maxlength="SEARCH_MAX_LENGTH" autocomplete="off" @keydown.enter.prevent>
      <button v-if="selection" type="button" class="option" @click="choose(null)">清除选择</button>
      <RequestStatus :state="state" show-loading />
      <template v-if="options && !state.loading">
        <button v-for="row in options.items" :key="row.id" type="button" class="option" @click="choose(row)">
          {{ format(row) }}
        </button>
        <p v-if="!options.items.length && !state.error" class="muted">无匹配选项</p>
        <PageNav v-if="options.page > 1 || options.next" :page="options.page" :next="options.next"
                 @change="changePage" />
      </template>
    </div>
  </div>
</template>

<style scoped>
.picker { position: relative; flex: 1; min-width: 160px; }
.picker-label { display: block; margin-bottom: 4px; font-size: 14px; color: #525252; }
.picker-trigger {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  width: 100%; background: #f4f4f4; border-bottom: 1px solid #8d8d8d; color: #161616; text-align: left;
}
.picker-trigger span:first-child { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.picker-trigger:hover { background: #e0e0e0; }
.picker-options {
  position: absolute; z-index: 2; background: #fff; border: 1px solid #e0e0e0;
  width: max(100%, 260px); max-height: 340px; overflow: auto; padding: 8px;
  box-shadow: 0 4px 12px #0002;
}
.option { display: block; width: 100%; background: #fff; color: #161616; text-align: left; }
.option:hover { background: #e5efff; }
.picker-options :deep(.pagination) { justify-content: space-between; gap: 4px; }
.picker-options :deep(.pagination button) { padding-inline: 8px; }
@media (max-width: 750px) {
  .picker-options { width: 100%; }
}
</style>
