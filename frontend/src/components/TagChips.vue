<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { tagById } from '../lib/store'

const props = defineProps<{ tags: string[] }>()
const list = computed(() => props.tags.map(tagById).filter(Boolean))
</script>

<template>
  <div class="flex flex-wrap items-center gap-1.5 max-md:gap-4">
    <RouterLink
      v-for="t in list"
      :key="t.id"
      :to="{ path: '/', query: { tag: t.id } }"
      class="inline-flex h-6 items-center gap-0.5 rounded-full bg-surface-gray-2 px-2.5 text-xs text-ink-gray-7 hover:bg-surface-gray-3"
      @click.stop
    >
      <span class="text-ink-gray-6" aria-hidden="true">#</span>
      {{ t.name }}
    </RouterLink>
  </div>
</template>
