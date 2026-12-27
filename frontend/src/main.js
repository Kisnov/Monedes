import './assets/main.css'
import '@mdi/font/css/materialdesignicons.css'

import { createApp } from 'vue'

// Vuetify
import 'vuetify/styles'
import { createVuetify } from 'vuetify'
import { createVueI18nAdapter } from 'vuetify/locale/adapters/vue-i18n'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'
import { currentTheme } from './composables/useSettings'
import { md3 } from 'vuetify/blueprints'
import { useI18n } from 'vue-i18n'

// Components
import App from './App.vue'
import router from './router'
import i18n from './i18n'

const vuetify = createVuetify({
  components,
  directives,
  blueprint: md3,
  locale: {
    adapter: createVueI18nAdapter({ i18n, useI18n }),
  },
  theme: {
    defaultTheme: currentTheme.value,
    themes: {
      light: {
        dark: false,
        colors: {
          background: '#f6f8fb', surface: '#ffffff', primary: '#006e87',
          'on-background': '#111827', 'on-surface': '#111827', 'on-primary': '#ffffff',
        }
      },
      dark: {
        dark: true,
        colors: {
          background: '#090c11', surface: '#121720', primary: '#39cbe7',
          'on-background': '#f1f5f9', 'on-surface': '#f1f5f9', 'on-primary': '#061820',
        }
      }
    }
  }
})

const app = createApp(App)
app.use(i18n)
app.use(router)
app.use(vuetify)
app.mount('#app')
