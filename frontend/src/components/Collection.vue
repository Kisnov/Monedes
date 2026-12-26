<script setup>
import { useRoute } from 'vue-router'
import { computed, ref, onMounted, onUnmounted, watch } from 'vue'
import { api, useService } from '../composables/useService'
import CoinEditor from './CoinEditor.vue'
import CoinView from './CoinView.vue'
import SummaryView from './SummaryView.vue'
const route = useRoute()
defineProps(['settings'])
const service = useService()
const coins = ref([]),
  images = ref({}),
  selected = ref(null),
  editing = ref(false),
  draft = ref(null)
const query = ref(''),
  country = ref(''),
  status = ref(''),
  order = ref('recent'),
  missing = ref(false)
const limit = ref(48),
  stats = ref(false),
  notice = ref(''),
  grid = ref(localStorage.catalogMode !== 'list')
const loading = ref(true)
const normalize = (s) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
const indexed = computed(() =>
  coins.value.map((c) => normalize([...c.slice(1, 12), ...c.slice(13)].join(' ')))
)
const countries = computed(() =>
  [...new Set(coins.value.map((c) => c[9]).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'))
)
const counts = computed(() => {
  const map = new Map()
  for (const c of coins.value) if (c[9]) map.set(c[9], (map.get(c[9]) || 0) + 1)
  return [...map].sort((a, b) => b[1] - a[1]).slice(0, 10)
})
const results = computed(() => {
  const words = normalize(query.value.trim()).split(/\s+/)
  const rows = coins.value.filter(
    (c, i) =>
      (!country.value || c[9] === country.value) &&
      (!status.value || c[2] === status.value) &&
      (!missing.value || !c[12]) &&
      words.every((w) => indexed.value[i].includes(w))
  )
  if (order.value === 'recent') rows.reverse()
  if (order.value === 'year') rows.sort((a, b) => b[6] - a[6])
  if (order.value === 'title') rows.sort((a, b) => String(a[1]).localeCompare(b[1], 'es', { numeric: true }))
  return rows
})
watch(results, () => (limit.value = 48))
watch(grid, (v) => (localStorage.catalogMode = v ? 'grid' : 'list'))
async function reload() {
  try {
    const { data } = await api.get('/api/coins', { params: { f: 'collection.db' } })
    if (!Array.isArray(data)) throw Error()
    coins.value = data
  } catch {
    notice.value = 'No se pudo actualizar la colección. Recarga la página para volver a entrar.'
  } finally {
    loading.value = false
  }
}
defineExpose({ showStats: () => (stats.value = true) })
onMounted(reload)
onUnmounted(() => Object.values(images.value).forEach((url) => url && URL.revokeObjectURL(url)))
async function preview(c) {
  if (!c[12] || c[12] in images.value) return
  images.value[c[12]] = null
  const blob = await service.loadImage(c[0], 'image')
  if (blob) images.value[c[12]] = URL.createObjectURL(new Blob([blob]))
  else delete images.value[c[12]]
}
function reset() {
  query.value = country.value = status.value = ''
  missing.value = false
}
let requestId = 0
watch(selected, () => requestId++, {flush:'sync'})
async function edit(id) {
  const request = ++requestId
  try {
    const record = id ? (await api.get('/api/editor/' + id)).data : null
    if (request !== requestId || selected.value !== id || editing.value) return
    if (id && record?.id !== id) throw Error()
    draft.value = record
    editing.value = true
  } catch {
    notice.value = 'No se pudo abrir la ficha. Recarga la página.'
  }
}
async function saved(record) {
  editing.value = false
  selected.value = null
  notice.value = 'Moneda guardada'
  await reload()
  selected.value = record.id
}
function choose(name) {
  reset()
  country.value = name
  stats.value = false
}
</script>
<template>
  <div class="catalog">
    <div class="heading">
      <div>
        <h1>Mi colección</h1>
        <p>{{ coins.length.toLocaleString('es-ES') }} fichas · {{ countries.length }} países</p>
      </div>
      <v-btn color="primary" prepend-icon="mdi-plus" height="46" variant="flat" @click="edit(null)"
        >Añadir moneda</v-btn
      >
    </div>
    <div class="tools">
      <v-text-field
        :model-value="query"
        placeholder="País, año, valor o referencia"
        aria-label="Buscar monedas"
        variant="outlined"
        density="comfortable"
        prepend-inner-icon="mdi-magnify"
        hide-details
        clearable
        @click:clear="query = ''"
        @update:model-value="(v) => (query = v || '')"
      />
      <select v-model="country" aria-label="País">
        <option value="">País</option>
        <option v-for="name in countries" :key="name">{{ name }}</option>
      </select>
      <select v-model="status" aria-label="Estado">
        <option value="">Estado</option>
        <option v-for="(label, k) in settings.statuses" :key="k" :value="k">{{ label }}</option>
      </select>
    </div>
    <div class="bar">
      <strong aria-live="polite">{{ results.length }} resultados</strong>
      <v-btn v-if="country || status || query || missing" size="small" variant="text" @click="reset"
        >Limpiar</v-btn
      >
      <v-spacer />
      <select v-model="order" aria-label="Ordenar">
        <option value="recent">Recientes</option>
        <option value="first">Original</option>
        <option value="year">Año</option>
        <option value="title">Título</option>
      </select>
      <v-btn
        :icon="grid ? 'mdi-format-list-bulleted' : 'mdi-view-grid-outline'"
        :aria-label="grid ? 'Ver lista' : 'Ver galería'"
        variant="text"
        @click="grid = !grid"
      />
    </div>
    <p v-if="!loading && !results.length" class="py-8">
      No hay monedas que coincidan. Prueba con otro término o limpia los filtros.
    </p>
    <div :class="grid ? 'gallery' : 'rows'">
      <button
        v-for="c in results.slice(0, limit)"
        :key="c[0] + '-' + c[12]"
        class="piece"
        @click="selected = c[0]"
        v-intersect="(visible) => visible && preview(c)"
      >
        <span class="image"
          ><img v-if="images[c[12]]" :src="images[c[12]]" alt="" /><span v-else-if="!c[12]"
            >Sin foto</span
          ></span
        >
        <span class="caption"
          ><strong>{{ c[1] || [c[4], c[5]].join(' ') }}</strong
          ><span>{{ [c[9], c[6]].filter(Boolean).join(' · ') }}</span></span
        >
        <small v-if="!grid">{{ settings.statuses[c[2]] }}</small>
      </button>
    </div>
    <div
      v-if="limit < results.length"
      :key="limit"
      v-intersect="
        (v) => {
          if (v) limit += 48
        }
      "
      style="height: 3px"
    />
    <v-dialog
      :model-value="!!selected && route.name !== 'images'"
      @update:model-value="
        (v) => {
          if (!v) selected = null
        }
      "
      :fullscreen="$vuetify.display.smAndDown"
      max-width="860"
      scrollable
    >
      <v-card v-if="selected"
        ><v-toolbar color="surface"
          ><v-btn
            icon="mdi-arrow-left"
            aria-label="Volver a la colección"
            @click="selected = null"
          /><v-toolbar-title>Ficha</v-toolbar-title
          ><v-btn prepend-icon="mdi-pencil-outline" color="primary" @click="edit(selected)"
            >Editar</v-btn
          ></v-toolbar
        >
        <v-card-text class="pa-4"><CoinView :settings="settings" :coin_id="selected" /></v-card-text>
      </v-card>
    </v-dialog>
    <CoinEditor
      v-if="editing"
      :coin="draft"
      :coins="coins"
      :statuses="settings.statuses"
      @close="editing = false"
      @saved="saved"
    />
    <v-dialog v-model="stats" max-width="610" scrollable
      ><v-card>
        <v-toolbar color="surface" title="Estadísticas"
          ><v-btn icon="mdi-close" aria-label="Cerrar" @click="stats = false"
        /></v-toolbar>
        <v-card-text
          ><SummaryView /><v-btn
            variant="tonal"
            @click="
              reset(); missing = true; stats = false
            "
            >Sin miniatura · {{ coins.filter((c) => !c[12]).length }}</v-btn
          >
          <h3 class="mt-5 mb-2">Los 10 países con más fichas</h3>
          <button v-for="[name, n] in counts" :key="name" class="chart" @click="choose(name)">
            <span>{{ name }}</span
            ><span class="track"><i :style="{ width: (n / counts[0][1]) * 100 + '%' }" /></span
            ><strong>{{ n }}</strong>
          </button>
        </v-card-text>
      </v-card></v-dialog
    >
    <v-snackbar :model-value="!!notice" @update:model-value="notice = ''">{{ notice }}</v-snackbar>
  </div>
</template>
<style scoped>
.piece,
.chart {
  background: transparent;
  color: inherit;
  border: none;
  cursor: pointer;
  padding: 0;
  font: inherit;
}
.piece:focus-visible,
.chart:focus-visible {
  outline: 3px solid #185c4d;
  outline-offset: 3px;
}
.tools :deep(input::placeholder) {
  opacity: 1;
  color: #586965;
}
.tools :deep(.v-field__prepend-inner) {
  margin-right: 8px;
}
.catalog :deep(.v-btn__prepend) {
  margin-right: 7px;
}
.catalog {
  max-width: 1440px;
  margin: auto;
  padding: 36px 4vw 64px;
  color: #192f2d;
}
.heading,
.bar,
.piece,
.image,
.chart {
  display: flex;
  align-items: center;
}
.heading {
  justify-content: space-between;
  margin-bottom: 26px;
  gap: 8px;
}
h1 {
  font: normal clamp(27px, 4vw, 46px) / 1.16 Georgia, serif;
  letter-spacing: -0.03em;
}
.heading p,
.caption span,
small {
  color: #536460;
  font-size: 14px;
}
.heading p {
  margin-top: 5px;
}
.tools {
  display: grid;
  grid-template-columns: 2fr 1fr 1fr;
  gap: 12px;
}
select {
  appearance: auto;
  background: white;
  border: 1px solid #939d98;
  color: #233f39;
  padding: 0 10px;
  min-width: 0;
  border-radius: 6px;
  min-height: 44px;
  font-size: 16px;
}
.bar {
  margin: 12px 0;
  gap: 6px;
  font-size: 14px;
  flex-wrap: wrap;
}
.bar select {
  border: 0;
  background: transparent;
  font-size: 14px;
}
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(225px, 1fr));
  gap: 26px 20px;
}
.piece {
  width: 100%;
  text-align: left;
  gap: 12px;
  min-width: 0;
}
.gallery .piece {
  flex-direction: column;
  align-items: stretch;
}
.image {
  background: #ebe9e2;
  border-radius: 10px;
  justify-content: center;
  aspect-ratio: 1.85;
  overflow: hidden;
  color: #63675e;
  font-size: 14px;
}
.image img {
  width: 94%;
  height: 90%;
  object-fit: contain;
  transition: transform 0.2s ease-out;
}
.caption {
  display: grid;
  gap: 3px;
  overflow-wrap: anywhere;
  line-height: 1.28;
}
.caption strong {
  font-weight: 600;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.rows .piece {
  padding: 10px 0;
  border-bottom: 1px solid #dcded8;
}
.rows .image {
  width: clamp(90px, 18vw, 156px);
  flex: none;
}
.rows small {
  margin-left: auto;
}
.chart {
  width: 100%;
  gap: 12px;
  min-height: 44px;
  text-align: left;
}
.chart span:first-child {
  width: 35%;
  overflow-wrap: anywhere;
}
.track {
  flex: 1;
  background: #e6ece9;
}
.track i {
  display: block;
  height: 10px;
  background: #216454;
}
.chart strong {
  width: 4ch;
  text-align: right;
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .piece:hover img {
    transform: scale(1.05);
  }
}
@media (max-width: 720px) {
  .catalog {
    padding: 22px 14px 48px;
  }
  .heading {
    margin-bottom: 20px;
  }
  .heading .v-btn {
    font-size: 13px;
    padding: 0 12px;
  }
  .tools {
    grid-template-columns: 1fr 1fr;
    gap: 8px;
  }
  .tools :deep(.v-input) {
    grid-column: 1/-1;
  }
  .gallery {
    grid-template-columns: 1fr 1fr;
    gap: 20px 12px;
  }
  .caption {
    font-size: 14px;
  }
  .caption span {
    font-size: 13px;
  }
  .bar {
    gap: 0;
  }
  .bar select {
    padding: 0 2px;
  }
  .rows small {
    display: none;
  }
}
</style>
