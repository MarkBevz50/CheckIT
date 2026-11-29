<template>
  <div class="risk-score" data-test="risk-score">
    <div :class="['risk-score__orb', `risk-${risk.risk_level}`]">
      <span class="num" data-test="score">{{ insufficient ? '—' : risk.risk_score }}</span>
      <small v-if="!insufficient">/ 100</small>
    </div>
    <div>
      <h3 class="risk-score__title" data-test="title">{{ title }}</h3>
      <div v-if="basis" class="risk-score__basis" data-test="basis">
        {{ basis.text }}
        <strong v-if="basis.single" class="risk-score__single" data-test="single">{{ basis.singleText }}</strong>
      </div>
      <div v-if="share" class="risk-score__share" data-test="share">{{ share }}</div>
      <div v-if="!insufficient" class="risk-score__sub num" data-test="sub">
        Ціна: <strong>{{ risk.price_risk_score }}</strong>/50
        <template v-if="risk.documentation_findings_in_score">
          · Вимоги: <strong>{{ risk.discriminatory_risk_score }}</strong>/50
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { alarmShare, isInsufficient, scoreBasis } from '@/utils/risk'

const props = defineProps({
  risk: { type: Object, required: true },
  label: { type: String, default: '' },
})

const insufficient = computed(() => isInsufficient(props.risk))
const basis = computed(() => scoreBasis(props.risk))
const share = computed(() => alarmShare(props.risk))
const title = computed(() => (insufficient.value ? 'Недостатньо даних' : props.label))
</script>

<style scoped>
.risk-score {
  display: flex;
  align-items: center;
  gap: var(--space-4);
  padding: var(--space-5);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.risk-score__orb {
  flex-shrink: 0;
  white-space: nowrap;
  display: inline-flex;
  align-items: baseline;
  justify-content: center;
  padding: var(--space-4) var(--space-5);
  border-radius: var(--radius-lg);
  background: var(--color-bg-subtle);
  font-size: var(--text-4xl);
  font-weight: var(--font-semibold);
  color: var(--color-heading);
  font-variant-numeric: tabular-nums;
}

.risk-score__orb.risk-high { color: var(--color-danger); background: var(--color-red-50); }
.risk-score__orb.risk-medium { color: var(--color-warning); background: var(--color-warning-bg); }
.risk-score__orb.risk-low { color: var(--color-primary); background: var(--color-green-50); }
.risk-score__orb.risk-insufficient_data { color: var(--color-text-secondary); background: var(--color-bg-subtle); }

.risk-score__orb small {
  margin-left: 4px;
  font-size: var(--text-base);
  color: var(--color-text-secondary);
}

.risk-score__basis { margin-top: 2px; font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.5; overflow-wrap: anywhere; }
.risk-score__share { margin-top: 2px; font-size: var(--text-sm); color: var(--color-text); line-height: 1.5; overflow-wrap: anywhere; }
.risk-score__single { display: block; color: var(--color-warning); font-weight: var(--font-semibold); }

.risk-score__title {
  font-size: var(--text-lg);
  font-weight: var(--font-semibold);
}

.risk-score__sub {
  margin-top: 4px;
  font-size: var(--text-sm);
  color: var(--color-text-secondary);
}
</style>
