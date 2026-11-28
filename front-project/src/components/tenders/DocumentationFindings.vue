<template>
  <section v-if="findings.length" class="doc-findings" data-test="doc-findings">
    <h3 class="doc-findings__title">Потребують перевірки</h3>
    <p class="doc-findings__note" data-test="note">
      Знахідки визначено автоматично і поки неточно; це підказки для ручної перевірки, а не висновок про порушення.
    </p>
    <p class="doc-findings__hint">Вони не входять у загальний бал ризику.</p>
    <ul class="doc-findings__list">
      <li v-for="(f, idx) in findings" :key="idx" class="doc-findings__item" data-test="doc-finding">
        <span class="doc-findings__type" data-test="title">{{ findingTitle(f.type) }}</span>
        <blockquote v-if="f.text" class="doc-findings__quote">{{ f.text }}</blockquote>
        <p v-if="f.explanation" class="doc-findings__why">{{ f.explanation }}</p>
      </li>
    </ul>
  </section>
</template>

<script setup>
import { findingTitle } from '@/utils/risk'

defineProps({
  findings: { type: Array, default: () => [] },
})
</script>

<style scoped>
.doc-findings {
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  padding: var(--space-5);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.doc-findings__title { margin: 0; font-size: var(--text-md); font-weight: var(--font-semibold); color: var(--color-heading); }
.doc-findings__note { margin: 0; font-size: var(--text-sm); color: var(--color-warning); line-height: 1.55; }
.doc-findings__hint { margin: 0; font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.55; }
.doc-findings__list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-3); }
.doc-findings__item { display: flex; flex-direction: column; gap: 6px; padding-top: var(--space-3); border-top: 1px solid var(--color-border); }
.doc-findings__item:first-child { border-top: none; padding-top: 0; }
.doc-findings__type { font-weight: var(--font-semibold); color: var(--color-heading); overflow-wrap: anywhere; }
.doc-findings__quote {
  margin: 0; padding-left: var(--space-3); border-left: 3px solid var(--color-border);
  color: var(--color-text-secondary); font-size: var(--text-sm); line-height: 1.55; overflow-wrap: anywhere;
}
.doc-findings__why { margin: 0; font-size: var(--text-sm); color: var(--color-text-secondary); overflow-wrap: anywhere; }
</style>
