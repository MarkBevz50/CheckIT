import { describe, expect, it } from 'vitest'
import { parseTenderNumber } from '../tenderNumber'

describe('parseTenderNumber', () => {
  it('accepts a UA-ID and brings it to the official form', () => {
    expect(parseTenderNumber('UA-2026-07-03-009246-a')).toEqual({ kind: 'ua', value: 'UA-2026-07-03-009246-a' })
    expect(parseTenderNumber('  ua-2026-07-03-009246-A  ')).toEqual({ kind: 'ua', value: 'UA-2026-07-03-009246-a' })
  })

  it('accepts the 32-character hex ID in lower case', () => {
    const hex = '4C5F73889F074F5A95EA82A0090DCE69'
    expect(parseTenderNumber(hex)).toEqual({ kind: 'hex', value: hex.toLowerCase() })
  })

  it('takes the number out of a pasted link', () => {
    expect(parseTenderNumber('https://prozorro.gov.ua/tender/UA-2026-07-03-009246-a?x=1').value).toBe('UA-2026-07-03-009246-a')
    expect(parseTenderNumber('https://public.api.openprocurement.org/api/2.5/tenders/4c5f73889f074f5a95ea82a0090dce69').kind).toBe('hex')
  })

  it.each(['', '   ', 'абракадабра', 'UA-2026-07-03', '4c5f73889f074f5a95ea82a0090dce6', null, undefined])('rejects %p', (value) => {
    expect(parseTenderNumber(value)).toBeNull()
  })
})
