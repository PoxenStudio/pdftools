import { ref, watch, type Ref } from 'vue'

import type { Capabilities, Settings } from '@/api/types'
import { defaultConvertForm, type ConvertFormValue } from '@/components/business/types'

export function useConvertForm(
  readCapabilities: () => Capabilities | null,
  readSettings: () => Settings | null,
): Ref<ConvertFormValue> {
  const form = ref<ConvertFormValue>(defaultConvertForm())

  watch(
    readSettings,
    (settings) => {
      if (!settings) {
        return
      }
      form.value.options.engine = settings.default_engine
      form.value.options.allow_remote = settings.allow_remote
    },
    { immediate: true },
  )

  watch(
    readCapabilities,
    (capabilities) => {
      if (!capabilities) {
        return
      }
      const engine = form.value.options.engine
      if (engine !== 'auto' && !capabilities.engines[engine]) {
        form.value.options.engine = 'auto'
      }
    },
    { immediate: true },
  )

  return form
}
