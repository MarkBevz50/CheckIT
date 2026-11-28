import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import AggregateRisk from '../AggregateRisk.vue'
import DocumentationFindings from '../DocumentationFindings.vue'

const base = {
  path: 'tender_prices',
  coverage_basis: 'value',
  coverage_pct: 100,
  min_coverage_pct: 60,
  items_with_estimate: 2,
  items_total: 2,
  vat_basis_normalized: false,
  vat_note: 'База ПДВ не врахована (нормалізація в E1.8)',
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
    expect(wrapper.get('[data-test="vat-note"]').text()).toContain('База ПДВ не врахована')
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

  it('hides the VAT warning once the basis is normalized', () => {
    const wrapper = mount(AggregateRisk, { props: { aggregate: { ...base, vat_basis_normalized: true } } })
    expect(wrapper.find('[data-test="vat-note"]').exists()).toBe(false)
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
