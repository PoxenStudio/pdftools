<script setup lang="ts">
export interface AppBreadcrumb {
  label: string
  to?: string
}

withDefaults(
  defineProps<{
    title: string
    description?: string
    breadcrumbs?: AppBreadcrumb[]
    loading?: boolean
    maxWidth?: 'fluid' | '1200' | '960'
  }>(),
  {
    description: '',
    breadcrumbs: () => [],
    loading: false,
    maxWidth: '1200',
  },
)
</script>

<template>
  <div class="app-page" :class="`app-page--${maxWidth}`">
    <nav v-if="breadcrumbs.length" class="app-page__crumbs" aria-label="面包屑">
      <template v-for="(crumb, index) in breadcrumbs" :key="`${crumb.label}-${index}`">
        <router-link v-if="crumb.to" :to="crumb.to" class="app-page__crumb-link">{{ crumb.label }}</router-link>
        <span v-else class="app-page__crumb">{{ crumb.label }}</span>
        <span v-if="index < breadcrumbs.length - 1" class="app-page__sep">/</span>
      </template>
    </nav>
    <header class="app-page__header">
      <div class="app-page__heading">
        <h1 class="app-page__title">{{ title }}</h1>
        <p v-if="description" class="app-page__description">{{ description }}</p>
      </div>
      <div v-if="$slots.actions" class="app-page__actions">
        <slot name="actions" />
      </div>
    </header>
    <div v-if="loading" class="app-page__loading" aria-live="polite">
      <v-progress-linear indeterminate color="primary" />
    </div>
    <div class="app-page__body">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.app-page {
  margin: 0 auto;
  padding: var(--at-space-6) var(--at-space-6) var(--at-space-8);
}

.app-page--fluid {
  max-width: none;
}

.app-page--1200 {
  max-width: 1200px;
}

.app-page--960 {
  max-width: 960px;
}

.app-page__crumbs {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  margin-bottom: var(--at-space-3);
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}

.app-page__crumb-link {
  display: inline-flex;
  align-items: center;
  min-height: 24px;
  color: var(--at-text-secondary);
}

.app-page__crumb-link:hover {
  color: var(--at-color-primary);
}

.app-page__sep {
  color: var(--at-text-muted);
}

.app-page__header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--at-space-4);
  min-height: 56px;
  padding-bottom: var(--at-space-5);
}

.app-page__heading {
  min-width: 0;
}

.app-page__title {
  font-size: var(--at-font-2xl);
  font-weight: 600;
  line-height: var(--at-line-tight);
  overflow-wrap: anywhere;
}

.app-page__description {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-lg);
  color: var(--at-text-secondary);
}

.app-page__actions {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  flex-wrap: wrap;
  justify-content: flex-end;
}

.app-page__loading {
  margin-bottom: var(--at-space-4);
}

.app-page__body {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-4);
}

@media (max-width: 959px) {
  .app-page {
    padding: var(--at-space-4) var(--at-space-4) var(--at-space-6);
  }

  .app-page__header {
    flex-direction: column;
  }

  .app-page__actions {
    justify-content: flex-start;
  }
}
</style>
