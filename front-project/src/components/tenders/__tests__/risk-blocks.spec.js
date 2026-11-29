import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AggregateRisk from '../AggregateRisk.vue'
import DocumentationFindings from '../DocumentationFindings.vue'
import RiskScore from '../RiskScore.vue'
import SkippedItemsNotice from '../SkippedItemsNotice.vue'
import PriceRiskList from '../PriceRiskList.vue'
import PriceCoverage from '../PriceCoverage.vue'
import PriceSourceBadge from '../PriceSourceBadge.vue'

const base = {
  path: 'tender_prices',
  coverage_basis: 'value',
  coverage_pct: 100,
  min_coverage_pct: 60,
  items_with_estimate: 2,
  items_total: 2,
  vat_basis_normalized: false,
  vat_approximate: false,
  vat_note: 'База ПДВ невідома для 2 з порівнюваних цін: порівняння неточне.',
  tender_total: 2000,
  market_total: 1000,
  deviation_pct: 100,
  risk_level: 'high',
  reason: 'Тендерна вартість на 100% вищий за сумарну ринкову оцінку',
}

describe('AggregateRisk', () => {
  it('shows the numbers, the path and the VAT warning for a scored verdict', () => {
    const wrapper = mount(AggregateRisk, { props: { aggregate: base } })
    expect(wrapper.text()).toContain('Високий')
    expect(wrapper.text()).toContain('+100%')
    expect(wrapper.get('[data-test="path"]').text()).toContain('тендерними цінами позицій')
    expect(wrapper.get('[data-test="vat-note"]').text()).toContain('База ПДВ невідома')
    expect(wrapper.get('[data-test="vat-note"]').classes()).toContain('agg-risk__vat--warn')
  })

  it('shows "insufficient data" with the coverage and no deviation figures', () => {
    const aggregate = {
      ...base, risk_level: 'insufficient_data', coverage_pct: 30,
      reason: 'Недостатньо даних: ринкова оцінка є лише для 30% вартості позицій',
    }
    const wrapper = mount(AggregateRisk, { props: { aggregate } })
    expect(wrapper.text()).toContain('Недостатньо даних')
    expect(wrapper.get('[data-test="coverage"]').text()).toContain('30%')
    expect(wrapper.find('.agg-risk__metrics').exists()).toBe(false)
  })

  it('names the market-only path as a comparison with the whole tender budget', () => {
    const aggregate = { ...base, path: 'market_only', coverage_basis: 'items', items_with_estimate: 3, items_total: 3 }
    const wrapper = mount(AggregateRisk, { props: { aggregate } })
    expect(wrapper.get('[data-test="path"]').text()).toContain('бюджетом усього тендера')
    expect(wrapper.get('[data-test="coverage"]').text()).toContain('3 з 3')
  })

  it('shows the VAT note as a plain remark, not a warning, once every price is in one basis', () => {
    const aggregate = { ...base, vat_basis_normalized: true, vat_approximate: false, vat_note: 'Усі ціни порівняно в одній базі' }
    const note = mount(AggregateRisk, { props: { aggregate } }).get('[data-test="vat-note"]')
    expect(note.text()).toContain('в одній базі')
    expect(note.classes()).not.toContain('agg-risk__vat--warn')
  })

  it('warns when the comparison is approximate', () => {
    const aggregate = { ...base, vat_basis_normalized: true, vat_approximate: true, vat_note: 'наближене' }
    expect(mount(AggregateRisk, { props: { aggregate } }).get('[data-test="vat-note"]').classes()).toContain('agg-risk__vat--warn')
  })
})

describe('DocumentationFindings', () => {
  it('lists the findings with their quotes under "need a check" and says they are not scored', () => {
    const findings = [{ type: 'brand', text: 'товар марки X', explanation: 'названо марку' }]
    const wrapper = mount(DocumentationFindings, { props: { findings } })
    expect(wrapper.text()).toContain('Потребують перевірки')
    expect(wrapper.text()).toContain('не входять у загальний бал')
    expect(wrapper.get('blockquote').text()).toBe('товар марки X')
    expect(wrapper.text().toLowerCase()).not.toContain('корупц')
  })

  it('renders nothing without findings', () => {
    expect(mount(DocumentationFindings, { props: { findings: [] } }).find('[data-test="doc-findings"]').exists()).toBe(false)
  })
})

describe('RiskScore', () => {
  it('shows the number and the price line for a real verdict', () => {
    const risk = { risk_level: 'medium', risk_score: 40, price_risk_score: 40, discriminatory_risk_score: 0 }
    const wrapper = mount(RiskScore, { props: { risk, label: 'Середній ризик' } })
    expect(wrapper.get('[data-test="score"]').text()).toBe('40')
    expect(wrapper.get('[data-test="sub"]').text()).toContain('Ціна: 40/50')
  })

  it('shows a dash, "недостатньо даних" and no 0/100 or price line when the data is insufficient', () => {
    const risk = { risk_level: 'insufficient_data', risk_score: 0, price_risk_score: 0, discriminatory_risk_score: 0 }
    const wrapper = mount(RiskScore, { props: { risk, label: '' } })
    expect(wrapper.get('[data-test="score"]').text()).toBe('—')
    expect(wrapper.get('[data-test="title"]').text()).toBe('Недостатньо даних')
    expect(wrapper.text()).not.toContain('/ 100')
    expect(wrapper.text()).not.toContain('Ціна: 0/50')
    expect(wrapper.find('[data-test="sub"]').exists()).toBe(false)
  })
})

