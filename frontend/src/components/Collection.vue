<script setup>
import { useRoute, useRouter } from 'vue-router'
import { nextTick, computed, reactive, ref, onMounted, onUnmounted, watch } from 'vue'
import { api, useService } from '../composables/useService'
import ColumnPicker from './ColumnPicker.vue'
import LibraryDialog from './LibraryDialog.vue'
import CoinEditor from './CoinEditor.vue'
import CoinView from './CoinView.vue'
import CatalogStats from './CatalogStats.vue'
const route = useRoute()
const router = useRouter()
const stats = computed(() => route.query.view === 'stats')
let catalogScroll = 0

function toggleStats() {
  const query = { ...route.query }
  if (stats.value) delete query.view
  else query.view = 'stats'
  router.push({ path: route.path, query })
}

watch(stats, async open => {
  if (open) catalogScroll = window.scrollY
  await nextTick()
  window.scrollTo(0, open ? 0 : catalogScroll)
})
const props = defineProps(['settings', 'files'])
const service = useService()
const coins = ref([]),
  images = ref({}),
  selected = ref(null),
  editing = ref(false),
  draft = ref(null)
const query = ref(''),
  order = ref('recent'),
  missing = ref(false)
const selectedRow = computed(() => coins.value.find((c) => c[0] === selected.value))
const expanded = ref(false)
const fields = {
  country: 'País',
  status: 'Estado',
  year: 'Año',
  series: 'Serie',
  mint: 'Ceca',
  type: 'Tipo',
  period: 'Periodo',
  denomination: 'Denominación',
  payplace: 'Lugar de compra',
  saleplace: 'Lugar de venta',
  storage: 'Almacenamiento',
  grade: 'Conservación',
  material: 'Material',
  purchaseYear: 'Año de compra',
  photos: 'Fotografías',
}
const columns = {
  title: 'Título',
  ...fields,
  mintmark: 'Marca de ceca',
  catalog1: 'Catálogo 1',
  catalog2: 'Catálogo 2',
  weight: 'Peso (g)',
  diameter: 'Diámetro (mm)',
  quantity: 'Cantidad',
  paydate: 'Fecha de compra',
  paid: 'Total pagado',
}
const visible = ref([])
const tableWidth = computed(() => visible.value.reduce((sum, c) => sum + c.width, 0))
const indexes = {
  title: 1,
  country: 9,
  status: 2,
  year: 6,
  series: 8,
  mint: 13,
  type: 14,
  period: 15,
  mintmark: 7, catalog1: 10, catalog2: 11,
  weight: 16, diameter: 17, material: 18,
  payplace: 19, saleplace: 20, storage: 21, grade: 22,
  quantity: 23, paydate: 24, paid: 25,
}
const collator = new Intl.Collator('es', {
  numeric: true,
  sensitivity: 'base',
})
const filters = reactive(Object.fromEntries(Object.keys(fields).map(k => [k, new Map()])))
const active = computed(() => Object.keys(filters).filter(k => filters[k].size))
const inclusions = computed(() => new Set(active.value.filter(k => [...filters[k].values()].includes(true))))
function accepts(k, v) {
  return filters[k].get(v) ?? !inclusions.value.has(k)
}
const facet = ref('country')
const searchChoice = ref('')
const picker = ref(null)
watch(() => route.name, name => {
  if (name === 'images') picker.value?.close()
})
async function openFilter(k) {
  facet.value = k
  searchChoice.value = ''
  await nextTick()
  picker.value.showModal()
  picker.value.querySelector(".choices").scrollTop = 0
}
function toggle(v) {
  const selection = filters[facet.value]
  if (selection.get(v) === false) selection.delete(v)
  else selection.set(v, !selection.has(v))
}
const choices = computed(() => options.value[facet.value].filter(([v]) =>
  normalize(label(facet.value, v)).includes(normalize(searchChoice.value.trim()))
))
const extraCount = computed(() => active.value.filter((k) => k !== 'country' && k !== 'status').length)
function value(c, k) {
  if (k === 'purchaseYear') {
    const date = String(c[24] || '').trim()
    if (!/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(date)) return ''
    const time = Date.parse(date)
    return Number.isFinite(time) && new Date(time).toISOString().startsWith(date) ? date.slice(0, 4) : ''
  }
  if (k === 'photos' && c.length < 29) return ''
  if (k === 'photos') return c[27] && c[28] ? 'Ambas caras' :
    c[27] ? 'Falta el reverso' : c[28] ? 'Falta el anverso' : 'Sin fotos'
  if (k === 'denomination') return [c[4], c[5]].join(' ').trim()
  if (k === 'title' && !c[1]) return value(c, 'denomination')
  return String(c[indexes[k]] ?? '').trim()
}
function label(k, v) {
  if (!v) return 'Sin datos'
  if (k === 'year' && Number(v) < 0) return Math.abs(Number(v)) + ' a. C.'
  return k === 'status' ? props.settings.statuses[v] || v : v
}
const countries = computed(() => new Set(coins.value.map((c) => value(c, 'country')).filter(Boolean)).size)
const matching = computed(() => {
  const words = normalize(query.value.trim()).split(/\s+/)
  return coins.value.filter((c, i) =>
    (!missing.value || !c[12]) && words.every((word) => indexed.value[i].includes(word))
  )
})
// Count each choice against the other filters so a selection can be replaced directly.
const options = computed(() => {
  const keys = Object.keys(fields)
  const totals = Object.fromEntries(keys.map((k) => [k, new Map()]))
  for (const c of matching.value) {
    const excluded = active.value.filter((k) => !accepts(k, value(c, k)))
    if (excluded.length > 1) continue
    for (const k of excluded.length ? excluded : keys) {
      const v = value(c, k)
      totals[k].set(v, (totals[k].get(v) || 0) + 1)
    }
  }
  return Object.fromEntries(keys.map((k) => {
    for (const v of filters[k].keys()) if (!totals[k].has(v)) totals[k].set(v, 0)
    return [k, [...totals[k]].sort(([a], [b]) =>
      k === 'year' ? Number(b) - Number(a) : collator.compare(label(k, a), label(k, b))
    )]
  }))
})
const limit = ref(48),
  notice = ref(''),
  grid = ref(localStorage.catalogMode !== 'list')
