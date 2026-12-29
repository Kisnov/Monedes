<script setup>
import {computed, onMounted, ref, watch} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {useDisplay, useTheme} from 'vuetify'
import {appTitle} from "@/composables/appTitle.js";
import FileUploaderView from '@/components/FileUploaderView.vue'
import Collection from '@/components/Collection.vue'
import { useAccess } from './composables/useAccess'
const catalog = ref(null)
const { starting, failure, prompt, login, unavailable, retry, backToDraft } = useAccess(catalog)
import CoinListView from "@/components/CoinListView.vue";
import SettingsView from "@/components/SettingsView.vue";
import AboutView from "@/components/AboutView.vue";
import CoinView from "@/components/CoinView.vue";
import ImagesView from "@/components/ImagesView.vue";
import SummaryView from "@/components/SummaryView.vue";
import {currentTheme, serverUrl, apiKey, currentLayout} from "@/composables/useSettings";
import PasswordDialog from '@/components/PasswordDialog.vue'
import FileServerView from "@/components/FileServerView.vue";
import {useGlobalStatus} from "@/composables/useGlobalStatus.js";
import {api, useService} from "@/composables/useService.js";
import WhatsNew from './components/WhatsNew.vue'
import UpdatedPrompt from "@/components/UpdatedPrompt.vue";
import i18n from "@/i18n";

const appVersion = import.meta.env.VITE_APP_VERSION;

const passwordDialog = ref()

const globalStatus = useGlobalStatus();
const service = useService(passwordDialog);
const isLoading = globalStatus.isLoading;
const hasError = globalStatus.hasError;
const hasWarning = globalStatus.hasWarning;

const isNativeApp = import.meta.env.VITE_PLATFORM_ANDROID;
const isServerLess = import.meta.env.VITE_SERVERLESS;
const serverVersion = ref(null)
const serverFileList = ref([])
const collectionSettings = ref({})
let isOpened = false;

const drawer = ref(false)
const coinListViewRef = ref(null)

const router = useRouter()
const route = useRoute()

const appTheme = useTheme()

const updateAddressBar = () => {
  const surface = appTheme.current.value.colors.surface
  document.documentElement.style.colorScheme = appTheme.global.name.value
  document.documentElement.style.backgroundColor = appTheme.current.value.colors.background
  let metaTag = document.querySelector('meta[name="theme-color"]')
  if (!metaTag) {
    metaTag = document.createElement('meta')
    metaTag.name = 'theme-color'
    document.head.appendChild(metaTag)
  }

  metaTag.setAttribute('content', surface)
}

const refreshApp = async () => {
  if (coinListViewRef.value)
    coinListViewRef.value.clear()

  await router.replace('/');
  isOpened = false;

  if (await testServerConnection()) {
    serverFileList.value = await service.getServerFileList();
  }
}

const { mdAndUp } = useDisplay();
const isTabletView = computed(() => {
  return currentLayout.value === 'tablet' && mdAndUp.value;
});
watch(isTabletView, () => {
  refreshApp();
});
const isCoinDetailsPage = computed(() => !!coinListViewRef.value?.coinId);

const testServerConnection = async () => {
  if (isServerConfigured.value) {
    serverVersion.value = await service.getServerVersion();
    if (serverVersion.value !== null) {
      if (serverVersion.value !== appVersion) {
        globalStatus.warning.value = i18n.global.t('The server version is different from the application version');
      }

      return true;
    }
  }

  return false;
}

const isServerConfigured = computed(() => {
  if (isServerLess)
    return false;

  if (isNativeApp) {
    const serverUrl = localStorage.getItem('serverUrl');
    if (!serverUrl)
      return false;
  }

  return true;
});

const isServerAvailable = computed(() => {
  if (!isServerConfigured.value)
    return false;

  if (serverVersion.value === null)
    return false;

  return true;
});

const modes = {
  system: ['Sistema', 'mdi-monitor-cellphone'],
  light: ['Claro', 'mdi-weather-sunny'],
  dark: ['Oscuro', 'mdi-weather-night'],
}
watch(currentTheme, mode => appTheme.change(mode))
watch(() => appTheme.global.name.value, updateAddressBar, { immediate: true })

