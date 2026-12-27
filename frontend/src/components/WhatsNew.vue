<script setup>
import { onMounted, ref } from 'vue'

const dialog = ref(null)
// Change this ID when publishing new notes, independently of upstream releases.
const edition = 'system-theme'
const storageKey = 'monedes.seenNews'

onMounted(() => {
  try {
    if (localStorage.getItem(storageKey) === edition) return
    localStorage.setItem(storageKey, edition)
  } catch {
    // When storage is unavailable, leave the notes in the toolbar.
    return
  }
  dialog.value.showModal()
})
</script>

<template>
  <v-btn icon="mdi-bullhorn-outline" title="Novedades" aria-label="Novedades"
    aria-haspopup="dialog" @click="dialog.showModal()" />
  <dialog ref="dialog" aria-labelledby="news-title" @click.self="dialog.close()">
    <article>
      <header>
        <h2 id="news-title">Novedades</h2>
        <button aria-label="Cerrar novedades" @click="dialog.close()"><v-icon icon="mdi-close" /></button>
      </header>
      <section>
        <h3>Tema claro y oscuro</h3>
        <p>Monedes sigue el aspecto del dispositivo. En «Tema» puedes elegir Claro, Oscuro o Sistema.</p>
      </section>
      <section>
        <h3>Filtra por lugar</h3>
        <p>Combina lugar de compra, venta y almacenamiento. Un toque incluye, dos excluyen y tres quitan el filtro.</p>
        <div class="legend">
          <span><b>✓</b> Incluir</span><span><b>−</b> Excluir</span>
        </div>
      </section>
      <section>
        <h3>Personaliza la lista</h3>
        <p>En la vista de lista, pulsa «Configurar columnas» para elegir el orden, la visibilidad y el ancho.</p>
      </section>
      <section>
        <h3>Explora tus estadísticas</h3>
        <p>Consulta compras, países y fotos pendientes. Pulsa un gráfico para ver las fichas correspondientes.</p>
      </section>
      <button class="done" @click="dialog.close()">Ver mi colección</button>
    </article>
  </dialog>
</template>

<style scoped>
dialog {
  margin: auto;
  width: min(94vw, 480px);
  max-height: 92dvh;
  border: none;
  padding: 0;
  border-radius: 14px;
  color: var(--ink);
  background: var(--surface);
  overflow-y: auto;
  overscroll-behavior: contain;
}
dialog::backdrop { background: #02061799; }
article { padding: 0 clamp(18px, 5vw, 28px) 22px; }
header, .legend, span { display: flex; align-items: center; }
header { justify-content: space-between; padding: 16px 0 12px; }
h2 { font: 700 22px/1.2 system-ui, sans-serif; letter-spacing: -.03em; }
dialog button { min-height: 44px; min-width: 44px; color: inherit; border: 0; background: transparent; border-radius: 6px; }
section { border-top: 1px solid var(--line); padding: 14px 0; }
h3 { font-size: 16px; }
p { margin-top: 4px; font-size: 15px; line-height: 1.45; color: var(--muted); }
.legend { gap: 20px; margin-top: 10px; font-size: 14px; }
span { gap: 6px; }
b { width: 18px; line-height: 18px; text-align: center; color: white; background: #165cb0; border-radius: 3px; }
span + span b { background: #ae3027; }
dialog .done { width: 100%; margin-top: 6px; background: var(--accent); color: var(--on-accent); font-weight: 600; }
dialog button:hover { background: var(--tint); }
dialog .done:hover { background: var(--accent); filter: brightness(.92); }
dialog button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
@media (max-height: 700px) {
  section { padding: 9px 0; }
  header { padding: 6px 0; }
  p { font-size: 14px; }
}
</style>
