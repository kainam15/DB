<script setup>
defineProps({ state: { type: Object, required: true } })
</script>

<template>
  <p v-if="state.error" class="error" role="alert">{{ state.error }}</p>
  <p v-else-if="state.loading" class="muted" role="status">正在处理…</p>
  <p v-else-if="state.notice" class="notice" role="status">{{ state.notice }}</p>
</template>
