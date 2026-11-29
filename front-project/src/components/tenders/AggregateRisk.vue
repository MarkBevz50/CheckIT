<template>
  <div :class="['agg-risk', `agg-risk--${aggregate.risk_level}`]" data-test="aggregate-risk">
    <div class="agg-risk__head">
      <AppIcon name="bar" :size="16" />
      <span class="agg-risk__title">Бюджет проти ринку</span>
      <AppBadge :variant="badgeVariant">{{ levelLabel }}</AppBadge>
    </div>

    <p class="agg-risk__path" data-test="path">{{ pathText }}</p>

    <div v-if="!insufficient" class="agg-risk__metrics">
      <div class="agg-risk__metric">
        <span class="agg-risk__label">{{ tenderLabel }}</span>
        <span class="agg-risk__value num">{{ money(aggregate.tender_total) }} ₴</span>
      </div>
      <div class="agg-risk__metric">
        <span class="agg-risk__label">Ринкова оцінка</span>
        <span class="agg-risk__value num">{{ money(aggregate.market_total) }} ₴</span>
      </div>
      <div class="agg-risk__metric">
        <span class="agg-risk__label">Відхилення</span>
        <span :class="['agg-risk__value num', aggregate.deviation_pct > 0 ? 'price-higher' : 'price-lower']">
          {{ aggregate.deviation_pct >= 0 ? '+' : '' }}{{ aggregate.deviation_pct }}%
        </span>
      </div>
    </div>

    <p class="agg-risk__reason" data-test="reason">
      {{ aggregate.reason }}
      <span class="agg-risk__coverage num" data-test="coverage">{{ coverageText }}</span>
    </p>

    <p
      v-if="aggregate.vat_note"
      :class="['agg-risk__vat', { 'agg-risk__vat--warn': vatWarning }]"
      data-test="vat-note"
    >
      {{ aggregate.vat_note }}
    </p>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import AppIcon from '@/components/AppIcon.vue'
import AppBadge from '@/components/AppBadge.vue'

const props = defineProps({
  aggregate: { type: Object, required: true },
})

const LABELS = {
  high: 'Високий',
  medium: 'Середній',
  low: 'Низький',
  insufficient_data: 'Недостатньо даних',
}
const VARIANTS = { high: 'danger', medium: 'warn', low: 'info', insufficient_data: 'slate' }

const insufficient = computed(() => props.aggregate.risk_level === 'insufficient_data')
const levelLabel = computed(() => LABELS[props.aggregate.risk_level] || props.aggregate.risk_level)
const badgeVariant = computed(() => VARIANTS[props.aggregate.risk_level] || 'slate')
const vatWarning = computed(() => props.aggregate.vat_basis_normalized === false || props.aggregate.vat_approximate === true)
const marketOnly = computed(() => props.aggregate.path === 'market_only')

const pathText = computed(() =>
  marketOnly.value
    ? 'Порівняння з бюджетом усього тендера: цін за позиціями в тендері немає'
    : 'Порівняння за тендерними цінами позицій, що мають ринкову оцінку',
)
const tenderLabel = computed(() => (marketOnly.value ? 'Бюджет тендера' : 'Тендерна вартість'))
const coverageText = computed(() => {
  const a = props.aggregate
  return a.coverage_basis === 'value'
    ? `Покриття за вартістю: ${a.coverage_pct}% (потрібно від ${a.min_coverage_pct}%)`
    : `Позицій з ринковою оцінкою: ${a.items_with_estimate} з ${a.items_total}`
})

const money = (value) =>
  value == null ? '—' : Number(value).toLocaleString('uk-UA', { maximumFractionDigits: 2 })
</script>

<style scoped>
.agg-risk {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.agg-risk--high { border-color: var(--color-red-100); background: var(--color-red-50); }
.agg-risk--medium { border-color: var(--color-warning-border); background: var(--color-warning-bg); }
.agg-risk--low { border-color: var(--color-green-100); background: var(--color-green-50); }
.agg-risk--insufficient_data { background: var(--color-bg-subtle); }

[data-theme="dark"] .agg-risk--high { background: rgba(220, 38, 38, 0.10); }
[data-theme="dark"] .agg-risk--medium { background: rgba(217, 119, 6, 0.10); }
[data-theme="dark"] .agg-risk--low { background: rgba(16, 185, 129, 0.10); }

.agg-risk__head { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-2); color: var(--color-heading); }
.agg-risk__title { font-size: var(--text-md); font-weight: var(--font-semibold); flex: 1; min-width: 0; }
.agg-risk__path,
.agg-risk__reason,
.agg-risk__vat { margin: 0; font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.55; overflow-wrap: anywhere; }
.agg-risk__vat--warn { color: var(--color-warning); }
.agg-risk__metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr)); gap: var(--space-3); }
.agg-risk__metric {
  display: flex; flex-direction: column; gap: 4px; padding: var(--space-3);
  border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-surface);
}
.agg-risk__label { font-size: var(--text-xs); text-transform: uppercase; letter-spacing: var(--tracking-wider); color: var(--color-text-secondary); }
.agg-risk__value { font-size: var(--text-xl); font-weight: var(--font-semibold); color: var(--color-heading); overflow-wrap: anywhere; }
.agg-risk__coverage { display: block; margin-top: 4px; }
</style>
