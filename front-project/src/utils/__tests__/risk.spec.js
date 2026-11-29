import { describe, expect, it } from 'vitest'
import { FALLBACK_FINDING_TITLE, findingTitle, isInsufficient, positionsGenitive, riskScoreText, scoreBasis, alarmShare } from '../risk'

describe('risk helpers', () => {
  it('shows a dash instead of 0/100 when the data is insufficient', () => {
    expect(riskScoreText({ risk_level: 'insufficient_data', risk_score: 0 })).toBe('—')
    expect(isInsufficient({ risk_level: 'insufficient_data' })).toBe(true)
  })

  it('shows the score for a real verdict, also a real zero', () => {
    expect(riskScoreText({ risk_level: 'low', risk_score: 0 })).toBe('0/100')
    expect(riskScoreText({ risk_level: 'high', risk_score: 72 })).toBe('72/100')
  })

  it('translates known finding codes', () => {
    expect(findingTitle('brand_lock')).toBe('Прив’язка до марки чи виробника')
    expect(findingTitle('unrealistic_timeline')).toBe('Нереалістичний строк')
  })

  it('never shows an unknown or missing code raw', () => {
    expect(findingTitle('some_new_code')).toBe(FALLBACK_FINDING_TITLE)
    expect(findingTitle('some_new_code')).toBe('Інша вимога')
    expect(findingTitle(undefined)).toBe('Інша вимога')
  })
})

describe('score basis (E1.14)', () => {
  const risk = (scored, total, level = 'medium') => ({ risk_level: level, price_summary: { items_total: total, items_scored: scored } })

  it('says on how many items the score stands', () => {
    expect(scoreBasis(risk(3, 10)).text).toBe('на основі 3 з 10 позицій')
    expect(scoreBasis(risk(3, 10)).single).toBe(false)
  })

  it('puts an accent on a score that rests on one item', () => {
    const basis = scoreBasis(risk(1, 4))
    expect(basis.text).toBe('на основі 1 з 4 позицій')
    expect(basis.single).toBe(true)
    expect(basis.singleText).toBe('оцінка за однією позицією')
  })

  it('has no basis for insufficient data or an old answer without a summary', () => {
    expect(scoreBasis(risk(0, 5, 'insufficient_data'))).toBeNull()
    expect(scoreBasis({ risk_level: 'low' })).toBeNull()
  })

  it('declines "позиція" after "з"', () => {
    expect([1, 2, 5, 11, 21, 22, 25].map(positionsGenitive)).toEqual(['позиції', 'позицій', 'позицій', 'позицій', 'позиції', 'позицій', 'позицій'])
    expect(scoreBasis(risk(1, 1)).text).toBe('на основі 1 з 1 позиції')
  })
})

describe('E1.19: the score basis and the share of the alarm items', () => {
  it('counts only the items in the denominator of the score (not those below the market)', () => {
    const risk = { risk_level: 'medium', price_summary: { items_total: 4, items_scored: 3, items_in_score: 1 } }
    expect(scoreBasis(risk).text).toBe('на основі 1 з 4 позицій')
    expect(scoreBasis(risk).single).toBe(true)
  })

  it('falls back to items_scored for an answer from before E1.19', () => {
    expect(scoreBasis({ risk_level: 'low', price_summary: { items_total: 4, items_scored: 3 } }).text).toBe('на основі 3 з 4 позицій')
  })

  it('says what share of the cost the alarm items take', () => {
    const risk = { price_summary: { alarm_items: 1, alarm_value_share: 0.1234 } }
    expect(alarmShare(risk)).toBe('завищення на позиціях, що становлять 12,3 % вартості позицій з відомою ціною')
  })

  it('shows no share without alarm items', () => {
    expect(alarmShare({ price_summary: { alarm_items: 0, alarm_value_share: 0 } })).toBeNull()
    expect(alarmShare({ price_summary: {} })).toBeNull()
    expect(alarmShare(null)).toBeNull()
  })
})
