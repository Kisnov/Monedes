<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps(['rows', 'total', 'fields', 'value', 'label'])
const emit = defineEmits(['select', 'close'])
const tabs = ['Resumen', 'Distribución', 'Compras']
const tab = ref('Resumen'), group = ref('country'), search = ref(''), limit = ref(12)
const unit = ref('Fichas'), from = ref(''), to = ref('')
const number = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2, useGrouping: true })
const fmt = n => number.format(n)
const percent = (n, total) => total ? fmt(n * 100 / total) + ' %' : '—'
const palette = ['var(--accent)', 'var(--chart)', '#e9a23a', 'var(--purple)', '#e95c69', '#9caebf']
const quantity = c => {
  const n = Number(c[23])
  return String(c[23] ?? '').trim() && Number.isSafeInteger(n) && n >= 0 ? n : 1
}
const owned = c => ['owned', 'duplicate', 'replacement', 'sale'].includes(c[2])
const weight = c => unit.value === 'Fichas' ? 1 : quantity(c)
const sum = (rows, measure) => rows.reduce((n, c) => n + measure(c), 0)
const years = computed(() => [...new Set(props.rows.map(c => props.value(c, 'purchaseYear')).filter(Boolean))].sort())
const rows = computed(() => !from.value && !to.value ? props.rows : props.rows.filter(c => {
  const y = props.value(c, 'purchaseYear')
  return y && (!from.value || y >= from.value) && (!to.value || y <= to.value)
}))
const total = computed(() => sum(rows.value, weight))
const inHand = computed(() => rows.value.filter(owned))
const photoRows = computed(() => rows.value.filter(c => c[27] && c[28]))
const missing = computed(() => rows.value.filter(c => !c[12]).length)
const known = computed(() => rows.value.filter(c => props.value(c, 'purchaseYear')))
const paid = c => String(c[25] ?? '').trim() !== '' && Number.isFinite(Number(c[25]))
const paidRows = computed(() => rows.value.filter(paid))
const amount = computed(() => sum(paidRows.value, c => Number(c[25])))
const countries = computed(() => new Set(rows.value.map(c => props.value(c, 'country')).filter(Boolean)).size)
const metrics = computed(() => [
  ['Fichas', fmt(rows.value.length), 'de ' + fmt(props.total) + ' en el catálogo', 'mdi-cards-outline'],
  ['Ejemplares en mano', fmt(sum(inHand.value, quantity)), fmt(inHand.value.length) + ' fichas en posesión', 'mdi-circle-multiple-outline'],
  ['Países', fmt(countries.value), 'con origen registrado', 'mdi-earth'],
  ['Ambas caras', percent(photoRows.value.length, rows.value.length), fmt(photoRows.value.length) + ' fichas con dos fotos', 'mdi-camera-outline'],
])
function distribution(key) {
  const groups = new Map()
  for (const c of rows.value) {
    const name = props.value(c, key)
    groups.set(name, (groups.get(name) || 0) + weight(c))
  }
  return [...groups].sort((a,b) => b[1] - a[1])
}
const statuses = computed(() => distribution('status'))
const ring = computed(() => {
  let offset = 0
  return statuses.value.map(([name, count], i) => {
    const part = total.value ? count / total.value * 100 : 0
    const segment = { name, count, part, offset, color: palette[i % palette.length] }
    offset += part
    return segment
  })
})
const title = (k, name) => name ? props.label(k, name) : 'Sin datos'
const groups = computed(() => distribution(group.value))
const visible = computed(() => groups.value.filter(([name]) =>
  title(group.value, name).toLocaleLowerCase('es').includes(search.value.trim().toLocaleLowerCase('es'))
))
const purchases = computed(() => {
  const data = new Map()
  for (const c of known.value) {
    const year = props.value(c, 'purchaseYear')
    if (!data.has(year)) data.set(year, { year, count: 0, amount: 0, priced: 0 })
    const row = data.get(year)
    row.count += weight(c)
    if (paid(c)) { row.amount += Number(c[25]); row.priced++ }
  }
  return [...data.values()].sort((a,b) => a.year.localeCompare(b.year))
})
const peak = computed(() => Math.max(1, ...purchases.value.map(r => r.count)))
watch([group, tab], () => { search.value = ''; limit.value = 12 })
watch(search, () => limit.value = 12)
function choose(key, name) {
  const range = from.value || to.value ? years.value.filter(y => (!from.value || y >= from.value) && (!to.value || y <= to.value)) : []
  emit('select', key, name, range)
}
</script>
<template>
  <div class="dashboard">
    <div class="inner">
      <header>
        <div><h2>Estadísticas</h2><p>{{ fmt(props.rows.length) }} fichas en la selección del catálogo</p></div>
        <button class="close" aria-label="Volver al catálogo" @click="emit('close')"><v-icon icon="mdi-close" /></button>
      </header>
      <nav aria-label="Estadísticas">
        <button v-for="name in tabs" :key="name" :aria-pressed="tab === name" @click="tab = name">{{ name }}</button>
      </nav>
      <div class="controls">
        <label>Compra desde<select v-model="from"><option value="">Inicio</option>
          <option v-for="y in years" :key="y" :disabled="!!to && y > to">{{ y }}</option>
        </select></label>
        <label>Hasta<select v-model="to"><option value="">Final</option>
          <option v-for="y in years" :key="y" :disabled="!!from && y < from">{{ y }}</option>
        </select></label>
        <button v-if="from || to" @click="from = to = ''">Quitar fechas</button>
        <label>Gráficos por<select v-model="unit"><option>Fichas</option><option>Ejemplares</option></select></label>
      </div>
      <p v-if="!rows.length" class="empty">No hay fichas en esta selección. Amplía las fechas o cambia los filtros del catálogo.</p>
      <template v-else>
        <div class="metrics">
          <section v-for="[name, n, detail, icon] in metrics" :key="name">
            <v-icon :icon="icon" size="21" /><h3>{{ name }}</h3><strong>{{ n }}</strong><p>{{ detail }}</p>
          </section>
        </div>
        <div class="panels">
          <section v-if="tab !== 'Distribución'" class="trend">
            <div class="top">
              <h3>Compras por año</h3>
              <button v-if="tab === 'Resumen'" @click="tab = 'Compras'">Ver detalle ↗</button>
            </div>
            <p>{{ unit }} por fecha de compra · {{ fmt(rows.length - known.length) }} fichas sin fecha válida</p>
            <div v-if="purchases.length" class="bars">
              <button v-for="r in purchases" :key="r.year" :title="r.year + ' · ' + fmt(r.count)"
                @click="choose('purchaseYear', r.year)">
                <strong>{{ fmt(r.count) }}</strong>
                <i :style="{ height: (r.count / peak * 65) + '%' }"></i>
                {{ r.year }}
              </button>
            </div>
            <p v-else class="empty">Añade una fecha de compra a tus fichas para ver la evolución.</p>
          </section>
          <section v-if="tab === 'Resumen'">
            <h3>Estado de la colección</h3>
            <div class="mix">
              <div class="ring">
                <svg viewBox="0 0 100 100" aria-hidden="true">
                  <circle v-for="s in ring" :key="s.name" cx="50" cy="50" r="42" pathLength="100"
                    :stroke="s.color" :stroke-dasharray="s.part + ' 100'" :stroke-dashoffset="-s.offset"
                    @click="choose('status', s.name)" />
                </svg>
                <div><strong>{{ fmt(total) }}</strong>{{ unit }}</div>
              </div>
              <div class="legend">
                <button v-for="s in ring" :key="s.name" @click="choose('status', s.name)">
                  <i :style="{ background: s.color }"></i>{{ title('status', s.name) }} <b>{{ fmt(s.count) }}</b>
                </button>
              </div>
            </div>
          </section>
          <section v-if="tab !== 'Compras'" :class="{ wide: tab === 'Distribución' }">
            <div class="top"><h3>Distribución</h3>
              <select v-model="group" aria-label="Agrupar por">
                <option v-for="(name, key) in fields" :key="key" :value="key">{{ name }}</option>
              </select>
            </div>
            <p>{{ groups.length }} grupos · Pulsa una fila para ver sus fichas.</p>
            <input v-if="tab === 'Distribución'" v-model="search" type="search" placeholder="Buscar grupo" aria-label="Buscar grupo" />
            <button class="rank" v-for="[name,n] in visible.slice(0, tab === 'Resumen' ? 5 : limit)" :key="name"
              @click="choose(group, name)">
              <span>{{ title(group, name) }}</span>
              <span class="meter"><i :style="{ width: n / Math.max(1, groups[0][1]) * 100 + '%' }"></i></span>
              <b>{{ fmt(n) }}</b><small>{{ percent(n, total) }}</small>
            </button>
            <p v-if="!visible.length">No hay grupos que coincidan.</p>
            <button v-if="tab === 'Resumen'" @click="tab = 'Distribución'">Explorar todos los grupos →</button>
            <button v-else-if="visible.length > limit" @click="limit += 30">Ver más · {{ visible.length - limit }} pendientes</button>
          </section>
          <section v-if="tab === 'Resumen'">
            <h3>Archivo fotográfico</h3>
            <p>Fichas con imágenes de anverso y reverso</p>
            <div class="coverage"><strong>{{ fmt(photoRows.length) }}</strong> de {{ fmt(rows.length) }}</div>
            <div class="meter"><i :style="{ width: photoRows.length / rows.length * 100 + '%' }"></i></div>
            <button class="line" v-for="[name, n] in distribution('photos')" :key="name" @click="choose('photos', name)">
              {{ name }}<b>{{ fmt(n) }} {{ unit.toLowerCase() }}</b>
            </button>
            <button class="line" :disabled="!missing" @click="choose('missing')">Sin miniatura<b>{{ fmt(missing) }} fichas</b></button>
          </section>
          <section v-if="tab === 'Compras'">
            <h3>Importes registrados</h3>
            <p>Suma de «Total pagado» en todos los estados seleccionados, sin conversión de divisas.</p>
            <div class="coverage"><strong>{{ paidRows.length ? fmt(amount) : '—' }}</strong> en {{ fmt(paidRows.length) }} fichas</div>
            <div class="line">Media por ficha con importe<b>{{ paidRows.length ? fmt(amount / paidRows.length) : '—' }}</b></div>
            <div class="line">Primera fecha registrada<b>{{ known.length ? known.map(c => c[24].trim()).sort()[0] : '—' }}</b></div>
            <div class="line">Sin importe<b>{{ rows.length - paidRows.length }}</b></div>
          </section>
          <section v-if="tab === 'Compras' && purchases.length" class="wide">
            <h3>Detalle anual</h3>
            <div class="year"><span>Año</span><span>{{ unit }}</span><span>Total pagado</span></div>
            <button class="year" v-for="r in purchases" :key="r.year" @click="choose('purchaseYear', r.year)">
              <b>{{ r.year }}</b><span>{{ fmt(r.count) }}</span><span>{{ r.priced ? fmt(r.amount) : '—' }}</span>
            </button>
          </section>
        </div>
        <p class="foot">En mano incluye las fichas en colección, duplicadas, a la venta y para reemplazar. Una cantidad vacía o no válida cuenta como un ejemplar.</p>
      </template>
    </div>
  </div>
