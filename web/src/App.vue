<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useDisplay, useTheme } from 'vuetify'

import ToastHost from '@/components/business/ToastHost.vue'
import { applyDocumentTheme, type ThemeName } from '@/theme'

const { mdAndUp } = useDisplay()
const theme = useTheme()
const route = useRoute()

const isDark = computed(() => theme.global.current.value.dark)
const themeLabel = computed(() => (isDark.value ? '切换到浅色模式' : '切换到深色模式'))

function toggleTheme(): void {
  const next: ThemeName = isDark.value ? 'mybooks' : 'mybooksDark'
  theme.global.name.value = next
  applyDocumentTheme(next)
}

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
      <router-link to="/" class="app-nav__brand">
        <img class="app-nav__logo" src="/logo.png" alt="PDF Tools" width="44" height="44" />
        <span>PDF Tools</span>
      </router-link>
      <v-spacer />
      <nav v-if="mdAndUp" class="app-nav__links" aria-label="主导航">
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
      <v-btn
        class="app-nav__theme"
        :icon="isDark ? 'mdi-weather-sunny' : 'mdi-weather-night'"
        variant="text"
        :aria-label="themeLabel"
        :title="themeLabel"
        @click="toggleTheme"
      />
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
  display: inline-flex;
  align-items: center;
  gap: var(--at-space-2);
  color: var(--at-text-primary);
  font-size: var(--at-font-lg);
  font-weight: 600;
  letter-spacing: 0.02em;
  text-decoration: none;
}

.app-nav__logo {
  height: 44px;
  width: 44px;
  object-fit: contain;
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

.app-nav__theme {
  margin-left: var(--at-space-1);
  color: var(--at-text-secondary);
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
