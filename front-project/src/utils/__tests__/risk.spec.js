import { describe, expect, it } from 'vitest'
import { FALLBACK_FINDING_TITLE, findingTitle, isInsufficient, riskScoreText } from '../risk'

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
