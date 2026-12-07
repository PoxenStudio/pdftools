<script setup lang="ts">
withDefaults(
  defineProps<{
    icon?: string
    title: string
    description?: string
  }>(),
  {
    icon: 'mdi-inbox-outline',
    description: '',
  },
)
</script>

<template>
  <div class="app-empty-state">
    <v-icon :icon="icon" size="36" class="app-empty-state__icon" />
    <p class="app-empty-state__title">{{ title }}</p>
    <p v-if="description" class="app-empty-state__desc">{{ description }}</p>
    <div v-if="$slots.default" class="app-empty-state__action">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.app-empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--at-space-2);
  padding: var(--at-space-8) var(--at-space-4);
  text-align: center;
}

.app-empty-state__icon {
  color: var(--at-text-muted);
}

.app-empty-state__title {
  font-size: var(--at-font-lg);
  font-weight: 600;
}

.app-empty-state__desc {
  max-width: 420px;
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.app-empty-state__action {
  margin-top: var(--at-space-2);
}
</style>
