<script setup>
defineProps({ page: Number, next: Boolean, busy: Boolean, total: Number })
defineEmits(['change'])
</script>

<template>
  <div class="pagination" aria-label="分页">
    <button type="button" class="ghost" :disabled="busy || page <= 1" @click="$emit('change', page - 1)">上一页</button>
    <span>第 {{ page }} 页<span v-if="total != null"> · 共 {{ total }} 条</span></span>
    <button type="button" class="ghost" :disabled="busy || !next" @click="$emit('change', page + 1)">下一页</button>
  </div>
</template>
