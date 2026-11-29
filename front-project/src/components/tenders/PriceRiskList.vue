<template>
  <ul v-if="items.length" class="risk-list" data-test="price-risk-list">
    <li v-for="(pd, idx) in items" :key="'pd-' + idx" class="risk-item" data-test="price-risk-item">
      <span :class="['risk-item__icon', `risk-${pd.below_market ? 'info' : pd.risk_level}`]">
        <AppIcon name="alert" :size="14" />
      </span>
      <div class="risk-item__body">
        <div class="risk-item__head">
          <span class="risk-item__name">{{ pd.item_name }}</span>
          <AppBadge :variant="itemVariant(pd)" data-test="badge">{{ itemLabel(pd) }}</AppBadge>
        </div>
        <div v-if="pd.excluded_reason" class="risk-item__excluded" data-test="excluded-reason">
          Виключено з балу: {{ excludedTitle(pd.excluded_reason).toLowerCase() }}. Перевірте одиниці.
        </div>
        <div v-if="pd.insufficient_reason === 'pack_unknown'" class="risk-item__excluded" data-test="pack-unknown">
          Розмір упаковки не вказано: такі пропозиції не порівнюються і не дають тривоги.
        </div>
        <div v-if="pd.reason" class="risk-item__desc" data-test="reason">{{ pd.reason }}</div>
        <details v-if="pd.observations_detail && pd.observations_detail.length" class="risk-item__obs" data-test="observations">
          <summary>Спостереження ({{ pd.observations_detail.length }})</summary>
          <ul>
            <li v-for="(o, i) in pd.observations_detail" :key="i" data-test="observation">
              <a v-if="o.url" :href="o.url" target="_blank" rel="noopener" class="risk-item__obs-link">{{ o.title || o.url }}</a>
              <span v-else>{{ o.title }}</span>
              <span class="risk-item__obs-line num">
                {{ o.store ? o.store + ': ' : '' }}ціна {{ money(o.raw_price) }} ₴, {{ observationText(o) }}<template v-if="o.status === 'ok'">, за одиницю {{ money(o.unit_price) }} ₴</template>
              </span>
            </li>
          </ul>
        </details>
        <div class="risk-item__stats num">
          <span v-if="pd.tender_price">Тендер: {{ money(pd.tender_price) }} ₴</span>
          <span v-if="pd.tender_price_with_vat && pd.tender_price_with_vat !== pd.tender_price">З ПДВ: {{ money(pd.tender_price_with_vat) }} ₴</span>
          <span v-if="pd.median_market_price">Ринок: {{ money(pd.median_market_price) }} ₴</span>
          <span v-if="pd.deviation_pct != null">Відхилення: {{ pd.deviation_pct }}%</span>
        </div>
      </div>
    </li>
  </ul>
</template>

<script setup>
import AppIcon from '@/components/AppIcon.vue'
import AppBadge from '@/components/AppBadge.vue'
import { excludedTitle, itemLabel, itemVariant, observationText } from '@/utils/risk'

defineProps({
  items: { type: Array, default: () => [] },
})

const money = (value) =>
  value == null ? '—' : Number(value).toLocaleString('uk-UA', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
</script>

<style scoped>
.risk-list {
  display: flex;
  flex-direction: column;
  gap: 0;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.risk-item {
  display: flex;
  gap: var(--space-3);
  padding: var(--space-5);
  border-bottom: 1px solid var(--color-border);
  background: var(--color-surface);
}

.risk-item:last-child { border-bottom: none; }

.risk-item__icon {
  flex-shrink: 0;
  width: 28px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: var(--radius-md);
  background: var(--color-bg-subtle);
  border: 1px solid var(--color-border);
  color: var(--color-text-secondary);
}

.risk-item__icon.risk-high { color: var(--color-danger); background: var(--color-red-50); border-color: var(--color-red-100); }
.risk-item__icon.risk-medium { color: var(--color-warning); background: var(--color-warning-bg); border-color: var(--color-warning-border); }
.risk-item__icon.risk-low { color: var(--color-info); background: var(--color-info-bg); border-color: var(--color-info-border); }
.risk-item__icon.risk-excluded,
.risk-item__icon.risk-unknown {
  color: var(--color-text-secondary);
  background: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.risk-item__body { flex: 1; min-width: 0; }

.risk-item__head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-wrap: wrap;
}

.risk-item__name {
  font-size: var(--text-md);
  font-weight: var(--font-semibold);
}

.risk-item__desc {
  margin-top: 6px;
  font-size: 13.5px;
  color: var(--color-text-secondary);
  line-height: 1.55;
}

.risk-item__quote {
  margin-top: 8px;
  padding: var(--space-3) var(--space-4);
  border-left: 2px solid var(--color-border);
  font-size: var(--text-sm);
  color: var(--color-text);
  font-style: italic;
  background: var(--color-bg-subtle);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
}

.risk-item__stats {
  margin-top: 8px;
  display: flex;
  gap: var(--space-4);
  flex-wrap: wrap;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}

.risk-item__icon.risk-incomparable,
.risk-item__icon.risk-insufficient_data,
.risk-item__icon.risk-info {
  color: var(--color-text-secondary);
  background: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.risk-item__obs { margin-top: 6px; font-size: var(--text-sm); color: var(--color-text-secondary); }
.risk-item__obs summary { cursor: pointer; padding: 10px 0; min-height: 44px; display: flex; align-items: center; }
.risk-item__obs ul { margin: 0; padding: 0; list-style: none; display: flex; flex-direction: column; gap: var(--space-3); }
.risk-item__obs li { display: flex; flex-direction: column; gap: 2px; }
.risk-item__obs-link { color: var(--color-primary); overflow-wrap: anywhere; display: inline-block; padding: 6px 0; min-height: 44px; }
.risk-item__obs-line { overflow-wrap: anywhere; }

.risk-item__excluded {
  margin-top: 4px;
  font-size: var(--text-sm);
  color: var(--color-warning);
  overflow-wrap: anywhere;
}
</style>
