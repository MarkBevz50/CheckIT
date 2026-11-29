<template>
  <div v-if="items.length" class="alert alert-info skipped" data-test="skipped">
    <strong data-test="count">Пропущено позицій: {{ items.length }}</strong>
    <ul class="skipped__list">
      <li v-for="(item, idx) in items" :key="idx" data-test="skipped-item">
        №{{ item.position }}{{ item.name ? `: ${item.name}` : '' }} ({{ item.reason }})
      </li>
    </ul>
  </div>
</template>

<script setup>
defineProps({
  items: { type: Array, default: () => [] },
})
</script>

<style scoped>
.skipped { display: flex; flex-direction: column; gap: var(--space-2); font-size: 12.5px; line-height: 1.5; overflow-wrap: anywhere; }
.skipped__list { margin: 0; padding-left: var(--space-5); }
</style>
