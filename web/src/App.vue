<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useDisplay } from 'vuetify'

import ToastHost from '@/components/business/ToastHost.vue'

const display = useDisplay()
const route = useRoute()

const navItems = [
  { label: '工作台', to: '/', matches: (path: string) => path === '/' || path.startsWith('/workspace') },
  { label: '任务', to: '/jobs', matches: (path: string) => path.startsWith('/jobs') },
  { label: 'PDF 工具', to: '/tools', matches: (path: string) => path.startsWith('/tools') },
  { label: '系统', to: '/system', matches: (path: string) => path.startsWith('/system') },
]

function isActive(matches: (path: string) => boolean): boolean {
  return matches(route.path)
}
</script>

<template>
  <v-app>
    <v-app-bar class="app-nav" height="64" flat>
      <a
        class="app-nav__brand"
        href="https://mybooks.top"
        target="_blank"
        rel="noopener noreferrer"
      >
        MyBooks · PoxenStudio
      </a>
      <v-spacer />
      <nav v-if="display.mdAndUp" class="app-nav__links" aria-label="主导航">
        <v-btn
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          variant="text"
          class="app-nav__link"
          :class="{ 'app-nav__link--active': isActive(item.matches) }"
        >
          {{ item.label }}
        </v-btn>
      </nav>
      <v-menu v-else location="bottom end">
        <template #activator="{ props: activatorProps }">
          <v-btn
            v-bind="activatorProps"
            icon="mdi-menu"
            variant="text"
            aria-label="打开导航"
          />
        </template>
        <v-list density="compact">
          <v-list-item
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            :title="item.label"
          />
        </v-list>
      </v-menu>
    </v-app-bar>
    <v-main class="app-main">
      <router-view />
    </v-main>
    <ToastHost />
  </v-app>
</template>

<style scoped>
.app-nav {
  border-bottom: 1px solid var(--at-border);
  padding: 0 var(--at-space-6);
}

.app-nav__brand {
  font-size: var(--at-font-lg);
  font-weight: 600;
  color: var(--at-text-primary);
  letter-spacing: -0.01em;
}

.app-nav__links {
  display: flex;
  align-items: center;
  gap: var(--at-space-1);
}

.app-nav__link {
  color: var(--at-text-secondary);
  font-size: var(--at-font-md);
}

.app-nav__link--active {
  color: var(--at-text-primary);
  font-weight: 600;
}

.app-main {
  background: var(--at-bg-page);
}

@media (max-width: 599px) {
  .app-nav {
    padding: 0 var(--at-space-4);
  }
}
</style>
