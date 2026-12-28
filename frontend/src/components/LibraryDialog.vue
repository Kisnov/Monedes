<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../composables/useService'

const props = defineProps(['current', 'files'])
const emit = defineEmits(['merged'])
const modal = ref(null), files = ref([...props.files]), file = ref(null), name = ref('')
defineExpose({ isOpen: () => modal.value?.open })
const busy = ref(''), message = ref(''), review = ref(null), selected = ref(new Set())
const search = ref(''), duplicatesOnly = ref(false), page = ref(0)
const label = f => f === 'collection.db' ? 'Mi colección' : f.slice(0, -3)
const filtered = computed(() => (review.value?.rows || []).filter(r =>
  (!duplicatesOnly.value || r.duplicates.length) &&
  [r.title, r.country, r.year].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
))
watch([search, duplicatesOnly], () => page.value = 0)
function open(f) {
  sessionStorage.setItem('catalogFile', f)
  location.reload()
}
function choose(e) {
  file.value = e.target.files[0]
  name.value = file.value?.name.replace(/\.db$/i, '') || ''
  message.value = ''
}
const errors = {
  collection_exists: 'Ya existe una colección con ese nombre. Elige otro.',
  invalid_name: 'Usa letras, números, espacios o guiones en el nombre.',
  invalid_collection: 'Archivo dañado o incompatible. Usa una copia completa de OpenNumismat.',
  unsupported_version: 'Se necesita una base de OpenNumismat de versión 10.',
  password_protected: 'Solo se admiten copias sin contraseña.',
  storage_unavailable: 'Comprueba el espacio disponible en el NAS.',
  merge_changed: 'Las colecciones han cambiado. Vuelve a revisar la selección.',
  incompatible_schema: 'Las estructuras de estas dos colecciones son incompatibles.',
  missing_reference: 'Faltan datos vinculados a una ficha. No se ha añadido ninguna moneda.',
}
async function run(status, task) {
  if (busy.value) return
  busy.value = status
  message.value = ''
  try {
    await task()
  } catch (e) {
    const code = e.response?.data?.detail
    message.value = errors[code] || 'No se pudo confirmar la operación. Recarga y comprueba la colección antes de repetirla.'
    if (code === 'merge_changed' || !e.response) review.value = null
  } finally {
    busy.value = ''
  }
}
function upload() {
  run('Preparando archivo…', async () => {
    const data = file.value
    const { data: { upload } } = await api.post('/api/library/start', { name: name.value.trim() + '.db', size: data.size })
    for (let offset = 0; offset < data.size;) {
      const part = data.slice(offset, offset + 4 * 1024 ** 2)
      const r = await api.put('/api/library/chunk', part, {
        headers: { 'Content-Type': 'application/octet-stream' }, params: { upload, offset }, timeout: 90000,
      })
      if (r.data.received !== offset + part.size) throw Error()
      offset += part.size
      busy.value = 'Subiendo ' + Math.floor(100 * offset / data.size) + ' %'
    }
    busy.value = 'Comprobando la base de datos…'
    const { data: result } = await api.post('/api/library/finish', { upload }, { timeout: 110000 })
    if (!result.name) throw Error()
    files.value.unshift(result.name)
    file.value = null
    message.value = label(result.name) + ' · ' + result.count + ' fichas. Puedes abrirla o revisar qué añadir.'
  })
}
function preview(source) {
  run('Buscando posibles duplicados…', async () => {
    const { data } = await api.post('/api/merge/preview', { source }, { timeout: 90000 })
    if (!data.revision) throw Error()
    selected.value = new Set()
    duplicatesOnly.value = false
    search.value = ''
    page.value = 0
    review.value = { ...data, source }
  })
}
function merge() {
  const { source, revision } = review.value
  const ids = [...selected.value]
  if (!confirm('¿Añadir ' + ids.length + ' ejemplares de ' + label(source) + ' a ' + label(props.current) + '? Se hará una copia de seguridad.')) return
  run('Guardando copia y añadiendo fichas…', async () => {
    const { data } = await api.post('/api/merge/confirm', { source, revision, ids }, { timeout: 120000 })
    if (data.added !== ids.length) throw Error()
    review.value = null
    message.value = 'Ejemplares añadidos: ' + data.added
    emit('merged')
  })
}
</script>
<template>
  <h1><button aria-haspopup="dialog" title="Colecciones e importar .db" @click="modal.showModal()">
    {{ label(current) }} <v-icon icon="mdi-chevron-down" size="21" />
  </button></h1>
  <button class="access" @click="modal.showModal()">Colecciones · Importar .db</button>
  <dialog ref="modal" aria-labelledby="library-title" @cancel="busy && $event.preventDefault()">
    <header>
      <h2 id="library-title">{{ review ? 'Revisar fichas' : 'Colecciones' }}</h2>
      <button :disabled="!!busy" @click="modal.close()">Cerrar</button>
    </header>
    <p role="status">{{ busy || message }}</p>
    <fieldset :disabled="!!busy">
      <template v-if="!review">
        <p>Abierta · <b>{{ label(current) }}</b></p>
        <div v-for="f in files.filter(f => f !== current)" :key="f" class="row">
          <strong>{{ label(f) }}</strong>
          <button @click="open(f)">Abrir</button>
          <button @click="preview(f)">Revisar para añadir</button>
        </div>
        <h3>Importar colección independiente</h3>
        <p>Elige una copia cerrada de OpenNumismat v10 sin contraseña. Ambos usuarios podrán verla y editarla. No se sobrescribirá ninguna colección.</p>
        <label>Archivo .db<input :key="files.length" type="file" accept=".db" @change="choose" /></label>
        <template v-if="file">
          <label>Nombre de la colección<input v-model="name" maxlength="77" /></label>
          <button class="primary" :disabled="!name.trim() || !file.size" @click="upload">Importar copia</button>
        </template>
      </template>
      <template v-else>
        <p>De <b>{{ label(review.source) }}</b> a <b>{{ label(current) }}</b>. Se añadirán ejemplares, sin sustituir los actuales.</p>
        <button :disabled="duplicatesOnly" @click="selected = new Set(filtered.filter(r => !r.duplicates.length).map(r => r.id))">Seleccionar filtradas sin coincidencias</button>
        <button @click="selected.clear()">Desmarcar todo</button>
        <input v-model="search" type="search" placeholder="Título, país o año" aria-label="Buscar fichas" />
        <label><input v-model="duplicatesOnly" type="checkbox" /> Solo posibles duplicados ({{ review.rows.filter(r => r.duplicates.length).length }})</label>
        <div class="rows" :key="page + search + duplicatesOnly">
          <label v-for="r in filtered.slice(page * 40, page * 40 + 40)" :key="r.id">
            <input v-model="selected" type="checkbox" :value="r.id" />
            <span>{{ [r.title || '#' + r.id, r.country, r.year].filter(Boolean).join(' · ') }}
              <small v-if="r.duplicates.length">Posible duplicado · {{ r.duplicates.map(d => '#' + d.id + ' ' + (d.title || '')).join(', ') }}</small>
            </span>
          </label>
          <p v-if="!filtered.length">No hay fichas que mostrar.</p>
        </div>
        <div v-if="filtered.length > 40" class="row">
          <button :disabled="!page" @click="page--">Anterior</button>
          {{ page + 1 }} / {{ Math.ceil(filtered.length / 40) }}
          <button :disabled="(page + 1) * 40 >= filtered.length" @click="page++">Siguiente</button>
        </div>
        <button @click="review = null; message = ''">Volver</button>
        <button class="primary" :disabled="!selected.size" @click="merge">Añadir ({{ selected.size }})</button>
      </template>
    </fieldset>
  </dialog>
