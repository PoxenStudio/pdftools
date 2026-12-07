<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string
    message: string
  }>(),
  {
    title: '出错了',
  },
)

const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="app-error-state" role="alert">
    <v-icon icon="mdi-alert-circle-outline" size="32" class="app-error-state__icon" />
    <p class="app-error-state__title">{{ title }}</p>
    <p class="app-error-state__message">{{ message }}</p>
    <v-btn variant="outlined" color="primary" rounded="lg" @click="emit('retry')">重试</v-btn>
  </div>
</template>

<style scoped>
.app-error-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--at-space-2);
  padding: var(--at-space-8) var(--at-space-4);
  text-align: center;
}

.app-error-state__icon {
  color: var(--at-color-danger);
}

.app-error-state__title {
  font-size: var(--at-font-lg);
  font-weight: 600;
}

.app-error-state__message {
  max-width: 460px;
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  overflow-wrap: anywhere;
}
</style>
