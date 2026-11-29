import { ref } from 'vue'

// Runs steps one after another and refuses a second run while the first is going (a double click must not start the
// analysis twice). `step` is the number of the running step (1-based), 0 when idle.
export function useGuardedRun() {
  const busy = ref(false)
  const step = ref(0)

  async function run(steps) {
    if (busy.value) return false
    busy.value = true
    try {
      for (let i = 0; i < steps.length; i += 1) {
        step.value = i + 1
        await steps[i]()
      }
      return true
    } finally {
      busy.value = false
      step.value = 0
    }
  }

  return { busy, step, run }
}