</template>
<style scoped>
h1 { font: 700 clamp(21px, 3vw, 30px)/1.2 system-ui, sans-serif; letter-spacing: -.03em; }
h1 button, .access, dialog button { background: transparent; padding: 0; border: 0; cursor: pointer; }
h1 button, .access { text-align: left; color: var(--ink); overflow-wrap: anywhere; }
.access { min-height: 44px; font-size: 14px; color: var(--accent); font-weight: 600; }
@media (max-width: 370px) { h1 { font-size: 18px; } .access { font-size: 12px; } }
dialog { margin: auto; width: min(94vw, 580px); max-height: 90dvh; border: 0; border-radius: 12px; color: var(--ink); padding: 18px; }
dialog::backdrop { background: #02061799; }
fieldset { min-width: 0; padding: 0; border: none; }
header, .row { display: flex; align-items: center; justify-content: space-between; gap: 6px; flex-wrap: wrap; }
.row, .rows label { border-bottom: 1px solid var(--line); padding: 6px 0; }
dialog button { min-height: 44px; padding: 6px 10px; font-size: 14px; font-weight: 600; color: var(--accent); border-radius: 6px; }
dialog button:hover { background: var(--hover); }
dialog .primary, dialog .primary:hover { background: var(--accent); color: var(--on-accent); }
dialog button:disabled { opacity: .5; }
dialog p, dialog label { margin: 8px 0; font-size: 15px; }
dialog, .row { overflow-wrap: anywhere; }
h3 { margin-top: 20px; }
dialog input:not([type=checkbox]) { width: 100%; min-height: 44px; padding: 10px; border: 1px solid var(--control); border-radius: 6px; margin: 6px 0; }
input[type=checkbox] { accent-color: var(--accent); min-width: 18px; height: 18px; vertical-align: middle; }
.rows { max-height: 34dvh; overflow-y: auto; overscroll-behavior: contain; margin-bottom: 12px; }
.rows label { display: flex; align-items: center; min-height: 44px; gap: 10px; cursor: pointer; }
small { display: block; color: var(--danger); }
</style>
