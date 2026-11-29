// Presentation helpers for the risk blocks (E1.10).

export const isInsufficient = (risk) => risk?.risk_level === 'insufficient_data'

// "—" instead of a number when the verdict could not be made: 0/100 would read as "no risk".
export const riskScoreText = (risk) => (isInsufficient(risk) ? '—' : `${risk?.risk_score ?? 0}/100`)

const FINDING_TITLES = {
  brand_lock: 'Прив’язка до марки чи виробника',
  specific_parameter: 'Дуже вузький технічний параметр',
  certification: 'Вимога щодо сертифікатів чи ліцензій',
  packaging: 'Вимога до упаковки чи фасування',
  deadline: 'Нереалістичний строк',
  unrealistic_timeline: 'Нереалістичний строк',
  experience: 'Вимога щодо досвіду постачальника',
  other: 'Інша вимога',
}

export const FALLBACK_FINDING_TITLE = 'Інша вимога'

// An unknown code is never shown raw.
export const findingTitle = (code) => FINDING_TITLES[code] || FALLBACK_FINDING_TITLE

const LEVEL_LABELS = {
  high: 'Високий',
  medium: 'Середній',
  low: 'Низький',
  excluded: 'Виключено',
  unknown: 'Немає даних',
  insufficient_data: 'Недостатньо даних',
  incomparable: 'Неспівставне',
}
const LEVEL_VARIANTS = { high: 'danger', medium: 'warn', low: 'info', incomparable: 'slate', insufficient_data: 'slate' }

// E1.16: a price below the market is information, not a risk level
export const itemLabel = (item) => (item?.below_market ? 'Нижча за ринок' : LEVEL_LABELS[item?.risk_level] || item?.risk_level)
export const itemVariant = (item) => (item?.below_market ? 'slate' : LEVEL_VARIANTS[item?.risk_level] || 'slate')

const EXCLUDED_TITLES = {
  unit_mismatch: 'Неспівставні одиниці',
  ratio_exceeded: 'Розрив цін у рази',
  market_heterogeneous: 'Ринкові ціни сильно різняться',
}
export const excludedTitle = (reason) => EXCLUDED_TITLES[reason] || 'Неспівставне порівняння'

// "Оцінено N з M позицій" and why the others are not in the score (the API gives price_summary)
export function coverageParts(summary) {
  if (!summary) return []
  const parts = []
  for (const [reason, count] of Object.entries(summary.items_excluded || {})) {
    parts.push({ key: reason, text: `${excludedTitle(reason).toLowerCase()}: ${count}` })
  }
  if (summary.items_insufficient) parts.push({ key: 'insufficient', text: `недостатньо спостережень: ${summary.items_insufficient}` })
  if (summary.items_without_price) parts.push({ key: 'no_price', text: `без ціни: ${summary.items_without_price}` })
  return parts
}

// "з 1 позиції", "з 4 позицій", "з 21 позиції": the genitive after "з"
export const positionsGenitive = (n) => (n % 10 === 1 && n % 100 !== 11 ? 'позиції' : 'позицій')

// The basis of the score (E1.14): "на основі N з M позицій", and an accent when N is 1.
// N is the items that carry the score (the API's price_summary.items_scored), M all items of the tender.
export function scoreBasis(risk) {
  const summary = risk?.price_summary
  if (!summary || !summary.items_total || isInsufficient(risk)) return null
  const scored = summary.items_scored || 0
  return {
    text: `на основі ${scored} з ${summary.items_total} ${positionsGenitive(summary.items_total)}`,
    single: scored === 1,
    singleText: 'оцінка за однією позицією',
  }
}
