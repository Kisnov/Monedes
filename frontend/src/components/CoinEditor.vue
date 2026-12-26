<script setup>
import { computed, ref } from 'vue'
import { api } from '../composables/useService'
import NumistaPicker from './NumistaPicker.vue'
const props = defineProps(['coin', 'statuses', 'coins'])
const emit = defineEmits(['close', 'saved'])
const original = props.coin || { status: 'owned', quantity: 1 }
const form = ref({ ...original })
const busy = ref(false),
  error = ref(''),
  discard = ref(false)
const extra = {
  series: 'Serie',
  type: 'Tipo',
  period: 'Periodo',
  mint: 'Ceca',
  mintmark: 'Marca de ceca',
  subjectshort: 'Motivo',
  material: 'Material',
  grade: 'Conservación',
  catalognum1: 'Referencia 1',
  catalognum2: 'Referencia 2',
  weight: 'Peso (g)',
  diameter: 'Diámetro (mm)',
  storage: 'Ubicación',
  payprice: 'Precio pagado',
  paydate: 'Fecha de compra',
}
const sides = { obverse_photo: 'Anverso', reverse_photo: 'Reverso' }
const labels = {
  ...extra,
  ...sides,
  title: 'Título',
  country: 'País',
  year: 'Año',
  value: 'Valor facial',
  unit: 'Unidad',
  status: 'Estado',
  quantity: 'Cantidad',
  note: 'Notas',
}
function describe(key, value) {
  if (value == null || value === '') return 'Vacío'
  return key === 'status' ? props.statuses[value] || value : value
}
const changes = computed(() =>
  Object.fromEntries(
    Object.entries(form.value)
      .map(([k, v]) => [k, v === '' ? null : v])
      .filter(([k, v]) => (original[k] === '' ? null : original[k] ?? null) !== v)
  )
)
const normalize = (value) => String(value ?? '').trim().toLowerCase()
const matches = computed(() => {
  if (props.coin) return 0
  const { title, country, year, value, unit } = form.value
  const name = normalize(title)
  const details = [country, year, value, unit].map(normalize)
  const complete = details.every(Boolean)
  if (!name && !complete) return 0
  return props.coins.filter(
    (c) =>
      (name && normalize(c[1]) === name) ||
      (complete && [9, 6, 4, 5].every((index, i) => normalize(c[index]) === details[i]))
  ).length
})
function undoPhoto(side) {
  if (side in original) form.value[side] = original[side]
  else delete form.value[side]
}
function close() {
  if (Object.keys(changes.value).length) discard.value = true
  else emit('close')
}
async function photo(e, side) {
  const file = e.target.files[0]
  if (!file) return
  error.value = ''
  busy.value = true
  try {
    const img = await createImageBitmap(file)
    const scale = Math.min(1, 2048 / Math.max(img.width, img.height))
    const canvas = document.createElement('canvas')
    canvas.width = img.width * scale
    canvas.height = img.height * scale
    canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height)
    img.close()
    form.value[side] = canvas.toDataURL('image/jpeg', 0.91)
  } catch {
    error.value = 'No se pudo leer la imagen. Prueba con un JPEG o PNG.'
  } finally {
    busy.value = false
    e.target.value = ''
  }
}
async function save() {
  if (busy.value || !form.value.title?.trim()) return
  error.value = ''
  busy.value = true
  try {
    const options = { timeout: 120000 }
    const result = props.coin
      ? await api.patch(
          '/api/editor/' + original.id,
          { ...changes.value, revision: original.revision },
          options
        )
      : await api.post('/api/editor', { ...changes.value, title: form.value.title.trim() }, options)
    if (!result.data?.id) throw Error()
    emit('saved', result.data)
  } catch (e) {
    error.value =
      {
        409: 'La ficha ha cambiado en otro dispositivo. Conserva tus notas y vuelve a abrirla antes de editar.',
        422: 'Revisa los campos y las fotos. No se ha guardado la ficha.',
        503: 'No se pudo acceder a la colección o crear la copia. Inténtalo más tarde.',
      }[e.response?.status] ||
      'No se ha podido confirmar el guardado. Comprueba la colección antes de repetirlo.'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <v-dialog :model-value="true" persistent max-width="680" :fullscreen="$vuetify.display.xs" scrollable>
    <v-card rounded="lg">
      <v-toolbar color="surface"
        ><v-toolbar-title style="margin-left: 18px">{{
          coin ? 'Editar moneda' : 'Nueva moneda'
        }}</v-toolbar-title
        ><v-btn icon="mdi-close" aria-label="Cerrar" :disabled="busy" @click="close"
      /></v-toolbar>
      <v-card-text style="padding: 16px 20px">
        <form id="coin-form" @submit.prevent="save">
          <fieldset :disabled="busy">
            <NumistaPicker :form="form" @apply="fields => Object.assign(form,fields)" />
            <label class="wide"
              >Título *<input v-model="form.title" required maxlength="512" placeholder="Ej. 2 euros · 2024"
            /></label>
            <p v-if="matches" class="wide">
              Posibles coincidencias por título o por país, año, valor y unidad ({{ matches }}).
              Puedes guardar otro ejemplar.
            </p>
            <label>País<input v-model="form.country" list="paises" /></label>
            <datalist id="paises">
              <option v-for="name in new Set(coins.map((c) => c[9]).filter(Boolean))" :key="name">
                {{ name }}
              </option>
            </datalist>
            <label>Año<input v-model="form.year" type="number" min="-9999" max="9999" /></label>
            <label>Valor facial<input v-model="form.value" /></label>
            <label>Unidad<input v-model="form.unit" /></label>
            <label
              >Estado<select v-model="form.status">
                <option v-for="(label, key) in statuses" :key="key" :value="key">{{ label }}</option>
              </select></label
            >
            <label>Cantidad<input v-model="form.quantity" type="number" min="1" /></label>
            <div v-for="(title, side) in sides" :key="side">
              <label class="photo">
                <img v-if="form[side]" :src="form[side]" :alt="title" /><v-icon
                  v-else
                  icon="mdi-camera-plus-outline"
                />
                {{ title }}<input type="file" accept="image/*" @change="photo($event, side)" />
              </label>
              <v-btn
                v-if="side in changes"
                type="button"
                variant="text"
                :aria-label="'Deshacer cambio de foto del ' + title.toLowerCase()"
                @click="undoPhoto(side)"
              >Deshacer</v-btn>
            </div>
            <small v-if="coin" class="wide">Solo se sustituirán las fotos que selecciones.</small>
            <details class="wide">
              <summary>Catálogo, características y compra</summary>
              <div class="more">
                <label v-for="(title, k) in extra" :key="k"
                  >{{ title
                  }}<input
                    v-model="form[k]"
                    :type="
                      k === 'paydate'
                        ? 'date'
                        : ['payprice', 'weight', 'diameter'].includes(k)
                        ? 'number'
                        : 'text'
                    "
                    step="any"
                /></label>
              </div>
            </details>
            <label class="wide">Notas<textarea v-model="form.note" rows="3" maxlength="32000" /></label>
            <details v-if="Object.keys(changes).length" class="wide review">
              <summary>Revisar cambios ({{ Object.keys(changes).length }})</summary>
              <p v-for="(value, key) in changes" :key="key">
                <strong>{{ labels[key] || key }}</strong> ·
                <span v-if="key in sides">Nueva foto</span>
                <span v-else>{{ describe(key, original[key]) }} → {{ describe(key, value) }}</span>
              </p>
            </details>
          </fieldset>
        </form>
      </v-card-text>
      <v-alert v-if="error" type="error" variant="tonal" role="alert">{{ error }}</v-alert>
      <v-card-actions style="padding: 14px 18px">
        <v-btn :disabled="busy" @click="close">Cancelar</v-btn><v-spacer />
        <v-btn
          color="primary"
          variant="flat"
          height="46"
          type="submit"
          form="coin-form"
          :loading="busy"
          :disabled="!form.title?.trim() || !Object.keys(changes).length"
          >Guardar moneda</v-btn
        >
      </v-card-actions>
    </v-card>
    <v-dialog v-model="discard" max-width="390"
      ><v-card title="¿Descartar cambios?"
        ><v-card-actions
          ><v-btn @click="discard = false">Seguir editando</v-btn
          ><v-btn color="error" @click="emit('close')">Descartar</v-btn></v-card-actions
        ></v-card
      ></v-dialog
    >
  </v-dialog>
</template>
<style scoped>
fieldset,
.more {
  border: 0;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.wide {
  grid-column: 1/-1;
}
label {
  font-size: 14px;
  font-weight: 600;
  min-width: 0;
}
input,
select,
textarea,
.photo {
  display: block;
  color: inherit;
  background: rgb(var(--v-theme-surface));
  border: 1px solid #87968f;
  border-radius: 8px;
  padding: 10px;
  width: 100%;
  font-size: 16px;
  font-weight: 400;
  min-height: 46px;
  margin-top: 5px;
}
.photo {
  position: relative;
  text-align: center;
  cursor: pointer;
  border-style: dashed;
}
.photo input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
  height: 100%;
}
.photo:focus-within {
  outline: 2px solid currentColor;
}
.photo img {
  height: 80px;
  width: 100%;
  object-fit: contain;
}
.review {
  overflow-wrap: anywhere;
}
summary {
  cursor: pointer;
  padding: 12px 0;
  font-weight: 600;
}
</style>
