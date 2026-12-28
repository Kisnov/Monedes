<script setup>
import {onMounted, onUnmounted, ref, watch} from "vue";
import {useRoute, useRouter} from "vue-router";
import {appTitle} from "@/composables/appTitle.js"
import i18n from '@/i18n'
import StatusItem from "@/components/StatusItem.vue"
import {convertFraction, convertLinksToAnchors, dSys, nSys, formatYear} from "@/utils/formatter";
import {useService} from "@/composables/useService.js";
import InfoRow from "@/components/InfoRow.vue";

const labels = {
  status: 'Estado', region: 'Región', country: 'País', period: 'Periodo', ruler: 'Gobernante',
  type: 'Tipo', series: 'Serie', subjectshort: 'Tema', issuedate: 'Fecha de emisión',
  year: 'Año', mintage: 'Tirada', material: 'Material', mint: 'Ceca', mintmark: 'Marca de ceca',
  grade: 'Conservación', storage: 'Almacenamiento', condition: 'Condición', quantity: 'Cantidad',
  paydate: 'Fecha de compra', payprice: 'Precio de compra', payinfo: 'Datos de compra',
  features: 'Características', note: 'Notas', subject: 'Motivo',
}
function field(key) {
  const name = props.settings.fields[key]
  return props.catalogRow && (!name || name === key) ? labels[key] : name
}

const router = useRouter()
const route = useRoute()
const service = useService();

const obverse_index = service.infoFieldIndex('obverseimg.image');
const reverse_index = service.infoFieldIndex('reverseimg.image');

const props = defineProps({
  catalogRow: Array,
  settings: {
    type: Object,
    required: true,
  },
  coin_id: {
    type: Number,
    required: false,
  },
});

const coinData = ref([])
const coinId = ref(null)

onMounted(async () => {
  if (props.coin_id) {
    watch(
      () => props.coin_id,
      (newId) => {
        handleCoinIdChange(newId);
      },
      { immediate: true }
    );
  }
  else {
    const coin_id = route.params['id'];
    await handleCoinIdChange(coin_id);
  }
})

onUnmounted(async () => {
  const obverse_img = coinData.value[obverse_index];
  if (obverse_img)
    URL.revokeObjectURL(obverse_img);
  const reverse_img = coinData.value[reverse_index];
  if (reverse_img)
    URL.revokeObjectURL(reverse_img);

  appTitle.popTitle()
})

const handleCoinIdChange = async (newId) => {
  coinId.value = newId;
  coinData.value = await service.getDetails(newId);

  const obverse_img = coinData.value[obverse_index];
  if (obverse_img) {
    coinData.value[obverse_index] = URL.createObjectURL(obverse_img);
  }
  const reverse_img = coinData.value[reverse_index];
  if (reverse_img) {
    coinData.value[reverse_index] = URL.createObjectURL(reverse_img);
  }

  appTitle.pushTitle(coinData.value[0], true)
}
</script>

