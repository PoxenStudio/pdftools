<script setup lang="ts">
import { computed } from 'vue'

import AppToast from '@/components/base/AppToast.vue'
import { useToastStore } from '@/stores/toast'

const toast = useToastStore()
const item = computed(() => toast.current)
const visible = computed({
  get: () => toast.current !== null,
  set: (value: boolean) => {
    if (!value) {
      toast.dismiss()
    }
  },
})
</script>

<template>
  <AppToast
    v-if="item"
    :key="item.id"
    v-model="visible"
    :message="item.message"
    :type="item.type"
    :duration="item.duration"
  />
</template>
