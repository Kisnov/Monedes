<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../composables/useService'
const props = defineProps(['form'])
const emit = defineEmits(['apply'])
const panel = ref(null)
let request

let suggested = ''
function clearSuggestion() {
  request?.abort()
  if (suggested && q.value === suggested) q.value = ''
  suggested = ''
  hits.value = []
  detail.value = null
  issues.value = []
  issue.value = null
  chosen.value = []
  message.value = ''
}
function suggest() {
  if (!q.value && !busy.value) {
    const { value, unit, year } = props.form
    suggested = [value, unit, year].filter(Boolean).join(' ').slice(0, 120)
    q.value = suggested
  }
  panel.value.open = true
}
defineExpose({ suggest, clearSuggestion })
const q = ref(''),
  busy = ref(false),
  message = ref(''),
  hits = ref([]),
  detail = ref(null)
const issues = ref([]),
  issue = ref(null),
  chosen = ref([]),
  total = ref(0)
const labels = {
  title: 'Título',
  value: 'Valor facial',
  unit: 'Unidad',
  country: 'Emisor',
  material: 'Material',
  series: 'Serie',
  subjectshort: 'Motivo',
  weight: 'Peso (g)',
  diameter: 'Diámetro (mm)',
  catalognum1: 'Referencia 1',
  catalognum2: 'Referencia 2',
  year: 'Año',
  mintmark: 'Marca de ceca',
}
const fields = computed(() => {
  const values = { ...detail.value?.fields }
  if (
    props.form.catalognum1 &&
    !props.form.catalognum2 &&
    values.catalognum1 &&
    props.form.catalognum1 !== values.catalognum1
  ) {
    values.catalognum2 = values.catalognum1
    delete values.catalognum1
  }
  if (issue.value?.year != null) values.year = issue.value.year
  if (issue.value?.mintmark) values.mintmark = issue.value.mintmark
  return values
})
for (const key of Object.keys(labels)) {
  watch(() => props.form[key], () => {
    chosen.value = chosen.value.filter(k => k !== key)
  })
}
const available = computed(() => chosen.value.filter((k) => Object.hasOwn(fields.value, k)))
async function run(action) {
  if (busy.value) return
  request = new AbortController()
  busy.value = true
  message.value = ''
  try {
    await action()
  } catch (e) {
    if (request.signal.aborted) return
    const reason = e.response?.data?.detail
    message.value =
      reason === 'numista_not_configured'
        ? 'Falta la clave de Numista en el servidor. Puedes consultar el catálogo web.'
        : reason === 'numista_key_rejected'
        ? 'Numista no acepta la clave del servidor.'
        : e.response?.status === 429
        ? 'Se ha alcanzado el límite de consultas de Numista.'
        : 'No se pudo consultar Numista. Prueba de nuevo más tarde.'
  } finally {
    busy.value = false
  }
}
function search() {
  if (!q.value.trim()) return
  run(async () => {
    hits.value = []
    total.value = 0
    detail.value = null
    const { data } = await api.get('/api/numista/search', { params: { q: q.value.trim() }, signal: request.signal })
    hits.value = data.types
    total.value = data.count
    if (!hits.value.length) message.value = 'No se encontraron tipos. Prueba con otro valor o país.'
  })
}
function select(id) {
  run(async () => {
    issue.value = null
    issues.value = []
    chosen.value = []
    detail.value = (await api.get('/api/numista/types/' + id, { signal: request.signal })).data
    chosen.value = Object.keys(fields.value).filter((k) => props.form[k] == null || props.form[k] === '')
  })
}
function loadIssues() {
  run(async () => {
    issues.value = (await api.get('/api/numista/types/' + detail.value.id + '/issues', { signal: request.signal })).data.issues
    if (!issues.value.length) message.value = 'No hay emisiones disponibles para este tipo.'
  })
}
function chooseIssue() {
  chosen.value = chosen.value.filter((k) => !['year', 'mintmark'].includes(k))
  for (const k of ['year', 'mintmark']) if (fields.value[k] != null && !props.form[k]) chosen.value.push(k)
}
function apply() {
  emit('apply', Object.fromEntries(available.value.map((k) => [k, fields.value[k]])))
  detail.value = null
  hits.value = []
  message.value = 'Datos añadidos al borrador. Revisa los cambios antes de guardar.'
}
</script>
<template>
  <details class="picker" ref="panel">
    <summary>Buscar en Numista</summary>
    <p>Al buscar se envía solo el texto a Numista. Las fotos se comparan en tu NAS.</p>
    <div class="line">
      <input
        v-model="q"
        aria-label="Consulta de Numista"
        maxlength="120"
        placeholder="Ej. 5 pesetas 1870"
        @keydown.enter.prevent="search"
        :disabled="busy"
      />
      <v-btn
        type="button"
        color="primary"
        variant="tonal"
        height="44"
        :disabled="!q.trim() || busy"
        @click="search"
        >Buscar</v-btn
      >
    </div>
    <a
      v-if="q.trim()"
      :href="'https://es.numista.com/catalogue/index.php?r=' + encodeURIComponent(q.trim())"
      target="_blank"
      rel="noopener noreferrer"
      >Abrir en Numista ↗</a
    >
    <p role="status">{{ busy ? 'Consultando…' : message }}</p>
    <template v-if="detail">
      <button
        type="button"
        @click="
          detail = null;
          message = ''
        "
        :disabled="busy"
      >
        ← Resultados
      </button>
      <h3>{{ detail.fields.title }} · N# {{ detail.id }}</h3>
      <button v-if="!issues.length" type="button" @click="loadIssues" :disabled="busy">
        Consultar emisiones
      </button>
      <select v-else v-model="issue" aria-label="Emisión" @change="chooseIssue">
        <option :value="null">Sin elegir emisión</option>
        <option v-for="i in issues" :key="i.id" :value="i">
          {{ [i.year, i.mintmark, i.comment].filter(Boolean).join(' · ') || 'Emisión ' + i.id }}
        </option>
      </select>
      <p>Selecciona los campos que quieres incorporar. Los que ya tienen datos se conservan por defecto.</p>
      <label v-for="(value, k) in fields" :key="k">
        <input type="checkbox" v-model="chosen" :value="k" />
        <span
          ><strong>{{ labels[k] }}</strong>
          <span v-if="form[k] != null && form[k] !== ''">{{ form[k] }} → </span>{{ value }}</span
        >
      </label>
      <v-btn color="primary" type="button" :disabled="!available.length || busy" @click="apply"
        >Aplicar selección</v-btn
      >
    </template>
    <template v-else-if="hits.length">
      <p>{{ hits.length }} de {{ total }} tipos. Elige uno para ver la ficha.</p>
      <button
        v-for="hit in hits"
        type="button"
        class="hit"
        :key="hit.id"
        :disabled="busy"
        @click="select(hit.id)"
      >
        <strong>{{ hit.title }}</strong
        ><br />{{
          [hit.country, hit.min_year, hit.max_year !== hit.min_year ? hit.max_year : null, 'N# ' + hit.id]
            .filter(Boolean)
            .join(' · ')
        }}
      </button>
    </template>
  </details>
