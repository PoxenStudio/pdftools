import { onUnmounted, ref, type Ref } from 'vue'

export interface PollingController {
  start: () => void
  stop: () => void
  isPolling: Ref<boolean>
}

export function usePolling(task: () => Promise<void> | void, intervalMs: number): PollingController {
  const isPolling = ref(false)
  let timer: ReturnType<typeof setInterval> | null = null
  let busy = false

  async function tick(): Promise<void> {
    if (busy) {
      return
    }
    busy = true
    try {
      await task()
    } finally {
      busy = false
    }
  }

  function start(): void {
    if (timer !== null) {
      return
    }
    isPolling.value = true
    timer = setInterval(() => {
      void tick()
    }, intervalMs)
  }

  function stop(): void {
    if (timer !== null) {
      clearInterval(timer)
      timer = null
    }
    isPolling.value = false
  }

  onUnmounted(stop)

  return { start, stop, isPolling }
}
