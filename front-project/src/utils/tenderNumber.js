// A tender is known by its public UA-ID (UA-2026-07-03-009246-a) or by the 32-character ID of the Prozorro API.
// A pasted link (https://prozorro.gov.ua/tender/UA-...) is accepted too: the number is taken out of it.

const UA_ID = /UA-\d{4}-\d{2}-\d{2}-\d{6}-[a-z]/i
const HEX_ID = /(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])/i

// {kind: 'ua' | 'hex', value} in the official form, or null when the text holds no tender number
export function parseTenderNumber(raw) {
  const text = String(raw ?? '').trim()
  if (!text) return null
  const ua = text.match(UA_ID)
  if (ua) return { kind: 'ua', value: 'UA' + ua[0].slice(2).toLowerCase() }
  const hex = text.match(HEX_ID)
  if (hex) return { kind: 'hex', value: hex[0].toLowerCase() }
  return null
}

// where the number waits while a guest signs in
export const PENDING_TENDER_KEY = 'checkit.pendingTender'