const loading = ref(true)
const normalize = (s) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
const indexed = computed(() =>
  coins.value.map((c) => normalize([...c.slice(1, 12), ...c.slice(13, 22)].join(' ')))
)
const sortKey = computed(() => order.value.replace(/^-/, ''))
function sortBy(k) {
  order.value = order.value === k ? '-' + k : k
}
const results = computed(() => {
  const rows = matching.value.filter((c) => active.value.every((k) => accepts(k, value(c, k))))
  if (order.value === 'recent') rows.reverse()
  const k = sortKey.value
  if (k in columns) {
    const direction = order.value.startsWith('-') ? -1 : 1
    rows.sort((a, b) => {
      const x = value(a, k),
        y = value(b, k)
      if (!x || !y) return Number(!x) - Number(!y)
      return direction * (['year', 'weight', 'diameter', 'paid', 'quantity'].includes(k)
        && Number.isFinite(Number(x)) && Number.isFinite(Number(y))
        ? Number(x) - Number(y) : collator.compare(label(k, x), label(k, y)))
    })
  }
  return rows
})
watch([query, filters, missing, order], () => (limit.value = 48))
watch(grid, (v) => (localStorage.catalogMode = v ? 'grid' : 'list'))
async function reload() {
  try {
    const { data } = await api.get('/api/coins', {
      params: { f: props.settings.file },
    })
    if (!Array.isArray(data)) throw Error()
    coins.value = data
  } catch {
    notice.value = 'No se pudo actualizar la colección. Recarga la página para volver a entrar.'
  } finally {
    loading.value = false
  }
}
const library = ref(null)
defineExpose({
  toggleStats,
  hasDraft: () => editing.value || library.value?.isOpen(),
})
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
  query.value = ''
  for (const k of active.value) filters[k].clear()
  missing.value = false
}
let requestId = 0
watch(selected, () => requestId++, { flush: 'sync' })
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
function choose(key, name, range) {
  if (range.length && key !== 'purchaseYear') {
    filters.purchaseYear.clear()
    for (const year of range) filters.purchaseYear.set(year, true)
  }
  if (key === 'missing') missing.value = true
  else {
    filters[key].clear()
    filters[key].set(name, true)
  }
  if (extraCount.value) expanded.value = true
  catalogScroll = 0
  toggleStats()
}
</script>
<template>
  <div>
    <CatalogStats v-if="stats" :rows="results" :total="coins.length" :fields="fields"
      :value="value" :label="label" @select="choose" />
    <div v-show="!stats" class="catalog">
    <div class="heading">
      <div>
        <LibraryDialog ref="library" :files="files" :current="settings.file" @merged="reload" />
        <p>{{ coins.length.toLocaleString('es-ES') }} fichas · {{ countries }} países</p>
      </div>
      <v-btn color="primary" prepend-icon="mdi-plus" height="46" variant="flat" @click="edit(null)"
        >Añadir moneda</v-btn
      >
    </div>
    <div class="workspace">
      <aside aria-label="Filtros del catálogo">
        <h2><v-icon icon="mdi-tune-variant" size="19" /> Filtros</h2>
    <div class="tools">
      <v-text-field
        :model-value="query"
        placeholder="Buscar monedas" title="País, año, valor o referencia"
        aria-label="Buscar monedas"
        variant="outlined"
        density="comfortable"
        prepend-inner-icon="mdi-magnify"
        hide-details
        clearable
        @click:clear="query = ''"
        @update:model-value="(v) => (query = v || '')"
      />
      <button v-for="k in ['country', 'status']" :key="k"
        class="facet" :class="{ chosen: filters[k].size }" aria-haspopup="dialog" @click="openFilter(k)">
        {{ fields[k] }}{{ filters[k].size ? ' · ' + filters[k].size : '' }}
        <v-icon icon="mdi-chevron-down" size="18" />
      </button>
      <label class="missing"><input v-model="missing" type="checkbox" /> Sin miniatura</label>
      <button
        class="more"
        :aria-expanded="expanded"
        aria-controls="extra-filters"
        @click="expanded = !expanded"
      >
        <v-icon icon="mdi-tune-variant" size="18" /> Filtros{{ extraCount ? ' · ' + extraCount : '' }}
        <v-icon :icon="expanded ? 'mdi-chevron-up' : 'mdi-chevron-down'" size="18" />
      </button>
    </div>
    <div id="extra-filters" class="extra" :class="{ expanded }">
      <button v-for="k in Object.keys(fields).slice(2)" :key="k"
        class="facet" :class="{ chosen: filters[k].size }" aria-haspopup="dialog" @click="openFilter(k)">
        {{ fields[k] }}{{ filters[k].size ? ' · ' + filters[k].size : '' }}
        <v-icon icon="mdi-chevron-down" size="18" />
      </button>
    </div>
      </aside>
      <div class="results">
    <div v-if="active.length || query || missing" class="applied" role="group" aria-label="Filtros activos">
      <template v-for="k in active" :key="k">
        <button v-for="[v, include] in filters[k]" :key="v" :class="{ excluded: !include }"
          :aria-label="'Quitar ' + (include ? '' : 'exclusión de ') + fields[k] + ': ' + label(k, v)"
          @click="filters[k].delete(v)">
          <span>{{ include ? '' : 'Excluir · ' }}{{ fields[k] }}: {{ label(k, v) }}</span>
          <v-icon icon="mdi-close" size="16" />
        </button>
      </template>
      <v-btn variant="text" size="small" @click="reset">Limpiar</v-btn>
    </div>
    <dialog ref="picker" aria-labelledby="filter-title" @click.self="picker.close()">
      <section>
        <header>
          <h2 id="filter-title">{{ fields[facet] }}</h2>
          <button @click="filters[facet].clear()">Desmarcar todo</button>
        </header>
        <input v-if="options[facet].length > 10" v-model="searchChoice" type="search" autofocus placeholder="Buscar opciones" aria-label="Buscar opciones" />
        <p>Un toque incluye ✓, dos excluyen − y tres quitan el filtro.</p>
        <div class="choices" :key="facet + searchChoice">
          <div v-for="[v, n] in choices" :key="v" class="choice">
            <button :class="{ included: filters[facet].get(v), excluded: filters[facet].get(v) === false }"
              :aria-label="label(facet, v) + (filters[facet].get(v) ? ', incluido' : filters[facet].has(v) ? ', excluido' : ', sin filtro')"
              @click="toggle(v)">
              <span class="mark" aria-hidden="true">{{ filters[facet].get(v) ? '✓' : filters[facet].has(v) ? '−' : '' }}</span>
              <span>{{ label(facet, v) }}</span><small>{{ n }}</small>
            </button>
          </div>
          <p v-if="!choices.length">Sin opciones. Prueba otra búsqueda o quita otros filtros.</p>
        </div>
        <button class="done" @click="picker.close()">Ver resultados ({{ results.length }})</button>
      </section>
    </dialog>
    <div class="bar">
      <strong aria-live="polite">{{ results.length }} resultados</strong>
      <v-spacer />
      <ColumnPicker v-if="!grid && settings.file && route.name !== 'images'" :key="settings.file" :file="settings.file" :columns="columns" @change="visible = $event" />
      <select v-model="order" aria-label="Ordenar">
        <option value="recent">Recientes</option>
        <option value="first">Original</option>
        <template v-for="(title, k) in columns" :key="k">
          <option :value="k">{{ title }} ↑</option>
          <option :value="'-' + k">{{ title }} ↓</option>
        </template>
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
    <div v-if="!grid && results.length" class="table-wrap">
      <table aria-label="Comparar monedas" :style="{ '--table-width': tableWidth + 'px' }">
      <colgroup><col v-for="c in visible" :key="c.key" :style="{ width: c.width + 'px' }" /></colgroup>
      <thead>
        <tr>
          <th
            v-for="{ key: k } in visible"
            :key="k"
            scope="col"
            :aria-sort="sortKey === k ? (order.startsWith('-') ? 'descending' : 'ascending') : undefined"
          >
            <template v-if="k === 'photo'">Foto</template>
            <button v-else @click="sortBy(k)">
              {{ columns[k] }}
              <v-icon
                :icon="
                  sortKey !== k
                    ? 'mdi-unfold-more-horizontal'
                    : order.startsWith('-')
                    ? 'mdi-arrow-down'
                    : 'mdi-arrow-up'
                "
                size="16"
              />
            </button>
          </th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="c in results.slice(0, limit)"
          :key="c[0] + '-' + c[12]"
          :tabindex="visible.some(col => col.key === 'title') ? undefined : 0"
          @keydown.enter.self="selected = c[0]"
          @click="selected = c[0]"
          v-intersect="(visible) => visible && preview(c)"
        >
          <td v-for="{ key: k } in visible" :key="k" :data-field="k" :data-label="columns[k]" :class="{ thumbnail: k === 'photo' }">
            <span v-if="k === 'photo'" class="image">
              <img v-if="images[c[12]]" :src="images[c[12]]" alt="" /><span v-else-if="!c[12]">—</span>
            </span>
            <button v-else-if="k === 'title'" @click.stop="selected = c[0]">{{ value(c, k) || 'Ver ficha' }}</button>
            <span v-else-if="!value(c, k)" class="unknown" aria-label="Sin datos">—</span>
            <span v-else-if="k === 'status'" class="status">{{ label(k, value(c, k)) }}</span>
            <template v-else>{{ label(k, value(c, k)) }}</template>
          </td>
        </tr>
      </tbody>
    </table>
    </div>
    <div v-else class="gallery">
      <button
        v-for="c in results.slice(0, limit)"
        :key="c[0] + '-' + c[12]"
        class="piece"
        @click="selected = c[0]"
        v-intersect="(visible) => visible && preview(c)"
      >
        <span class="image"
          ><img v-if="images[c[12]]" :src="images[c[12]]" alt="" /><span v-else-if="!c[12]"
            ><v-icon icon="mdi-image-off-outline" size="24" /> Sin foto</span
          ></span
        >
        <span class="caption"
          ><strong>{{ c[1] || [c[4], c[5]].join(' ') }}</strong
          ><span>{{ [c[9], label('year', c[6])].filter(Boolean).join(' · ') }}</span></span
        >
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
      </div>
    </div>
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
        <v-card-text class="pa-4"><CoinView :settings="settings" :coin_id="selected" :catalog-row="selectedRow" /></v-card-text>
      </v-card>
    </v-dialog>
    <CoinEditor
      v-if="editing"
      :coin="draft"
      :coins="coins"
      :images="images"
      @preview="preview"
      :statuses="settings.statuses"
      @close="editing = false"
      @saved="saved"
    />
    </div>
    <v-snackbar :model-value="!!notice" @update:model-value="notice = ''">{{ notice }}</v-snackbar>
  </div>