onMounted(async () => {


  if (!isServerLess) {
    watch(serverUrl, async () => {
      await refreshApp();
    });
    watch(apiKey, async () => {
      await refreshApp();
    });
  }

  if (isNativeApp) {
    const { App } = await import('@capacitor/app');
    await App.addListener('backButton', ({ canGoBack }) => {
      if (router.currentRoute.value.name === 'home' || !canGoBack) {
        App.minimizeApp();
        // App.exitApp();
      } else {
        router.back();
      }
    });
  }

  try {
    await start()
    const cannotOpen = !serverVersion.value ||
      (!serverFileList.value.length && globalStatus.hasError.value) ||
      (isOpened && !collectionSettings.value.type)
    if (starting.value && cannotOpen && !collectionSettings.value.type) {
      failure.value ||= unavailable
    }
  } catch (error) {
    if (!starting.value) throw error
    failure.value ||= unavailable
  } finally {
    starting.value = false
  }
})

async function start() {
  await router.isReady()
  const urlParam = route.query.db

  await refreshApp();

  if (urlParam && !serverFileList.value.includes("collection.db")) {
    const dbUrl = decodeURIComponent(urlParam)
    await openFile(dbUrl, 'url')
    if (collectionSettings.value.type) failure.value = ''
  } else if (failure.value) {
    return
  } else if (serverFileList.value.includes('collection.db') && (serverFileList.value.length === 1 ||
      (await api.get('/api/settings', { params: { f: 'collection.db' } })).data.editable)) {
    const file = sessionStorage.getItem('catalogFile')
    if (file && file !== 'collection.db' && serverFileList.value.includes(file)) {
      await openFile(file, 'remote')
    }
    if (!collectionSettings.value.editable) {
      sessionStorage.removeItem('catalogFile')
      await openFile('collection.db', 'remote')
    }
  } else if (serverFileList.value.length === 1) {
    await openFile(serverFileList.value[0], 'remote')
  }
}

const openFile = async (file, connection_type) => {
  if (!file)
    return;

  if (coinListViewRef.value !== null)
    coinListViewRef.value.clear()

  const stopClearWatch = watch(coinListViewRef, (newVal) => {
    if (newVal) {
      coinListViewRef.value.clear()
    }
  })

  await router.replace('/')
  collectionSettings.value = {};
  isOpened = true;

  let ret = null

  if (connection_type === 'remote') {
    appTitle.pushTitle(file.replace(/\.db$/, ""))

    ret = await service.openRemoteFile(file);
  }
  else if (connection_type === 'local') {
    appTitle.pushTitle(file.name.replace(/\.db$/, ""))

    ret = await service.openLocalFile(file);
  }
  else if (connection_type === 'url') {
    const urlObj = new URL(file)
    appTitle.pushTitle(urlObj.pathname.split('/').pop().replace(/\.db$/, ""))

    ret = await service.openUrlFile(file);
  }

  if (ret) {
    if (ret.editable) ret.file = file
    collectionSettings.value = ret;

    if (!ret.editable) await coinListViewRef.value.onOpenFile()
  }

  stopClearWatch()
}

const handleRemoteFileSelected = async (file) => {
  await openFile(file, 'remote')
}

const handleFileUpload = async (file) => {
  await openFile(file, 'local')
}
</script>

