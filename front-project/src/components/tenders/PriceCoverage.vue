<template>
  <div class="coverage" data-test="coverage">
    <p class="coverage__main" data-test="scored">
      Оцінено {{ summary.items_scored }} з {{ summary.items_total }} позицій
      <span v-if="summary.items_below_market" data-test="below"> (з них {{ summary.items_below_market }} з ціною нижчою за ринок: це інформація, не ризик)</span>
    </p>
    <p v-if="summary.offers_converted" class="coverage__rest" data-test="converted">
      Ціни {{ summary.offers_converted }} пропозицій перераховано на одиницю тендера (упаковка з назви чи даних магазину).
    </p>
    <p v-if="parts.length" class="coverage__rest" data-test="excluded">
      Не враховано в балі: {{ parts.map((p) => p.text).join('; ') }}.
    </p>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { coverageParts } from '@/utils/risk'

const props = defineProps({
  summary: { type: Object, required: true },
})

const parts = computed(() => coverageParts(props.summary))
</script>

<style scoped>
.coverage { display: flex; flex-direction: column; gap: 4px; font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.55; }
.coverage p { margin: 0; overflow-wrap: anywhere; }
.coverage__main { color: var(--color-heading); font-weight: var(--font-medium); }
</style>
