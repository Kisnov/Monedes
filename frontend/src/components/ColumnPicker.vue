<script setup>
import { ref, computed, watch } from 'vue'
const props = defineProps(['columns', 'file'])
const emit = defineEmits(['change'])
const panel = ref(null)
const key = 'monedes.columns.' + props.file
const names = { photo: 'Foto', ...props.columns }
const defaults = ['photo','title','country','year','denomination','mint','series','status']
function layout(saved = []) {
  const keys = [...new Set([...saved.map(c => c.key), ...defaults, ...Object.keys(names)])]
  return keys.filter(k => Object.hasOwn(names, k)).map(k => {
    const item = saved.find(c => c.key === k)
    return {
      key: k,
      visible: item ? !!item.visible : defaults.includes(k),
      width: [96, 144, 216, 300].includes(item?.width) ? item.width :
        ['year','photo'].includes(k) ? 96 : k === 'title' ? 216 : 144,
    }
  })
}
function restore() {
  try {
    const items = layout(JSON.parse(localStorage.getItem(key) || '[]'))
    if (items.some(c => c.visible && c.key !== 'photo')) return items
  } catch { /* Use defaults if preferences cannot be read. */ }
  return layout()
}
const items = ref(restore())
const draft = ref([])
const dragged = ref(null)
const valid = computed(() => draft.value.some(c => c.visible && c.key !== 'photo'))
const transient = ref(false)
watch(items, value => emit('change', value.filter(c => c.visible)), { immediate: true })
function open() {
  draft.value = items.value.map(c => ({ ...c }))
  panel.value.showModal()
}
function move(from, to) {
  if (from === null || from === to) return
  const [item] = draft.value.splice(from, 1)
  draft.value.splice(to, 0, item)
}
function apply() {
  items.value = draft.value
  try {
    localStorage.setItem(key, JSON.stringify(items.value))
    transient.value = false
  } catch { transient.value = true }
  panel.value.close()
}
</script>
<template>
  <v-btn variant="text" icon="mdi-table-cog" aria-label="Configurar columnas" title="Configurar columnas" @click="open" />
  <small v-if="transient" role="status">Cambios solo para esta sesión</small>
  <dialog ref="panel" aria-labelledby="columns-title" @click.self="panel.close()">
    <article>
      <header><h2 id="columns-title">Columnas</h2><button @click="panel.close()">Cancelar</button></header>
      <p>Marca las que quieras ver. Arrastra las filas o usa las flechas para ordenarlas.</p>
      <div class="options">
        <div v-for="(c,i) in draft" :key="c.key" class="option" draggable="true"
          @dragstart="dragged = i" @dragover.prevent @drop.prevent="move(dragged, i)" @dragend="dragged = null">
          <v-icon icon="mdi-drag-vertical" size="18" />
          <label><input v-model="c.visible" type="checkbox" />{{ names[c.key] }}</label>
          <select v-model="c.width" :aria-label="'Ancho de ' + names[c.key]" :disabled="!c.visible">
            <option v-for="n in [96,144,216,300]" :key="n" :value="n">{{ n }} px</option>
          </select>
          <button :disabled="!i" :aria-label="'Subir ' + names[c.key]" @click="move(i,i-1)">↑</button>
          <button :disabled="i === draft.length - 1" :aria-label="'Bajar ' + names[c.key]" @click="move(i,i+1)">↓</button>
        </div>
      </div>
      <p v-if="!valid">Elige al menos una columna de datos.</p>
      <footer><button @click="draft = layout()">Restablecer</button><button class="save" :disabled="!valid" @click="apply">Aplicar</button></footer>
    </article>
  </dialog>
</template>
<style scoped>
dialog { margin: auto; width: min(96vw, 510px); border: none; border-radius: 12px; color: var(--ink); padding: 0; }
dialog::backdrop { background: #02061799; }
article { display: flex; flex-direction: column; padding: 10px 14px; max-height: 90dvh; gap: 8px; }
header, footer, .option, label { display: flex; align-items: center; justify-content: space-between; }
h2 { font: 700 22px/1.2 system-ui, sans-serif; letter-spacing: -.03em; }
.options { overflow-y: auto; overscroll-behavior: contain; }
.option { border-bottom: 1px solid var(--line); cursor: grab; }
label { flex: 1; justify-content: start; gap: 6px; min-height: 46px; cursor: pointer; min-width: 0; overflow-wrap: anywhere; }
input { appearance: auto; width: 16px; height: 16px; flex: none; accent-color: var(--accent); }
select { appearance: auto; min-height: 42px; font-size: 14px; color: inherit; }
dialog button { min-width: 42px; min-height: 44px; padding: 0 6px; color: inherit; font-weight: 600; background: transparent; border: 0; border-radius: 6px; }
.option button { font-size: 19px; }
dialog button:hover { background: var(--hover); }
dialog .save { background: var(--accent); color: var(--on-accent); padding: 0 18px; }
:disabled { opacity: .4; }
@media(max-width: 450px) { .option .v-icon { display: none; } }
</style>