<template>
  <v-app>
    <dialog ref="prompt" class="access-message" aria-labelledby="access-title" @cancel.prevent="backToDraft">
      <h2 id="access-title">Tu sesión ha caducado</h2>
      <p>Identifícate en otra pestaña y vuelve aquí. Mantén esta pestaña abierta para conservar tus cambios.</p>
      <a :href="login" target="_blank" rel="noopener">Identificarme</a>
      <v-btn variant="text" @click="backToDraft">Volver a la edición</v-btn>
    </dialog>
    <main v-if="starting || failure">
      <section class="access-message" role="status">
        <h1>Monedes</h1>
        <p>{{ failure || 'Abriendo tu colección…' }}</p>
        <v-btn v-if="failure" color="primary" @click="retry">Reintentar</v-btn>
        <v-progress-linear v-else indeterminate color="primary" />
        <v-btn v-if="failure" variant="text" @click="failure = ''; router.push('/settings')">Configuración</v-btn>
      </section>
    </main>

    <v-app-bar v-if="collectionSettings.editable" color="surface" :elevation="0">
      <v-btn v-if="route.name==='images'" icon="mdi-arrow-left" aria-label="Volver" @click="router.back()"/>
      <v-icon v-else style="margin:0 10px 0 18px" color="primary" size="30" icon="mdi-circle-multiple-outline"/>
      <v-toolbar-title class="brand">Monedes</v-toolbar-title>
      <v-menu>
        <template #activator="{ props }">
          <v-btn v-bind="props" :icon="modes[currentTheme]?.[1]" aria-label="Tema" :title="'Tema · ' + modes[currentTheme]?.[0]" />
        </template>
        <v-list aria-label="Tema">
          <v-list-item v-for="([title, icon], mode) in modes" :key="mode" :title="title"
            :prepend-icon="icon" :active="currentTheme === mode" @click="currentTheme = mode" />
        </v-list>
      </v-menu>
      <WhatsNew v-if="route.name !== 'images'" />
      <v-btn v-if="route.name !== 'images'" color="primary" :variant="route.query.view === 'stats' ? 'tonal' : 'text'"
        :aria-label="route.query.view === 'stats' ? 'Volver al catálogo' : 'Estadísticas'"
        :icon="!mdAndUp" @click="catalog.toggleStats()">
        <v-icon :icon="route.query.view === 'stats' ? 'mdi-arrow-left' : 'mdi-chart-bar'" />
        <span v-if="mdAndUp" style="margin-left: 8px">{{ route.query.view === 'stats' ? 'Catálogo' : 'Estadísticas' }}</span>
      </v-btn>
    </v-app-bar>
    <v-app-bar v-else-if="!starting && !failure" color="surface" :elevation="0">
      <v-app-bar-nav-icon v-if="route.name === 'home' || (route.name === 'open' && !isOpened)"
        @click="drawer = !drawer"
      ></v-app-bar-nav-icon>
      <v-app-bar-nav-icon  v-else
        icon="mdi-chevron-left"
        @click="router.back()"
      ></v-app-bar-nav-icon>

      <v-toolbar-title>{{ appTitle.title }}</v-toolbar-title>
    </v-app-bar>

    <v-navigation-drawer v-model="drawer" temporary>
      <v-list>
        <v-list-item
          prepend-icon="mdi-cloud-upload"
          :title="$t('title_open')"
          value="open"
          @click="router.push('/open'); drawer = false"
          :active="route.name === 'open'"
        ></v-list-item>
        <v-list-item
          v-if="isOpened"
          prepend-icon="mdi-text-box-outline"
          :title="$t('title_summary')"
          value="summary"
          @click="router.push('/summary'); drawer = false"
          :active="route.name === 'summary'"
        ></v-list-item>
        <v-list-item
          prepend-icon="mdi-cog"
          :title="$t('title_settings')"
          value="settings"
          @click="router.push('/settings'); drawer = false"
          :active="route.name === 'settings'"
        ></v-list-item>
        <v-list-item
          prepend-icon="mdi-information"
          :title="$t('title_about')"
          value="about"
          @click="router.push('about'); drawer = false"
          :active="route.name === 'about'"
        ></v-list-item>
      </v-list>
    </v-navigation-drawer>

    <v-main v-if="collectionSettings.editable">
      <Collection ref="catalog" :settings="collectionSettings" :files="serverFileList" v-show="route.name!=='images'"/>
      <ImagesView v-if="route.name==='images'" class="mx-auto"/>
    </v-main>
    <v-main v-else>
      <FileUploaderView v-if="!starting && !failure && ((route.name === 'home' && !isOpened) || route.name === 'open')"
        :onFileUploaded="handleFileUpload" class="mx-auto" />
      <FileServerView v-if="!starting && !failure && ((route.name === 'home' && !isOpened) || route.name === 'open') && isServerAvailable"
        :file_list="serverFileList" :onFileSelected="handleRemoteFileSelected" class="mx-auto" />

      <!-- phone layout -->
      <template v-if="!isTabletView && isOpened">
        <KeepAlive>
          <CoinListView v-if="route.name === 'home'"
            :settings="collectionSettings"
            :isTabletView="false"
            ref="coinListViewRef" />
        </KeepAlive>
        <CoinView v-if="route.name === 'coin'"
          :settings="collectionSettings" />
      </template>
      <!-- tablet layout -->
      <KeepAlive v-if="isTabletView && isOpened">
        <v-container v-if="route.name === 'home'"
                     fluid class="pa-0">
          <v-row no-gutters>
            <v-col cols="12" md="4" class="border-end fill-height">
              <CoinListView :settings="collectionSettings"
                :isTabletView="true"
                ref="coinListViewRef" />
            </v-col>
            <v-col cols="12" md="8" v-if="isCoinDetailsPage">
              <CoinView :settings="collectionSettings" :coin_id="coinListViewRef.coinId" />
            </v-col>
          </v-row>
        </v-container>
      </KeepAlive>

      <SummaryView v-if="route.name === 'summary' && isOpened" />
      <ImagesView v-if="route.name === 'images' && isOpened" class="mx-auto" />
      <SettingsView v-if="route.name === 'settings'" />
      <AboutView v-if="route.name === 'about'" class="mx-auto" />

      <v-overlay
        v-model="isLoading"
        class="align-center justify-center"
        persistent
        location="center"
      >
        <div class="d-flex flex-column align-center">
          <v-progress-circular
            color="primary"
            indeterminate
            size="64"
          ></v-progress-circular>
          <span class="mt-4 text-white">{{ globalStatus.status }}</span>
        </div>
      </v-overlay>

