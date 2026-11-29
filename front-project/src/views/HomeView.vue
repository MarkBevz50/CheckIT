<template>
  <div class="home">
    <section class="home__hero">
      <h1 class="home__title">Перевірте ціни тендера</h1>
      <p class="home__subtitle">
        Введіть номер закупівлі з Prozorro. checkIT імпортує позиції, порівняє ціни з ринком і покаже ознаки
        ризику з доказами.
      </p>

      <form class="home__form" novalidate @submit.prevent="check">
        <label class="home__label" for="tender-number">Номер тендера (UA-… або hex-ID)</label>
        <div class="home__row">
          <input
            id="tender-number"
            v-model="number"
            class="app-input mono home__input"
            type="text"
            inputmode="text"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
            placeholder="UA-2026-07-03-009246-a"
            :disabled="busy"
            data-test="number"
          />
          <AppButton class="home__submit" type="submit" :disabled="busy" :loading="busy" data-test="submit">
            {{ busy ? 'Імпортуємо…' : 'Перевірити' }}
          </AppButton>
        </div>
        <p v-if="error" class="home__error" role="alert" data-test="error">{{ error }}</p>
        <p v-else class="home__hint">Можна вставити й посилання з prozorro.gov.ua.</p>
      </form>

      <div v-if="imported" class="home__skipped" data-test="skipped-block">
        <SkippedItemsNotice :items="imported.skipped_items || []" />
        <AppButton class="home__open" data-test="open" @click="open(imported)">Відкрити тендер</AppButton>
      </div>
    </section>

    <section class="home__what">
      <h2 class="home__what-title">Що перевіряється</h2>
      <ul class="home__cards">
        <li class="home__card">
          <h3>Ціни</h3>
          <p>
            Ціну кожної позиції порівнюємо з ринком за одиницю тендера: з урахуванням ПДВ і розміру упаковки.
          </p>
        </li>
        <li class="home__card">
          <h3>Ризик</h3>
          <p>Бал показує, на скількох позиціях він стоїть і яку частку вартості займають позиції з тривогою.</p>
        </li>
        <li class="home__card">
          <h3>Документація</h3>
          <p>Вимоги, які варто перевірити вручну, з цитатою з документа.</p>
        </li>
        <li class="home__card">
          <h3>Докази</h3>
          <p>До кожного числа є джерело: пропозиція магазину, її ціна, упаковка й коефіцієнт.</p>
        </li>
      </ul>
      <p class="home__note">
        Ознака ризику це підстава для перевірки, а не доказ порушення.
        <router-link to="/method">Як ми рахуємо</router-link>
      </p>
    </section>
  </div>
</template>

<script>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useTendersStore } from '@/stores/tenders'
import AppButton from '@/components/AppButton.vue'
import SkippedItemsNotice from '@/components/tenders/SkippedItemsNotice.vue'
import { PENDING_TENDER_KEY, parseTenderNumber } from '@/utils/tenderNumber'

export default {
  name: 'HomeView',
  components: { AppButton, SkippedItemsNotice },
  setup() {
    const router = useRouter()
    const auth = useAuthStore()
    const store = useTendersStore()
    const number = ref('')
    const busy = ref(false)
    const error = ref('')
    const imported = ref(null)

    const open = (tender) => router.push(`/tenders/${tender.id}`)

    const check = async () => {
      if (busy.value) return
      error.value = ''
      imported.value = null
      const parsed = parseTenderNumber(number.value)
      if (!parsed) {
        error.value = 'Не схоже на номер тендера. Потрібен UA-ID (UA-2026-07-03-009246-a) або 32-символьний ID.'
        return
      }
      number.value = parsed.value
      if (!auth.isAuthenticated) {
        // a guest signs in first; the number waits and the check continues when they are back
        try { sessionStorage.setItem(PENDING_TENDER_KEY, parsed.value) } catch { /* storage may be blocked */ }
        router.push('/signin')
        return
      }
      busy.value = true
      try {
        const tender = await store.importFromProzorro(parsed.value)
        if (tender?.skipped_items?.length) {
          imported.value = tender // say which items were not imported, then let the user open the tender
          return
        }
        open(tender)
      } catch (err) {
        if (err.response?.status === 409) {
          const existing = await store.findByProzorroId(parsed.value)
          if (existing) return open(existing)
        }
        error.value = err.response?.data?.detail || err.message || 'Не вдалося імпортувати тендер'
      } finally {
        busy.value = false
      }
    }

    onMounted(() => {
      let pending = null
      try { pending = sessionStorage.getItem(PENDING_TENDER_KEY) } catch { /* storage may be blocked */ }
      if (pending && auth.isAuthenticated) {
        try { sessionStorage.removeItem(PENDING_TENDER_KEY) } catch { /* ignore */ }
        number.value = pending
        check()
      }
    })

    return { number, busy, error, imported, check, open }
  },
}
</script>

<style scoped>
.home {
  padding: calc(var(--header-height) + var(--space-10)) var(--space-4) var(--space-12);
  max-width: 880px;
  margin: 0 auto;
}

.home__hero { text-align: center; }

.home__title {
  font-size: clamp(1.75rem, 5vw, 2.5rem);
  font-weight: var(--font-semibold);
  letter-spacing: var(--tracking-display);
  line-height: 1.15;
}

.home__subtitle {
  margin: var(--space-3) auto var(--space-8);
  max-width: 620px;
  font-size: var(--text-lg);
  color: var(--color-text-secondary);
  line-height: 1.55;
}

.home__form { text-align: left; max-width: 640px; margin: 0 auto; }

.home__label {
  display: block;
  margin-bottom: var(--space-2);
  font-size: var(--text-sm);
  font-weight: var(--font-medium);
  color: var(--color-heading);
}

.home__row { display: flex; gap: var(--space-2); flex-wrap: wrap; }

.home__input { flex: 1 1 260px; min-width: 0; min-height: 44px; }

.home__submit { flex: 1 1 140px; }

.home__hint,
.home__error { margin: var(--space-2) 0 0; font-size: var(--text-sm); line-height: 1.5; overflow-wrap: anywhere; }
.home__hint { color: var(--color-text-secondary); }
.home__error { color: var(--color-danger); }

.home__skipped { max-width: 640px; margin: var(--space-4) auto 0; text-align: left; display: flex; flex-direction: column; gap: var(--space-3); }
.home__open { align-self: flex-start; }

.home__what { margin-top: var(--space-12); }
.home__what-title { font-size: var(--text-2xl); font-weight: var(--font-semibold); margin-bottom: var(--space-4); }

.home__cards {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr));
  gap: var(--space-3);
}

.home__card {
  padding: var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}
.home__card h3 { margin: 0 0 var(--space-2); font-size: var(--text-md); font-weight: var(--font-semibold); }
.home__card p { margin: 0; font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.55; }

.home__note { margin-top: var(--space-4); font-size: var(--text-sm); color: var(--color-text-secondary); line-height: 1.55; }
.home__note a { color: var(--color-primary); display: inline-block; padding: 12px 0; margin-left: var(--space-2); }
</style>
