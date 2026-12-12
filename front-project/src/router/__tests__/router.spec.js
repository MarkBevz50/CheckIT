import { beforeEach, describe, expect, it } from 'vitest'
import router from '../index'

window.scrollTo = () => {} // jsdom does not implement it; the router scrolls to the top on every navigation

const go = async (path) => {
  await router.push(path)
  await router.isReady()
  return router.currentRoute.value
}

describe('routes after E1.20', () => {
  beforeEach(async () => {
    localStorage.clear()
    await router.push('/method') // a neutral place to start from
  })

  it.each(['/search-tender', '/xpath', '/excel-page'])('sends the old tool address %s to the home page', async (path) => {
    localStorage.setItem('token', 'x')
    expect((await go(path)).path).toBe('/')
  })

  it('sends /about to "Як ми рахуємо"', async () => {
    expect((await go('/about')).path).toBe('/method')
  })

  it('sends /tenders to "Мої перевірки"', async () => {
    localStorage.setItem('token', 'x')
    expect((await go('/tenders')).path).toBe('/checks')
  })

  it('keeps the checks and a tender page for signed-in users and sends guests to the sign-in', async () => {
    expect((await go('/checks')).path).toBe('/signin')
    localStorage.setItem('token', 'x')
    expect((await go('/checks')).path).toBe('/checks')
    expect((await go('/tenders/5')).path).toBe('/tenders/5')
  })

  it('has no page of the removed tools', () => {
    const names = router.getRoutes().map((r) => r.name).filter(Boolean)
    expect(names).not.toContain('Xpath')
    expect(names).not.toContain('Prozorro')
    expect(names).not.toContain('ExcelUpload')
  })
})
