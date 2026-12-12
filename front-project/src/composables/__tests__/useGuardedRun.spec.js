import { describe, expect, it } from 'vitest'
import { useGuardedRun } from '../useGuardedRun'

const gate = () => {
  let release
  const promise = new Promise((resolve) => { release = resolve })
  return { promise, release }
}

describe('useGuardedRun', () => {
  it('runs the steps in order and reports the step number', async () => {
    const { busy, step, run } = useGuardedRun()
    const seen = []
    await run([async () => { seen.push(['a', step.value, busy.value]) }, async () => { seen.push(['b', step.value, busy.value]) }])
    expect(seen).toEqual([['a', 1, true], ['b', 2, true]])
    expect(busy.value).toBe(false)
    expect(step.value).toBe(0)
  })

  it('ignores a second run while the first is going (a double click starts nothing twice)', async () => {
    const { busy, run } = useGuardedRun()
    const { promise, release } = gate()
    let calls = 0
    const first = run([async () => { calls += 1; await promise }])
    expect(busy.value).toBe(true)
    expect(await run([async () => { calls += 1 }])).toBe(false)
    release()
    await first
    expect(calls).toBe(1)
    expect(busy.value).toBe(false)
  })

  it('can run again after the first run ended, also after a failing step', async () => {
    const { busy, run } = useGuardedRun()
    await expect(run([async () => { throw new Error('x') }])).rejects.toThrow('x')
    expect(busy.value).toBe(false)
    expect(await run([async () => {}])).toBe(true)
  })
})
