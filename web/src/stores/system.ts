import { defineStore } from 'pinia'
import { ref } from 'vue'

import { errorMessage } from '@/api/client'
import {
  getCapabilities,
  getModels,
  getSettings,
  testRemote,
  updateSettings,
} from '@/api/system'
import type {
  Capabilities,
  ModelsResponse,
  RemoteTestResponse,
  Settings,
  SettingsUpdate,
} from '@/api/types'

export const useSystemStore = defineStore('system', () => {
  const capabilities = ref<Capabilities | null>(null)
  const settings = ref<Settings | null>(null)
  const models = ref<ModelsResponse | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  let inflight: Promise<void> | null = null

  async function load(force = false): Promise<void> {
    if (inflight && !force) {
      return inflight
    }
    inflight = (async () => {
      loading.value = true
      error.value = null
      try {
        const [cap, cfg, mod] = await Promise.all([getCapabilities(), getSettings(), getModels()])
        capabilities.value = cap
        settings.value = cfg
        models.value = mod
      } catch (err) {
        error.value = errorMessage(err)
      } finally {
        loading.value = false
        inflight = null
      }
    })()
    return inflight
  }

  async function refreshCapabilities(): Promise<void> {
    try {
      capabilities.value = await getCapabilities()
    } catch (err) {
      error.value = errorMessage(err)
    }
  }

  async function refreshModels(): Promise<void> {
    try {
      models.value = await getModels()
    } catch (err) {
      error.value = errorMessage(err)
    }
  }

  async function save(payload: SettingsUpdate): Promise<Settings> {
    saving.value = true
    try {
      const updated = await updateSettings(payload)
      settings.value = updated
      await refreshCapabilities()
      return updated
    } finally {
      saving.value = false
    }
  }

  async function runRemoteTest(provider: 'openai' | 'deepseek-ocr'): Promise<RemoteTestResponse> {
    return testRemote(provider)
  }

  function engineAvailable(engine: string): boolean {
    return Boolean(capabilities.value?.engines[engine])
  }

  return {
    capabilities,
    settings,
    models,
    loading,
    saving,
    error,
    load,
    refreshCapabilities,
    refreshModels,
    save,
    runRemoteTest,
    engineAvailable,
  }
})
