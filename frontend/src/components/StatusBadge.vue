<script setup>
import { INVENTORY_STATUS_LABELS, RESERVATION_STATUS_LABELS } from '../statuses.js'

defineProps({ status: { type: String, required: true } })
const labels = {
  available: '在馆', borrowed: '借出', returned: '已归还', overdue: '逾期', inactive: '停用',
  ...INVENTORY_STATUS_LABELS, ...RESERVATION_STATUS_LABELS,
}
</script>

<template>
  <span class="status" :data-status="status">{{ labels[status] ?? status }}</span>
</template>
