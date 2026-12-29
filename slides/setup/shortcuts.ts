import { defineShortcutsSetup } from '@slidev/types'

const WHEEL_COOLDOWN_MS = 400
const WHEEL_MIN_DELTA = 12

export default defineShortcutsSetup((nav, base) => {
  if (typeof window !== 'undefined') {
    const win = window as Window & { __mocktricsWheelBound?: boolean }
    if (!win.__mocktricsWheelBound) {
      win.__mocktricsWheelBound = true
      let lockedUntil = 0
      window.addEventListener(
        'wheel',
        (event: WheelEvent) => {
          // Keep Ctrl+wheel for browser zoom and ignore tiny trackpad jitter.
          if (event.ctrlKey || Math.abs(event.deltaY) < WHEEL_MIN_DELTA)
            return
          const now = Date.now()
          if (now < lockedUntil)
            return
          lockedUntil = now + WHEEL_COOLDOWN_MS
          if (event.deltaY > 0)
            nav.next()
          else
            nav.prev()
        },
        { passive: true },
      )
    }
  }
  return base
})
