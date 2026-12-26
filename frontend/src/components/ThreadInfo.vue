<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { Avatar, Progress } from 'frappe-ui'
import { userById, placeById, colorOf, placeIcon } from '../lib/store'

const props = defineProps<{ thread: any; reach: number }>()
const geoPlaces = computed(() => (props.thread.geo?.places ?? []).map(placeById).filter(Boolean))
const seenPct = computed(() => (props.reach ? Math.min(100, Math.round((props.thread.seenBy.length / props.reach) * 100)) : 0))
</script>

<template>
  <div class="space-y-8 p-6 max-md:px-4 max-md:pt-2">
    <section>
      <h2 class="text-sm text-ink-gray-6">{{ __('Audience') }}</h2>
      <div class="mt-3 space-y-2">
        <div v-for="p in geoPlaces" :key="p.id" class="flex items-center gap-2.5 py-1">
          <span class="inline-flex size-6 shrink-0 items-center justify-center rounded-4" :class="[colorOf(p.color).soft, colorOf(p.color).ink]">
            <span :class="placeIcon(p.kind)" class="size-3.5" aria-hidden="true" />
          </span>
          <div class="min-w-0">
            <div class="truncate text-sm text-ink-gray-8">{{ p.name }}</div>
            <div class="truncate text-xs text-ink-gray-6">{{ __(p.kind) }}{{ p.parent ? ` · ${p.parent}` : '' }}</div>
          </div>
        </div>
      </div>
      <div class="mt-3 flex justify-between border-t border-outline-gray-1 pt-3 text-sm">
        <span class="text-ink-gray-6">{{ __('People') }}</span>
        <span class="text-ink-gray-9 tabular-nums">{{ reach }}</span>
      </div>
      <div v-if="thread.geo" class="mt-2 flex justify-between gap-4 text-sm" :class="thread.geo.designations.length > 1 && 'md:flex-col md:gap-1 md:[&>*]:text-left'">
        <span class="text-ink-gray-6">{{ __('Designations') }}</span>
        <span class="text-right text-ink-gray-9">{{ thread.geo.designations.length ? thread.geo.designations.map((d) => __(d)).join(', ') : __('All') }}</span>
      </div>
    </section>

    <section>
      <h2 class="text-sm text-ink-gray-6">{{ __('Seen') }}</h2>
      <div class="mt-2 flex items-baseline justify-between">
        <span class="text-xl text-ink-gray-9 tabular-nums">{{ seenPct }}%</span>
        <span class="text-xs text-ink-gray-6 tabular-nums">{{ __('{0} of {1}', thread.seenBy.length, reach) }}</span>
      </div>
      <Progress class="mt-2" :value="seenPct" />
    </section>

    <section v-if="thread.ackRequired">
      <div class="flex items-baseline justify-between">
        <h2 class="text-sm text-ink-gray-6">{{ __('Acknowledged') }}</h2>
        <span class="text-xs text-ink-gray-6 tabular-nums">{{ __('{0} of {1}', thread.acks.length, reach) }}</span>
      </div>
      <ul class="mt-2.5 max-h-52 space-y-1 overflow-y-auto lg:max-h-72">
        <li v-for="uid in thread.acks" :key="uid">
          <RouterLink :to="`/people/${uid}`" class="-mx-2 flex items-center gap-2.5 rounded-4 px-2 py-1 hover:bg-surface-gray-1 active:bg-surface-gray-2 max-md:min-h-11">
            <Avatar :label="userById(uid).name" :image="userById(uid).image" size="sm" />
            <div class="min-w-0">
              <div class="truncate text-sm text-ink-gray-8">{{ userById(uid).name }}</div>
              <div v-if="userById(uid).designation" class="truncate text-xs text-ink-gray-6">{{ __(userById(uid).designation) }}</div>
            </div>
          </RouterLink>
        </li>
      </ul>
    </section>

  </div>
</template>
