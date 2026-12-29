<template>
  <v-snackbar
    v-model="updatedToast"
    :timeout="-1"
    location="top"
    color="info"
    vertical
  >
    {{ i18n.global.t('New version is available') }}

    <template v-slot:actions>
      <v-btn v-if="!hasDraft?.()" variant="text" @click="reload">{{ i18n.global.t('Update') }}</v-btn>
      <v-btn variant="text" @click="updatedToast = false">{{ i18n.global.t('Close') }}</v-btn>
    </template>
  </v-snackbar>
</template>

<script setup>
import { ref } from 'vue'
import { useRegisterSW } from 'virtual:pwa-register/vue'
import i18n from "@/i18n/index.js";

const props = defineProps({ hasDraft: Function })
const updatedToast = ref(false)

useRegisterSW({
  onNeedReload() {
    updatedToast.value = true
  }
})

function reload() {
  if (props.hasDraft?.()) {
    updatedToast.value = false
    return
  }
  window.location.reload()
}
</script>