describe('DocumentationFindings titles and note', () => {
  it('shows human titles, the accuracy note, and never a raw or unknown code', () => {
    const findings = [{ type: 'unrealistic_timeline', text: 'за 1 день' }, { type: 'zzz_unknown_code', text: 'x' }]
    const wrapper = mount(DocumentationFindings, { props: { findings } })
    const titles = wrapper.findAll('[data-test="title"]').map((n) => n.text())
    expect(titles).toEqual(['Нереалістичний строк', 'Інша вимога'])
    expect(wrapper.text()).not.toContain('unrealistic_timeline')
    expect(wrapper.text()).not.toContain('zzz_unknown_code')
    expect(wrapper.get('[data-test="note"]').text()).toContain('поки неточно')
    expect(wrapper.get('[data-test="note"]').text()).toContain('а не висновок про порушення')
  })
})

describe('E1.11 import notices', () => {
  it('lists the items that were not imported', () => {
    const items = [{ position: 2, name: '', reason: 'позиція без назви' }]
    const wrapper = mount(SkippedItemsNotice, { props: { items } })
    expect(wrapper.get('[data-test="count"]').text()).toContain('1')
    expect(wrapper.get('[data-test="skipped-item"]').text()).toContain('позиція без назви')
  })

  it('shows nothing when no item was skipped', () => {
    expect(mount(SkippedItemsNotice, { props: { items: [] } }).find('[data-test="skipped"]').exists()).toBe(false)
  })

  it('labels a contract price with its source', () => {
    const wrapper = mount(PriceSourceBadge, { props: { source: 'contract' } })
    expect(wrapper.text()).toBe('договір')
  })
})

describe('E1.16 comparability notices', () => {
  const incomparable = {
    item_name: 'Клей для плитки', risk_level: 'incomparable', excluded_reason: 'unit_mismatch',
    reason: 'Неспівставне порівняння, перевірте одиниці: ціни в магазинах за іншу упаковку',
    tender_price: 6, tender_price_with_vat: 7.2, median_market_price: 633.75, deviation_pct: -98.9,
  }
  const below = { item_name: 'Піна', risk_level: 'low', below_market: true, reason: 'нижча за ринкову: не ознака завищення', tender_price: 215, median_market_price: 311.95, deviation_pct: -31.1 }

  it('shows why an item is left out of the score and asks to check the units', () => {
    const wrapper = mount(PriceRiskList, { props: { items: [incomparable] } })
    expect(wrapper.get('[data-test="badge"]').text()).toBe('Неспівставне')
    expect(wrapper.get('[data-test="excluded-reason"]').text()).toContain('неспівставні одиниці')
    expect(wrapper.get('[data-test="excluded-reason"]').text()).toContain('Перевірте одиниці')
    expect(wrapper.text()).toContain('З ПДВ: 7,20')
  })

  it('marks a price below the market as information, not as a risk level', () => {
    const wrapper = mount(PriceRiskList, { props: { items: [below] } })
    expect(wrapper.get('[data-test="badge"]').text()).toBe('Нижча за ринок')
    expect(wrapper.find('[data-test="excluded-reason"]').exists()).toBe(false)
  })

  it('summarizes how many items were scored and why the others were not', () => {
    const summary = { items_total: 8, items_scored: 3, items_below_market: 1, items_excluded: { unit_mismatch: 2, market_heterogeneous: 1 }, items_insufficient: 1, items_without_price: 1 }
    const wrapper = mount(PriceCoverage, { props: { summary } })
    expect(wrapper.get('[data-test="scored"]').text()).toContain('Оцінено 3 з 8 позицій')
    expect(wrapper.get('[data-test="below"]').text()).toContain('не ризик')
    const excluded = wrapper.get('[data-test="excluded"]').text()
    expect(excluded).toContain('неспівставні одиниці: 2')
    expect(excluded).toContain('ринкові ціни сильно різняться: 1')
    expect(excluded).toContain('недостатньо спостережень: 1')
    expect(excluded).toContain('без ціни: 1')
  })

  it('names a below-market aggregate as information', () => {
    const aggregate = { ...base, risk_level: 'low', below_market: true, deviation_pct: -60, reason: 'Тендерна вартість на 60% нижчий за ринкову: це не ознака завищення' }
    expect(mount(AggregateRisk, { props: { aggregate } }).get('[data-test="reason"]').text()).toContain('не ознака завищення')
  })
})