<!-- Alternative alert message
      <v-alert
        v-model="hasError"
        border="start"
        icon="$error"
        color="error"
        :title="globalStatus.status"
        variant="tonal"
        closable
        @click:close="globalStatus.clear()"
      >
        {{ error }}
      </v-alert>
-->
      <v-snackbar v-model="hasError" :timeout="15000" color="error" variant="tonal">
        <div class="text-subtitle-1 pb-2">{{ globalStatus.status }}</div>
        <p>{{ globalStatus.error }}</p>

        <template v-slot:actions>
          <v-btn
            icon="mdi-close"
            variant="text"
            @click="globalStatus.clear()"
          ></v-btn>
        </template>
      </v-snackbar>
      <v-snackbar v-model="hasWarning" :timeout="10000" color="warning" variant="tonal">
        <div class="text-subtitle-1 pb-2">{{ globalStatus.warning }}</div>

        <template v-slot:actions>
          <v-btn
            icon="mdi-close"
            variant="text"
            @click="globalStatus.clear()"
          ></v-btn>
        </template>
      </v-snackbar>

      <PasswordDialog ref="passwordDialog" />
    </v-main>
    <UpdatedPrompt :has-draft="() => catalog?.hasDraft()" />
  </v-app>
</template>

<style scoped>
.access-message {
  width: min(92vw, 430px);
  margin: auto;
  border: 0;
  border-radius: 12px;
  padding: 24px;
}
section.access-message { margin-top: 20vh; }
.access-message p { margin: 12px 0 20px; }
.access-message a {
  display: inline-block;
  background: var(--accent);
  color: var(--on-accent);
  padding: 12px 18px;
  border-radius: 8px;
  font-weight: 600;
}
.access-message::backdrop { background: #020617bb; }

header {
  line-height: 1.5;
}

@media (min-width: 1024px) {
  header {
    display: flex;
    place-items: center;
    padding-right: calc(var(--section-gap) / 2);
  }
}

.mx-auto {
    margin-left: auto !important;
    margin-right: auto !important;
}
</style>
