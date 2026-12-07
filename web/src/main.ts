import { createPinia } from 'pinia'
import { createApp } from 'vue'
import { createVuetify } from 'vuetify'
import 'vuetify/styles'
import '@mdi/font/css/materialdesignicons.css'

import App from './App.vue'
import router from './router'
import './styles/tokens.css'
import './styles/base.css'

const vuetify = createVuetify({
  theme: {
    defaultTheme: 'mybooks',
    themes: {
      mybooks: {
        dark: false,
        colors: {
          background: '#f6f5f4',
          surface: '#ffffff',
          primary: '#5645d4',
          'primary-darken-1': '#4534b3',
          secondary: '#5d5b54',
          success: '#1aae39',
          warning: '#dd5b00',
          error: '#e03131',
          info: '#0075de',
          'on-primary': '#ffffff',
          'on-surface': '#1a1a1a',
        },
      },
    },
  },
  defaults: {
    VBtn: { rounded: 'lg' },
    VTextField: {
      variant: 'outlined',
      density: 'comfortable',
      color: 'primary',
      hideDetails: 'auto',
    },
    VSelect: {
      variant: 'outlined',
      density: 'comfortable',
      color: 'primary',
      hideDetails: 'auto',
    },
    VTextarea: {
      variant: 'outlined',
      density: 'comfortable',
      color: 'primary',
      hideDetails: 'auto',
    },
    VSwitch: { color: 'primary', hideDetails: 'auto' },
    VCheckbox: { color: 'primary', hideDetails: 'auto' },
    VProgressLinear: { color: 'primary', rounded: true },
  },
})

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.use(vuetify)
app.mount('#app')