</template>
<style scoped>
.piece {
  background: transparent;
  color: inherit;
  border: none;
  cursor: pointer;
  padding: 0;
  font: inherit;
}
.piece:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
.tools :deep(input::placeholder) {
  opacity: 1;
  color: var(--muted);
}
.tools :deep(.v-field__prepend-inner) {
  margin-right: 8px;
}
.catalog :deep(.v-btn__prepend) {
  margin-right: 7px;
}
.catalog {
  max-width: 1920px;
  margin: auto;
  padding: 24px 3vw 64px;
  color: var(--ink);
}
.heading,
.bar,
.piece,
.image {
  display: flex;
  align-items: center;
}
.heading {
  justify-content: space-between;
  margin-bottom: 18px;
  gap: 8px;
}
h1 {
  font: 700 22px/1.2 system-ui, sans-serif;
  letter-spacing: -0.03em;
}
.heading p,
.caption span,
small {
  color: var(--muted);
  font-size: 14px;
}
.heading p {
  margin-top: 5px;
}
.tools {
  display: grid;
  grid-template-columns: minmax(0, 2fr) 1fr 1fr auto;
  gap: 12px;
}
.more {
  display: none;
}
.extra {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(155px, 1fr));
  gap: 12px;
  margin-top: 10px;
}
.facet, dialog input[type=search] {
  min-width: 0;
  min-height: 46px;
  padding: 0 10px;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--control);
  border-radius: 6px;
  cursor: pointer;
  font-size: 15px;
}
.facet, dialog header, .choice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
}
.facet.chosen { background: var(--tint); border-color: var(--accent); }
dialog {
  margin: auto;
  width: min(460px, 96vw);
  border: 0;
  border-radius: 12px;
  color: var(--ink);
}
dialog::backdrop { background: #02061799; }
dialog section {
  display: flex;
  flex-direction: column;
  gap: 10px;
  max-height: 85dvh;
  padding: 14px;
}
dialog button { cursor: pointer; color: inherit; border: 0; background: transparent; min-height: 44px; border-radius: 6px; padding: 0 8px; font-size: 14px; }
dialog p { color: var(--muted); font-size: 14px; }
.choices { overflow-y: auto; overscroll-behavior: contain; }
.choice { border-top: 1px solid var(--line); }
.choice button {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  min-height: 36px;
  text-align: left;
  background: transparent;
  border: none;
  overflow-wrap: anywhere;
}
.choice .mark {
  flex: 0 0 17px;
  height: 17px;
  line-height: 15px;
  text-align: center;
  font-weight: bold;
  color: white;
  border-radius: 3px;
  border: 1px solid var(--control);
}
.choice small { margin-left: auto; }
.choice .included .mark { background: #165cb0; border-color: #165cb0; }
.choice .excluded .mark { background: #ae3027; border-color: #ae3027; }
.choice .excluded { color: var(--danger); }
.choice button:hover, dialog header button:hover { background: var(--hover); }
@media (pointer: coarse) {
  .choice button { min-height: 44px; }
}
.done { background: var(--accent); color: var(--on-accent); }
.applied button.excluded:not(.v-btn) { background: var(--danger-bg); color: var(--danger); border-color: var(--danger); }
.facet:focus-visible, dialog :focus-visible { outline: 2px solid var(--accent); outline-offset: -3px; }
.done:focus-visible { outline-color: var(--on-accent); }
.applied {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  margin-top: 12px;
}
.applied button:not(.v-btn) {
  display: flex;
  align-items: center;
  gap: 8px;
  max-width: 100%;
  min-height: 40px;
  padding: 6px 12px;
  border: 1px solid var(--control);
  border-radius: 6px;
  background: var(--tint);
  color: var(--accent);
  font-size: 14px;
  cursor: pointer;
  overflow-wrap: anywhere;
}
.applied button:hover {
  background: var(--hover);
}
.table-wrap { overflow-x: auto; }
table {
  table-layout: fixed;
  min-width: var(--table-width);
  width: 100%;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  border-collapse: collapse;
}
th,
td {
  padding: 10px;
  line-height: 1.4;
  text-align: left;
  overflow-wrap: anywhere;
  border-bottom: 1px solid var(--line);
}
th {
  background: var(--subtle);
  color: var(--ink);
}
table button {
  appearance: none;
  border: 0;
  background: transparent;
  cursor: pointer;
  width: 100%;
  min-height: 36px;
  text-align: left;
  font-weight: 600;
  color: var(--accent);
}
th, th button { color: var(--muted); font-size: 13px; font-weight: 600; }
th button:hover, th[aria-sort] button { color: var(--accent); }
th { padding-block: 5px; }
th button { padding: 0; }
.unknown { color: var(--muted); }
.status {
  display: inline-block;
  color: var(--ink);
  background: var(--subtle);
  border: 1px solid var(--line);
  padding: 3px 9px;
  font-size: 13px;
  border-radius: 6px;
}
@media (max-width: 720px) {
  /* Maintain the column order and labels without sideways scrolling on phones. */
  table, tbody { display: block; min-width: 0; }
  colgroup { display: none; }
  thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  thead:focus-within { position: static; clip-path: none; display: block; width: 100%; height: auto; overflow: auto; }
  tbody tr {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px 14px;
    padding: 14px;
    border-bottom: 1px solid var(--line);
  }
  tbody tr:last-child { border: 0; }
  tbody td, tbody td.thumbnail { display: block; border: 0; padding: 0; align-self: center; }
  tbody tr:has(button, .status) td:has(.unknown) { display: none; }
  tbody td:not(.thumbnail, [data-field="title"])::before {
    content: attr(data-label);
    display: block;
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 2px;
  }
  tbody td:only-child { grid-column: 1 / -1; }
  tbody td button { font-size: 16px; }
}
td.thumbnail { padding: 7px 6px 7px 10px; }
td button { color: var(--ink); }
tbody tr:hover button, tbody tr:focus-within button { color: var(--accent); }
tbody tr:last-child td { border-bottom: 0; }
tbody tr {
  cursor: pointer;
}
tbody tr:hover,
tbody tr:focus-within {
  background: var(--hover);
}
table .image {
  width: 100%;
  max-width: 126px;
  border-radius: 6px;
}
.missing {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  font-size: 14px;
  cursor: pointer;
}
.missing input {
  appearance: auto;
  accent-color: var(--accent);
  width: 18px;
  height: 18px;
}
select {
  appearance: auto;
  color: var(--ink);
  background: var(--surface);
  border: 1px solid var(--control);
  padding: 0 10px;
  min-width: 0;
  border-radius: 6px;
  min-height: 44px;
  font-size: 16px;
}
.bar {
  margin: 6px 0;
  gap: 6px;
  font-size: 14px;
  flex-wrap: wrap;
}
.bar select {
  border: 1px solid var(--line);
  background: var(--surface);
  font-size: 14px;
}
.gallery {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(208px, 1fr));
  gap: 16px;
}
.piece {
  width: 100%;
  text-align: left;
  gap: 12px;
  min-width: 0;
}
.gallery .piece {
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid var(--line);
  background: var(--surface);
  color: var(--ink);
  gap: 0;
  flex-direction: column;
  align-items: stretch;
}
.image {
  background: var(--subtle);
  justify-content: center;
  aspect-ratio: 1.85;
  overflow: hidden;
  color: var(--muted);
  font-size: 14px;
}
.image img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  transition: transform 0.2s ease-out;
}
.caption {
  padding: 12px;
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
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .piece:hover img {
    transform: scale(1.05);
  }
}
@media (max-width: 959px) {
  .extra {
    grid-template-columns: repeat(3, minmax(0, 1fr));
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
  .extra {
    display: none;
    margin-top: 8px;
    gap: 8px;
    grid-template-columns: 1fr 1fr;
  }
  .extra.expanded {
    display: grid;
  }
  .more {
    border: 1px solid var(--control);
    border-radius: 6px;
    background: var(--hover);
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    font-size: 14px;
    font-weight: 600;
    color: var(--accent);
  }
  .tools :deep(.v-input) {
    grid-column: 1/-1;
  }
  .bar {
    margin-top: 0;
  }
  .gallery {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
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
    max-width: 92px;
    padding: 0 2px;
  }
}
aside h2 { display: none; }
.gallery .piece:hover { border-color: var(--accent); }
.gallery .image > span { display: grid; justify-items: center; gap: 6px; }
.gallery .caption { border-top: 1px solid var(--line); padding: 14px; }
.caption strong { font-weight: 600; }
.results { min-width: 0; }
.bar strong { font-size: 16px; }
@media (max-width: 720px) {
  .bar { margin-block: 10px; }
  .bar strong { font-size: 13px; }
  .gallery .caption { padding: 10px; }
  .bar select { max-width: 96px; }
  .heading p { font-size: 13px; }
  .heading :deep(.access) { min-height: 38px; }
}
@media (pointer: fine) and (min-width: 960px) {
  aside .tools .facet, aside .extra .facet { min-height: 38px; }
}
.table-wrap { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; }
.tools :deep(.v-field) { background: var(--surface); border-radius: 8px; }
@media (min-width: 960px) {
  .heading > div { display: grid; grid-template-columns: minmax(0, auto) auto; align-items: center; column-gap: 22px; }
  .heading :deep(.access) { grid-column: 2; grid-row: 1 / 3; padding: 0 14px; border: 1px solid var(--line); border-radius: 8px; color: var(--ink); background: var(--surface); }
  .heading :deep(.access:hover) { background: var(--hover); }
  .catalog { padding-inline: clamp(20px, 2.4vw, 46px); }
  .workspace { display: grid; grid-template-columns: clamp(212px, 15vw, 260px) minmax(0, 1fr); gap: 20px; align-items: start; }
  aside {
    position: sticky;
    top: 76px;
    max-height: calc(100dvh - 90px);
    overflow: auto;
    padding: 14px;
    border-radius: 12px;
    background: var(--surface);
    border: 1px solid var(--line);
  }
  aside h2 { display: flex; align-items: center; gap: 8px; font-size: 16px; margin-bottom: 12px; }
  .tools, .extra { grid-template-columns: 1fr; gap: 2px; margin: 0; }
  .tools :deep(.v-input) { margin-bottom: 8px; }
  .tools :deep(input) { font-size: 14px; }
  .facet { min-height: 44px; font-size: 14px; border-color: transparent; padding: 0 8px; }
  .facet:hover { background: var(--hover); }
  .missing { border-bottom: 1px solid var(--line); padding: 0 8px; }
  .bar { margin: 0 0 12px; }
}
@media (max-width: 480px) {
  .caption { padding: 10px; }
  .heading { flex-wrap: wrap; margin-bottom: 14px; }
  .heading > div { min-width: 0; flex: 1 1 130px; }
  .heading .v-btn { padding: 0 9px; }
  .heading p { font-size: 13px; margin-top: 0; }
}
</style>