describe('RiskScore basis (E1.14)', () => {
  const withBasis = (scored, total) => ({ risk_level: 'medium', risk_score: 50, price_risk_score: 50, discriminatory_risk_score: 0, price_summary: { items_total: total, items_scored: scored } })

  it('shows the basis next to the score', () => {
    const wrapper = mount(RiskScore, { props: { risk: withBasis(3, 8), label: 'Середній ризик' } })
    expect(wrapper.get('[data-test="basis"]').text()).toContain('на основі 3 з 8 позицій')
    expect(wrapper.find('[data-test="single"]').exists()).toBe(false)
  })

  it('accents an estimate that rests on one item', () => {
    const wrapper = mount(RiskScore, { props: { risk: withBasis(1, 4), label: 'Середній ризик' } })
    expect(wrapper.get('[data-test="basis"]').text()).toContain('на основі 1 з 4 позицій')
    expect(wrapper.get('[data-test="single"]').text()).toBe('оцінка за однією позицією')
  })

  it('shows no basis when the data is insufficient', () => {
    const risk = { risk_level: 'insufficient_data', risk_score: 0, price_summary: { items_total: 5, items_scored: 0 } }
    expect(mount(RiskScore, { props: { risk, label: '' } }).find('[data-test="basis"]').exists()).toBe(false)
  })
})

describe('E2.5 conversion notices', () => {
  const detail = [
    { url: 'https://shop/1', title: 'Сир 350 г', store: 'Епіцентр', raw_price: 35, status: 'ok', pack: '350 г', pack_source: 'title', factor: 2.8571, unit_price: 100 },
    { url: 'https://shop/2', title: 'Філе вагове', store: 'Сільпо', raw_price: 189, status: 'ok', pack: '1 кг (ваговий)', pack_source: 'field', factor: 1, unit_price: 189 },
    { url: 'https://shop/3', title: 'Сир', store: 'Rozetka', raw_price: 80, status: 'pack_unknown', reason: 'розмір упаковки не вказано', pack: null, pack_source: null, factor: null, unit_price: null },
  ]
  const item = { item_name: 'Сир', risk_level: 'high', tender_price: 150, median_market_price: 100, deviation_pct: 50, reason: 'вище', observations_detail: detail }

  it('lists every observation with the raw price, the package, where the size comes from, the factor and the converted price', () => {
    const wrapper = mount(PriceRiskList, { props: { items: [item] } })
    const lines = wrapper.findAll('[data-test="observation"]').map((n) => n.text())
    expect(lines).toHaveLength(3)
    expect(lines[0]).toContain('ціна 35,00')
    expect(lines[0]).toContain('упаковка 350 г (назва)')
    expect(lines[0]).toContain('коефіцієнт ×2,8571')
    expect(lines[0]).toContain('за одиницю 100,00')
    expect(lines[1]).toContain('поле магазину')
    expect(lines[1]).not.toContain('коефіцієнт')
    expect(lines[2]).toContain('розмір упаковки не вказано')
    expect(wrapper.find('a[href="https://shop/1"]').exists()).toBe(true)
  })

  it('says that an item without known packages cannot raise an alarm', () => {
    const unknown = { item_name: 'Борошно', risk_level: 'insufficient_data', insufficient_reason: 'pack_unknown', reason: 'Недостатньо даних: розмір упаковки не вказано', observations_detail: [] }
    const wrapper = mount(PriceRiskList, { props: { items: [unknown] } })
    expect(wrapper.get('[data-test="pack-unknown"]').text()).toContain('не дають тривоги')
  })

  it('counts converted offers and items with an unknown package in the summary', () => {
    const summary = { items_total: 8, items_scored: 3, items_below_market: 0, items_excluded: {}, items_insufficient: 3, items_pack_unknown: 2, items_without_price: 0, offers_converted: 12 }
    const wrapper = mount(PriceCoverage, { props: { summary } })
    expect(wrapper.get('[data-test="converted"]').text()).toContain('12 пропозицій перераховано')
    const excluded = wrapper.get('[data-test="excluded"]').text()
    expect(excluded).toContain('розмір упаковки не вказано: 2')
    expect(excluded).toContain('недостатньо спостережень: 1')
  })
})

describe('RiskScore E1.19', () => {
  it('shows the single-item accent and the value share for a C04-like tender', () => {
    const risk = {
      risk_level: 'medium', risk_score: 50, price_risk_score: 50, discriminatory_risk_score: 0,
      price_summary: { items_total: 4, items_scored: 3, items_in_score: 1, alarm_items: 1, alarm_value_share: 0.0891 },
    }
    const wrapper = mount(RiskScore, { props: { risk, label: 'Середній ризик' } })
    expect(wrapper.get('[data-test="basis"]').text()).toContain('на основі 1 з 4 позицій')
    expect(wrapper.get('[data-test="single"]').text()).toBe('оцінка за однією позицією')
    expect(wrapper.get('[data-test="share"]').text()).toContain('8,9 %')
  })
})