</template>
<style scoped>
.picker {
  grid-column: 1/-1;
  background: var(--hover);
  color: var(--ink);
  padding: 0 12px;
  border-radius: 10px;
  overflow-wrap: anywhere;
}
.picker[open] {
  padding-bottom: 14px;
}
summary,
button,
a,
label {
  cursor: pointer;
  min-height: 44px;
}
summary {
  font-weight: 600;
  line-height: 44px;
}
p {
  font-size: 14px;
  margin: 6px 0 10px;
}
.line,
label {
  display: flex;
  align-items: center;
  gap: 8px;
}
input:not([type='checkbox']),
select {
  background: var(--surface);
  border: 1px solid var(--control);
  padding: 8px;
  min-height: 44px;
  min-width: 0;
  width: 100%;
  font-size: 16px;
  border-radius: 6px;
}
input[type='checkbox'] {
  flex: none;
  width: 20px;
  height: 20px;
  accent-color: var(--accent);
}
a,
button:not(.v-btn) {
  display: block;
  color: var(--accent);
  text-align: left;
  background: none;
  border: 0;
  text-decoration: underline;
}
a {
  padding-top: 10px;
}
button.hit {
  border-top: 1px solid var(--line);
  padding: 10px 0;
  width: 100%;
  text-decoration: none;
}
</style>
