import { defineStore } from 'pinia'
import { ref } from 'vue'

export type ToastType = 'success' | 'error' | 'info'

export interface ToastItem {
  id: number
  message: string
  type: ToastType
  duration: number
}

export const useToastStore = defineStore('toast', () => {
  const current = ref<ToastItem | null>(null)
  let sequence = 0

  function show(message: string, type: ToastType = 'info', duration?: number): void {
    sequence += 1
    current.value = {
      id: sequence,
      message,
      type,
      duration: duration ?? (type === 'error' ? 6000 : 3000),
    }
  }

  function success(message: string): void {
    show(message, 'success')
  }

  function error(message: string): void {
    show(message, 'error')
  }

  function dismiss(): void {
    current.value = null
  }

  return { current, show, success, error, dismiss }
})
