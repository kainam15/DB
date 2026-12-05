<script setup>
defineProps({ status: { type: String, required: true } })
const labels = {
  available: '在馆', borrowed: '借出', returned: '已归还', overdue: '逾期', inactive: '停用',
  lost: '遗失', retired: '报废', waiting: '等待中', fulfilled: '已借出', cancelled: '已取消',
}
</script>

<template>
  <span class="status" :data-status="status">{{ labels[status] ?? status }}</span>
</template>
