<template>
  <AppModal v-model="open" title="Імпорт з Prozorro" max-width="520px">
    <div class="import-body">
      <p class="import-hint">
        Введіть ID закупівлі — checkIT завантажить позиції, замовника
        та документи. Це займе 5–10 секунд.
      </p>

      <FormGroup label="ID закупівлі">
        <input
          class="app-input mono"
          v-model.trim="prozorroId"
          placeholder="UA-2024-01-01-000001-a"
          @keydown.enter="handleImport"
        />
      </FormGroup>

      <div class="alert alert-info import-callout">
        <AppIcon name="info" :size="14" class="import-callout__icon" />
        <span>Імпорт додає тендер до вашого списку. Аналіз запускається окремо.</span>
      </div>

      <div v-if="error" class="alert alert-error">{{ error }}</div>

      <SkippedItemsNotice :items="skipped" />
    </div>

    <template #footer>
      <template v-if="importedTender">
        <AppButton @click="openImported">Відкрити тендер</AppButton>
      </template>
      <template v-else>
        <AppButton variant="secondary" @click="close">Скасувати</AppButton>
        <AppButton :disabled="!prozorroId || loading" :loading="loading" @click="handleImport">
          Імпортувати
        </AppButton>
      </template>
    </template>
  </AppModal>
</template>

<script>
import { ref, watch } from 'vue'
import AppModal from '@/components/AppModal.vue'
import AppButton from '@/components/AppButton.vue'
import AppIcon from '@/components/AppIcon.vue'
import FormGroup from '@/components/FormGroup.vue'
import SkippedItemsNotice from '@/components/tenders/SkippedItemsNotice.vue'
import { useTendersStore } from '@/stores/tenders'

export default {
  name: 'TenderImportModal',
  components: { AppModal, AppButton, AppIcon, FormGroup, SkippedItemsNotice },
  props: {
    modelValue: { type: Boolean, default: true },
  },
  emits: ['close', 'imported', 'update:modelValue'],
  setup(props, { emit }) {
    const store = useTendersStore()
    const open = ref(props.modelValue ?? true)
    const prozorroId = ref('')
    const loading = ref(false)
    const error = ref(null)
    const skipped = ref([])
    const importedTender = ref(null)

    watch(() => props.modelValue, (v) => { open.value = v })
    watch(open, (v) => {
      emit('update:modelValue', v)
      if (!v) emit('close')
    })

    const close = () => { open.value = false }

    const handleImport = async () => {
      if (!prozorroId.value || loading.value) return
      loading.value = true
      error.value = null
      try {
        const tender = await store.importFromProzorro(prozorroId.value)
        if (tender?.skipped_items?.length) {
          // some items were not imported: show which, and let the user open the tender when they have read it
          skipped.value = tender.skipped_items
          importedTender.value = tender
          return
        }
        emit('imported', tender)
        close()
      } catch (err) {
        error.value = err.response?.data?.detail || err.message || 'Помилка імпорту'
      } finally {
        loading.value = false
      }
    }

    const openImported = () => {
      emit('imported', importedTender.value)
      close()
    }

    return { open, prozorroId, loading, error, skipped, importedTender, handleImport, openImported, close }
  },
}
</script>

<style scoped>
.import-body {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.import-hint {
  font-size: var(--text-base);
  color: var(--color-text-secondary);
  line-height: 1.55;
  margin: 0;
}

.import-callout {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  font-size: 12.5px;
  line-height: 1.5;
}

.import-callout__icon {
  flex-shrink: 0;
  margin-top: 2px;
}
</style>
