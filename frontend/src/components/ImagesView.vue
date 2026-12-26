<script setup>
import {onMounted, onUnmounted, ref} from "vue";
import {useRoute} from "vue-router";
import {useService} from "@/composables/useService.js";
import { VueZoomable } from 'vue-zoomable'
import 'vue-zoomable/dist/style.css'

const route = useRoute()
const service = useService();

const images = ref([])
const isOpen = ref(false)
const selectedImage = ref()

onMounted(async () => {
  const coinId = route.params['id']
  images.value = [];

  const photos = await service.getPhotos(coinId);
  const side = route.query.side
  const target = side === 'reverse' ? 1 : side === 'obverse' ? 0 : -1
  photos.forEach((photo, index) => {
    if (photo) {
      const url = URL.createObjectURL(photo)
      images.value.push(url)
      // Failed requests can shift the positions returned by getPhotosRemote.
      if (photos.length === 7 && index === target) openLightbox(url)
    }
  });
})

onUnmounted(async () => {
  images.value.forEach((img) => {
    URL.revokeObjectURL(img);
  });
  images.value = [];
})

const openLightbox = (image) => {
  selectedImage.value = image
  isOpen.value = true
}
</script>

<template>
  <v-container class="pa-0">
    <button v-for="(image, index) in images" :key="image" type="button" class="pa-1 w-100"
            :aria-label="'Ampliar imagen ' + (index + 1)" @click="openLightbox(image)">
      <v-img
        :src="image"
        width="100%"
        class="cursor-pointer"
      />
    </button>

    <v-dialog
      v-model="isOpen"
      fullscreen
      transition="dialog-bottom-transition"
      scrim="black"
      rounded="0"
    >
      <v-card class="bg-black d-flex flex-column justify-center align-center position-relative w-100 h-100 overflow-hidden" rounded="0">

        <v-btn
          icon="mdi-close"
          aria-label="Cerrar ampliación"
          variant="text"
          color="white"
          class="position-absolute top-0 right-0 ma-4"
          style="z-index: 100;"
          @click="isOpen = false"
        ></v-btn>

        <vue-zoomable
          v-if="isOpen"
          class="w-100 h-100 d-flex justify-center align-center"
          :maxZoom="5"
          :minZoom="1"
          :enableControlButton="false"
          zoom-origin="content-center"
        >
          <img
            :src="selectedImage"
            style="max-width: 100%; max-height: 100vh; object-fit: contain;"
            alt="Imagen ampliada"
          />
        </vue-zoomable>

      </v-card>
    </v-dialog>
  </v-container>
</template>

<style scoped>
:deep(.v-img__img) {
  position: relative;
}
</style>
