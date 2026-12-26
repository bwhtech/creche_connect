<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { Avatar } from 'frappe-ui'
import { userById } from '../lib/store'

withDefaults(defineProps<{ ids: string[]; detail?: 'title' | 'designation' }>(), { detail: 'title' })
</script>

<template>
  <ul class="space-y-1 overflow-y-auto">
    <li v-for="uid in ids" :key="uid">
      <RouterLink :to="`/people/${uid}`" class="-mx-2 flex items-center gap-2.5 rounded-4 px-2 py-1 hover:bg-surface-gray-1 active:bg-surface-gray-2 max-md:min-h-11">
        <Avatar :label="userById(uid).name" :image="userById(uid).image" size="sm" />
        <div class="min-w-0">
          <div class="truncate text-sm text-ink-gray-8">{{ userById(uid).name }}</div>
          <div v-if="userById(uid)[detail]" class="truncate text-xs text-ink-gray-6">{{ __(userById(uid)[detail]) }}</div>
        </div>
      </RouterLink>
    </li>
  </ul>
</template>
