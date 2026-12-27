<script setup>
import { onMounted, ref } from 'vue'

const dialog = ref(null)
// Change this ID when publishing new notes, independently of upstream releases.
const edition = 'filters-library-photos'
const storageKey = 'monedes.seenNews'

onMounted(() => {
  try {
    if (localStorage.getItem(storageKey) === edition) return
  } catch {
    // The toolbar still works when browser storage is disabled.
    return
  }
  dialog.value.showModal()
  try {
    localStorage.setItem(storageKey, edition)
  } catch {
    // Private browsing may prevent saving the edition.
  }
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
        <h3>Combina varios filtros</h3>
        <p>Un toque incluye, dos excluyen y tres quitan el filtro.</p>
        <div class="legend">
          <span><b>✓</b> Incluir</span><span><b>−</b> Excluir</span>
        </div>
      </section>
      <section>
        <h3>Importa otra colección</h3>
        <p>En «Colecciones · Importar .db», abre una copia de OpenNumismat v10 o revisa los duplicados y añade solo las fichas que elijas.</p>
      </section>
      <section>
        <h3>Compara las dos caras</h3>
        <p>Al añadir una moneda, fotografía ambas caras para buscar coincidencias en tu colección. Revisa el año y la ceca.</p>
      </section>
      <button class="done" autofocus @click="dialog.close()">Ver mi colección</button>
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
  color: #183c33;
  background: #fbfaf7;
  overflow-y: auto;
  overscroll-behavior: contain;
  box-shadow: 0 16px 48px #102e2940;
}
dialog::backdrop { background: #102e298c; }
article { padding: 0 clamp(18px, 5vw, 28px) 22px; }
header, .legend, span { display: flex; align-items: center; }
header { justify-content: space-between; padding: 16px 0 12px; }
h2 { font: 26px/1.12 Georgia, serif; }
button { min-height: 44px; min-width: 44px; color: inherit; border: 0; background: transparent; border-radius: 6px; }
section { border-top: 1px solid #d5dfd9; padding: 14px 0; }
h3 { font-size: 16px; }
p { margin-top: 4px; font-size: 15px; line-height: 1.45; color: #425750; }
.legend { gap: 20px; margin-top: 10px; font-size: 14px; }
span { gap: 6px; }
b { width: 18px; line-height: 18px; text-align: center; color: white; background: #165cb0; border-radius: 3px; }
span + span b { background: #ae3027; }
.done { width: 100%; margin-top: 6px; background: #185c4d; color: white; font-weight: 600; }
button:hover { background: #e6f0eb; }
.done:hover { background: #143e37; }
button:focus-visible { outline: 2px solid #165cb0; outline-offset: 2px; }
</style>