</template>
<style scoped>
.dashboard {
  background: var(--canvas);
  color: var(--ink);
  overflow-y: auto;
  height: 100dvh;
  font: 15px/1.45 system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}
.inner { max-width: 1340px; margin: auto; padding: 26px 4vw 50px; }
header, nav, .controls, .top, .line, .mix, .legend button, .bars { display: flex; align-items: center; gap: 12px; }
header, .top, .line { justify-content: space-between; }
header { position: sticky; top: 0; background: var(--canvas); z-index: 1; padding: 10px 0; }
h2 { font-size: 28px; letter-spacing: -.03em; }
h3 { font-weight: 600; font-size: 17px; }
p, small, .coverage { color: var(--muted); font-size: 14px; }
button, select, input { font: inherit; border: 0; color: var(--accent); background: transparent; min-height: 44px; cursor: pointer; }
button:hover { background: var(--hover); }
button:focus-visible, select:focus-visible, input:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
button:disabled { color: var(--muted); cursor: default; }
.close { width: 44px; border-radius: 8px; background: var(--subtle); color: var(--ink); }
nav { border-bottom: 1px solid var(--line); gap: 22px; }
nav button { color: var(--muted); border-bottom: 3px solid transparent; font-weight: 600; }
nav [aria-pressed=true] { border-color: var(--accent); color: var(--accent); }
.controls { margin: 18px 0; flex-wrap: wrap; align-items: end; }
.controls label { color: var(--muted); font-size: 13px; }
.controls label:last-child { margin-left: auto; }
select, input { display: block; appearance: auto; margin-top: 3px; border: 1px solid var(--control); border-radius: 7px; color: var(--ink); background: var(--surface); padding: 0 10px; font-size: 16px; }
input { width: 100%; margin: 16px 0; cursor: text; }
.metrics, .panels { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 16px; }
.panels { margin-top: 16px; grid-template-columns: minmax(0,1.3fr) minmax(0,1fr); }
section { padding: 20px; background: var(--surface); border: 1px solid var(--line); border-radius: 12px; min-width: 0; }
.metrics h3 { font-size: 15px; color: var(--ink); }
.metrics .v-icon { float: right; color: var(--accent); }
.metrics section:nth-child(2) .v-icon { color: var(--chart); }
.metrics section:nth-child(3) .v-icon { color: var(--notice); }
.metrics section:nth-child(4) .v-icon { color: var(--purple); }
.metrics strong, .coverage strong { display: block; font-size: 30px; letter-spacing: -.025em; color: var(--ink); margin: 5px 0; }
.coverage { margin: 14px 0; }
.coverage strong { display: inline; }
.wide { grid-column: 1/-1; }
.empty { padding: 40px 0; }
.bars { height: 208px; margin-top: 15px; overflow-x: auto; gap: 4px; background: repeating-linear-gradient(to top,transparent 0 39px,var(--line) 39px 40px); }
.bars button { height: 100%; flex: 1 0 46px; display: flex; flex-direction: column; align-items: center; justify-content: end; gap: 4px; font-size: 12px; color: var(--ink); }
.bars i { width: 68%; max-width: 44px; border-radius: 4px 4px 0 0; background: var(--chart); min-height: 2px; }
.bars button:hover i { background: var(--accent); }
.mix { flex-wrap: wrap; justify-content: space-around; margin-top: 20px; }
.ring { width: clamp(134px, 13vw, 190px); position: relative; }
svg { width: 100%; display: block; transform: rotate(-90deg); }
circle { fill: none; stroke-width: 12; cursor: pointer; }
circle:hover { stroke-width: 15; }
.ring div { position: absolute; inset: 0; display: grid; align-content: center; text-align: center; font-size: 13px; pointer-events: none; }
.ring strong { font-size: 23px; }
.legend { flex: 1; min-width: 165px; }
.legend button, .line { width: 100%; color: var(--ink); border-bottom: 1px solid var(--line); min-height: 44px; font-size: 14px; text-align: left; }
.legend i { width: 10px; height: 10px; flex: none; border-radius: 50%; }
.legend b { margin-left: auto; }
.rank, .year { display: grid; grid-template-columns: 31% 1fr auto 76px; gap: 10px; align-items: center; width: 100%; text-align: right; color: var(--ink); }
.rank span:first-child, .year :first-child { text-align: left; overflow-wrap: anywhere; }
.year { grid-template-columns: 1fr 1fr 1.25fr; padding: 9px 0; border-bottom: 1px solid var(--line); }
.meter { display: block; background: var(--subtle); height: 9px; border-radius: 4px; overflow: hidden; }
.meter i { display: block; background: var(--accent); height: 100%; border-radius: inherit; }
.foot { margin-top: 16px; }
@media(max-width: 960px) {
  .metrics { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .panels { grid-template-columns: minmax(0,1fr); }
}
@media(max-width: 600px) {
  .inner { padding: 4px 12px 30px; }
  nav { gap: 14px; font-size: 14px; }
  section { padding: 13px; }
  h2 { font-size: 23px; }
  .controls, .metrics, .panels { gap: 8px; }
  .controls label { font-size: 12px; }
  .controls select { padding: 0 5px; font-size: 14px; }
  .metrics .v-icon { display: none; }
  .metrics strong { font-size: 24px; }
  .metrics h3, .metrics p { font-size: 13px; }
  .rank { grid-template-columns: 33% 1fr auto 62px; font-size: 13px; gap: 5px; }
  small { font-size: 12px; }
  .top { flex-wrap: wrap; gap: 4px; }
  .top select { max-width: 100%; }
}
</style>
