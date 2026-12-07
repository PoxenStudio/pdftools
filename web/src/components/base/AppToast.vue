<script setup lang="ts">
import { computed } from 'vue'

import type { ToastType } from '@/stores/toast'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    message: string
    type?: ToastType
    duration?: number
  }>(),
  {
    type: 'info',
    duration: 3000,
  },
)

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const color = computed(() => {
  if (props.type === 'success') {
    return 'success'
  }
  if (props.type === 'error') {
    return 'error'
  }
  return 'info'
})

function onUpdate(value: boolean): void {
  emit('update:modelValue', value)
}
</script>

<template>
  <v-snackbar
    :model-value="modelValue"
    :color="color"
    :timeout="duration"
    location="top right"
    @update:model-value="onUpdate"
  >
    {{ message }}
  </v-snackbar>
</template>
