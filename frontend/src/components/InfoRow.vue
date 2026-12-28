<template>
  <template v-if="value || $slots.default">
    <v-col tag="dt" cols="5" class="text-medium-emphasis">
      {{ title }}
    </v-col>

    <v-col tag="dd" cols="7" class="font-weight-medium">
      <slot>{{ value }}</slot>
    </v-col>
  </template>
</template>

<script setup>
defineProps({
  title: {
    type: String,
    required: true
  },
  value: {
    type: [String, Number],
    default: null
  }
})
</script>
