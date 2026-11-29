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
  const packUnknown = summary.items_pack_unknown || 0
  if (packUnknown) parts.push({ key: 'pack_unknown', text: `розмір упаковки не вказано: ${packUnknown}` })
  const fewObservations = (summary.items_insufficient || 0) - packUnknown
  if (fewObservations > 0) parts.push({ key: 'insufficient', text: `недостатньо спостережень: ${fewObservations}` })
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
  // E1.19: the score rests on the items that are in its denominator (not those priced below the market)
  const inScore = summary.items_in_score ?? summary.items_scored ?? 0
  return {
    text: `на основі ${inScore} з ${summary.items_total} ${positionsGenitive(summary.items_total)}`,
    single: inScore === 1,
    singleText: 'оцінка за однією позицією',
  }
}

// "завищення на позиціях, що становлять X % вартості позицій з відомою ціною"
export function alarmShare(risk) {
  const summary = risk?.price_summary
  if (!summary || !summary.alarm_items || summary.alarm_value_share == null) return null
  const percent = Math.round(summary.alarm_value_share * 1000) / 10
  return `завищення на позиціях, що становлять ${String(percent).replace('.', ',')} % вартості позицій з відомою ціною`
}

// where the size of an offer's package comes from (the API's pack_source)
const PACK_SOURCES = { field: 'поле магазину', title: 'назва', title_word: 'слово «вагове» в назві' }
export const packSourceLabel = (source) => PACK_SOURCES[source] || ''

// one line about an observation: the package it is priced for and what was done with the price
export function observationText(o) {
  if (o.status === 'ok') {
    const source = packSourceLabel(o.pack_source)
    const converted = o.factor != null && o.factor !== 1
    return `упаковка ${o.pack}${source ? ` (${source})` : ''}${converted ? `, коефіцієнт ×${String(o.factor).replace('.', ',')}` : ''}`
  }
  return o.status === 'pack_unknown' ? 'розмір упаковки не вказано' : `не порівнюється: ${o.reason || 'інша упаковка'}`
}
