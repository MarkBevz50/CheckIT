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
