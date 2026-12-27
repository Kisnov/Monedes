<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../composables/useService'

const props = defineProps(['form', 'coins', 'statuses', 'images'])
const emit = defineEmits(['preview', 'fill'])
const result = ref(null)
const pending = ref(false)
const warning = ref('')
const retry = ref(0)
const candidates = computed(() =>
  (result.value?.ids || []).map(id => props.coins.find(c => c[0] === id)).filter(Boolean)
)
watch(
  [() => props.form.obverse_photo, () => props.form.reverse_photo, retry],
  async ([front, back], _, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    result.value = null
    warning.value = ''
    pending.value = false
    if (!front || !back) return
    pending.value = true
    try {
      const signal = controller.signal
      for (let attempt = 0; attempt < 75; attempt++) {
        const response = await api.get('/api/identify/ready', { signal })
        if (response.data.ready) break
        if (attempt === 74) throw Error()
        await new Promise(resolve => setTimeout(resolve, 2000))
        if (signal.aborted) return
      }
      const { data } = await api.post('/api/identify', {
        obverse_photo: front, reverse_photo: back,
      }, { timeout: 95000, signal })
      if (controller.signal.aborted) return
      result.value = data
      for (const c of candidates.value) emit('preview', c)
    } catch (e) {
      if (controller.signal.aborted) return
      warning.value = e.response?.status === 422
        ? 'Faltan detalles. Repite las fotos con la moneda centrada y sin reflejos.'
        : 'Comparación pendiente. Conservamos las fotos en este formulario.'
    } finally {
      if (!controller.signal.aborted) pending.value = false
    }
  }, { immediate: true }
)
</script>
<template>
  <section v-if="pending || warning || result" class="comparison" aria-label="Comparación local">
    <div role="status">
      <template v-if="pending">
        <v-progress-linear indeterminate color="primary" class="mb-2" />
        Comparando las dos caras en el NAS… La primera búsqueda puede tardar unos minutos.
      </template>
      <template v-else-if="warning">
        {{ warning }}
        <v-btn variant="text" type="button" @click="retry++">Reintentar</v-btn>
      </template>
      <template v-else-if="result">
        <div v-if="result.denomination">
          <strong>Posible moneda de 1 euro</strong>
          <p>La cara común indica el valor. Comprueba el país y el año en la otra cara.</p>
          <button type="button" @click="emit('fill', { 4: 1, 5: 'Euro' })">Usar valor y preparar búsqueda en Numista</button>
        </div>
        <strong v-if="candidates.length">Posibles coincidencias en tu catálogo ({{ result.count }})</strong>
        <strong v-else>Sin coincidencias claras entre {{ result.compared }} fichas comparables.</strong>
        <p v-if="candidates.length">Confirma el año y la ceca. Puedes añadir otro ejemplar.</p>
        <p v-else>Prueba a buscar en Numista por valor, país y año.</p>
      </template>
    </div>
    <div class="candidate" v-for="c in candidates" :key="c[0]">
      <img v-if="images[c[12]]" :src="images[c[12]]" alt="Fotos de la ficha" />
      <div>
        <strong>{{ c[1] || [c[4], c[5]].join(' ') }}</strong>
        <p>{{ [c[9], c[6], c[7], statuses[c[2]] || c[2]].filter(Boolean).join(' · ') }}</p>
        <button type="button" @click="emit('fill', c)">Completar campos vacíos</button>
      </div>
    </div>
  </section>
</template>
<style scoped>
.comparison {
  grid-column: 1 / -1;
  background: var(--notice-bg);
  color: var(--notice);
  padding: 14px;
  border-radius: 10px;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.candidate {
  display: flex;
  align-items: center;
  gap: 12px;
  border-top: 1px solid var(--line);
  padding-top: 10px;
  margin-top: 10px;
}
img { width: 35%; max-width: 180px; }
button {
  background: transparent;
  border: none;
  padding: 0;
  min-height: 44px;
  cursor: pointer;
  font-weight: 600;
  color: var(--accent);
  text-decoration: underline;
  text-align: left;
}
</style>