<template>
  <v-container class="pa-1">
    <v-row density="compact">
      <div class="text-headline-small pb-1">{{ coinData[0] }}</div>
    </v-row>
    <v-row density="compact" class="photos">
      <button v-if="coinData[obverse_index]" type="button" aria-label="Ampliar anverso"
              @click="router.push('/images/' + coinId + '?side=obverse')">
        <v-img :src="coinData[obverse_index]" width="100%" max-height="300" />
        <span>Anverso</span>
      </button>
      <button v-if="coinData[reverse_index]" type="button" aria-label="Ampliar reverso"
              @click="router.push('/images/' + coinId + '?side=reverse')">
        <v-img :src="coinData[reverse_index]" width="100%" max-height="300" />
        <span>Reverso</span>
      </button>
    </v-row>
  </v-container>

  <v-container>
    <dl>
      <v-row density="compact">
        <v-col cols="12" md="6">
          <v-row density="compact">
            <InfoRow :title="field('status')">
              <StatusItem :status="coinData[service.infoFieldIndex('status')]" :statuses="settings.statuses" statusPresentation="icon_text" class="font-weight-bold" />
            </InfoRow>
            <template v-if="catalogRow">
              <InfoRow title="Referencia 1" :value="catalogRow[10]" />
              <InfoRow title="Referencia 2" :value="catalogRow[11]" />
              <InfoRow title="Peso (g)" :value="catalogRow[16]" />
              <InfoRow title="Diámetro (mm)" :value="catalogRow[17]" />
            </template>
            <InfoRow
              :title="field('region')"
              :value="coinData[service.infoFieldIndex('region')]"
            />
            <InfoRow
              :title="field('country')"
              :value="coinData[service.infoFieldIndex('country')]"
            />
            <InfoRow
              :title="field('period')"
              :value="coinData[service.infoFieldIndex('period')]"
            />
            <InfoRow
              :title="field('ruler')"
              :value="coinData[service.infoFieldIndex('ruler')]"
            />
            <InfoRow
                v-if="coinData[service.infoFieldIndex('value')] || coinData[service.infoFieldIndex('unit')]"
                :title="i18n.global.t('Denomination')"
            >
              {{ convertFraction(props.settings.convert_fraction, coinData[service.infoFieldIndex('value')]) }}
              {{ coinData[service.infoFieldIndex('unit')] }}
            </InfoRow>
            <InfoRow
              :title="field('type')"
              :value="coinData[service.infoFieldIndex('type')]"
            />
            <InfoRow
              :title="field('series')"
              :value="coinData[service.infoFieldIndex('series')]"
            />
            <InfoRow
              :title="field('subjectshort')"
              :value="coinData[service.infoFieldIndex('subjectshort')]"
            />

            <InfoRow
                v-if="coinData[service.infoFieldIndex('issuedate')]"
                :title="field('issuedate')"
            >
              {{ dSys(coinData[service.infoFieldIndex('issuedate')]) }}
            </InfoRow>
            <InfoRow
                v-else-if="coinData[service.infoFieldIndex('year')]"
                :title="field('year')"
            >
              {{ formatYear(props.settings.enable_bc, coinData[service.infoFieldIndex('year')]) }}
            </InfoRow>

            <InfoRow
              v-if="coinData[service.infoFieldIndex('mintage')]"
              :title="field('mintage')"
              :value="nSys(coinData[service.infoFieldIndex('mintage')])"
            />
            <InfoRow
              :title="field('material')"
              :value="coinData[service.infoFieldIndex('material')]"
            />

            <InfoRow
                v-if="coinData[service.infoFieldIndex('mint')] && coinData[service.infoFieldIndex('mintmark')]"
                :title="field('mint')"
            >
              {{ coinData[service.infoFieldIndex('mint')] }} ({{ coinData[service.infoFieldIndex('mintmark')] }})
            </InfoRow>
            <InfoRow
                v-else-if="coinData[service.infoFieldIndex('mint')]"
                :title="field('mint')"
            >
              {{ coinData[service.infoFieldIndex('mint')] }}
            </InfoRow>
            <InfoRow
                v-else-if="coinData[service.infoFieldIndex('mintmark')]"
                :title="field('mintmark')"
            >
              {{ coinData[service.infoFieldIndex('mintmark')] }}
            </InfoRow>
          </v-row>
        </v-col>

        <v-col cols="12" md="6">
          <v-row density="compact">
            <InfoRow
              :title="field('grade')"
              :value="coinData[service.infoFieldIndex('grade')]"
            />
            <InfoRow
              :title="field('storage')"
              :value="coinData[service.infoFieldIndex('storage')]"
            />
            <InfoRow
              :title="field('condition')"
              :value="coinData[service.infoFieldIndex('condition')]"
            />
            <InfoRow
              :title="field('quantity')"
              :value="coinData[service.infoFieldIndex('quantity')]"
            />
            <InfoRow
              v-if="coinData[service.infoFieldIndex('paydate')]"
              :title="field('paydate')"
              :value="dSys(coinData[service.infoFieldIndex('paydate')])"
            />
            <InfoRow
              v-if="coinData[service.infoFieldIndex('payprice')]"
              :title="field('payprice')"
              :value="nSys(coinData[service.infoFieldIndex('payprice')])"
            />
            <template v-if="coinData[service.infoFieldIndex('payinfo')]">
              <v-col tag="dt" cols="12" sm="3" class="text-medium-emphasis">
                {{ field('payinfo') }}
              </v-col>
              <p v-html="convertLinksToAnchors(coinData[service.infoFieldIndex('payinfo')])"></p>
            </template>
          </v-row>
        </v-col>
      </v-row>
    </dl>
  </v-container>

  <v-container>
    <template v-if="coinData[service.infoFieldIndex('features')]">
      <v-col tag="dt" cols="12" sm="3" class="text-medium-emphasis">
        {{ field('features') }}
      </v-col>
      <p v-html="convertLinksToAnchors(coinData[service.infoFieldIndex('features')])"></p>
    </template>

    <template v-if="coinData[service.infoFieldIndex('note')]">
      <v-col tag="dt" cols="12" sm="3" class="text-medium-emphasis">
        {{ field('note') }}
      </v-col>
      <p v-html="convertLinksToAnchors(coinData[service.infoFieldIndex('note')])"></p>
    </template>

    <template v-if="coinData[service.infoFieldIndex('subject')]">
      <v-col tag="dt" cols="12" sm="3" class="text-medium-emphasis">
        {{ field('subject') }}
      </v-col>
      <p v-html="convertLinksToAnchors(coinData[service.infoFieldIndex('subject')])"></p>
    </template>
  </v-container>
</template>

<style scoped>
.v-row--density-compact {
    --v-col-gap-x: 8px;
    --v-col-gap-y: 0px;
}
.photos button {
  flex: 1 1 0;
  min-width: 0;
  max-width: 50%;
  background: var(--subtle);
  color: var(--muted);
  font-size: 13px;
  border-radius: 10px;
  overflow: hidden;
  cursor: zoom-in;
  border: none;
  padding: 0;
}
.photos button span { display: block; padding: 6px; }
.text-headline-small, dl, p { overflow-wrap: anywhere; }
dl :deep(dt), dl :deep(dd) { padding-block: 9px; border-bottom: 1px solid var(--line); }
dl :deep(dt) { color: var(--muted); font-size: 14px; }
.photos {
  justify-content: center;
  --v-col-gap-x: 12px;
  --v-col-gap-y: 4px;
}
</style>
