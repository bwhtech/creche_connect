<script setup lang="ts">
defineProps<{ icon: string; title: string; text?: string }>()
</script>

<template>
  <div class="flex h-full flex-1 flex-col items-center justify-center gap-3 px-6 text-center">
    <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-6">
      <span :class="icon" class="block size-6" aria-hidden="true" />
    </div>
    <p class="text-base font-medium text-ink-gray-9">{{ title }}</p>
    <p v-if="text" class="max-w-sm text-p-sm text-ink-gray-6">{{ text }}</p>
    <slot />
  </div>
</template>
