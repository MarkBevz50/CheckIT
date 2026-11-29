import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const push = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/api/config', () => ({
  apiClient: { post: vi.fn(), get: vi.fn(), defaults: { headers: { common: {} } } },
}))

import { useAuthStore } from '@/stores/auth'
import { useTendersStore } from '@/stores/tenders'
import HomeView from '@/views/HomeView.vue'
import { PENDING_TENDER_KEY } from '@/utils/tenderNumber'

const UA = 'UA-2026-07-03-009246-a'

function mountHome({ signedIn }) {
  const auth = useAuthStore()
  auth.token = signedIn ? 'token' : null
  const store = useTendersStore()
  const wrapper = mount(HomeView, { global: { stubs: { 'router-link': true } } })
  return { wrapper, store }
}

const enter = async (wrapper, text) => {
  await wrapper.get('[data-test="number"]').setValue(text)
  await wrapper.get('form').trigger('submit')
  await flushPromises()
}

describe('HomeView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    sessionStorage.clear()
    vi.clearAllMocks()
  })

  it('has the number field and the "Перевірити" button, and none of the old promises', () => {
    const { wrapper } = mountHome({ signedIn: true })
    expect(wrapper.get('[data-test="number"]').attributes('placeholder')).toBe(UA)
    expect(wrapper.get('[data-test="submit"]').text()).toBe('Перевірити')
    for (const gone of ['Розпочати', 'Експорт', 'API для аудиторів', '487 320', '+18.4']) {
      expect(wrapper.text()).not.toContain(gone)
    }
  })

  it('refuses text that is not a tender number and says so', async () => {
    const { wrapper, store } = mountHome({ signedIn: true })
    store.importFromProzorro = vi.fn()
    await enter(wrapper, 'абракадабра')
    expect(wrapper.get('[data-test="error"]').text()).toContain('номер тендера')
    expect(store.importFromProzorro).not.toHaveBeenCalled()
  })

  it('imports the tender and opens its page', async () => {
    const { wrapper, store } = mountHome({ signedIn: true })
    store.importFromProzorro = vi.fn().mockResolvedValue({ id: 7, skipped_items: [] })
    await enter(wrapper, ` https://prozorro.gov.ua/tender/${UA} `)
    expect(store.importFromProzorro).toHaveBeenCalledWith(UA)
    expect(push).toHaveBeenCalledWith('/tenders/7')
  })

  it('opens the existing tender when the import answers 409', async () => {
    const { wrapper, store } = mountHome({ signedIn: true })
    store.importFromProzorro = vi.fn().mockRejectedValue({ response: { status: 409, data: { detail: 'є' } } })
    store.findByProzorroId = vi.fn().mockResolvedValue({ id: 3 })
    await enter(wrapper, UA)
    expect(store.findByProzorroId).toHaveBeenCalledWith(UA)
    expect(push).toHaveBeenCalledWith('/tenders/3')
  })

  it('shows the message of the server when the tender cannot be imported', async () => {
    const { wrapper, store } = mountHome({ signedIn: true })
    store.importFromProzorro = vi.fn().mockRejectedValue({ response: { status: 404, data: { detail: 'Цього UA-ID поки немає в нашому індексі' } } })
    await enter(wrapper, UA)
    expect(wrapper.get('[data-test="error"]').text()).toContain('поки немає в нашому індексі')
    expect(push).not.toHaveBeenCalled()
  })

  it('lets a guest sign in first and keeps the number for the way back', async () => {
    const { wrapper, store } = mountHome({ signedIn: false })
    store.importFromProzorro = vi.fn()
    await enter(wrapper, UA)
    expect(push).toHaveBeenCalledWith('/signin')
    expect(sessionStorage.getItem(PENDING_TENDER_KEY)).toBe(UA)
    expect(store.importFromProzorro).not.toHaveBeenCalled()
  })

  it('continues the waiting check when the user is back signed in', async () => {
    sessionStorage.setItem(PENDING_TENDER_KEY, UA)
    setActivePinia(createPinia())
    useAuthStore().token = 'token'
    const store = useTendersStore()
    store.importFromProzorro = vi.fn().mockResolvedValue({ id: 9, skipped_items: [] })
    mount(HomeView, { global: { stubs: { 'router-link': true } } })
    await flushPromises()
    expect(store.importFromProzorro).toHaveBeenCalledWith(UA)
    expect(push).toHaveBeenCalledWith('/tenders/9')
    expect(sessionStorage.getItem(PENDING_TENDER_KEY)).toBeNull()
  })

  it('tells which items were not imported before opening the tender', async () => {
    const { wrapper, store } = mountHome({ signedIn: true })
    store.importFromProzorro = vi.fn().mockResolvedValue({ id: 4, skipped_items: [{ position: 2, name: '', reason: 'позиція без назви' }] })
    await enter(wrapper, UA)
    expect(push).not.toHaveBeenCalled()
    expect(wrapper.get('[data-test="skipped-block"]').text()).toContain('позиція без назви')
    await wrapper.get('[data-test="open"]').trigger('click')
    expect(push).toHaveBeenCalledWith('/tenders/4')
  })
})
