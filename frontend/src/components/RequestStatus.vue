<script setup>
defineProps({ state: { type: Object, required: true }, showLoading: Boolean })
</script>

<template>
  <p v-if="state.error" class="error" role="alert">{{ state.error }}</p>
  <p v-else-if="state.loading && (showLoading || !state.hasData)" class="muted" role="status">正在处理…</p>
  <p v-else-if="state.notice" class="notice" role="status">{{ state.notice }}</p>
</template>
