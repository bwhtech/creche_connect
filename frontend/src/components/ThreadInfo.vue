<script setup lang="ts">
import { computed } from 'vue'
import { Avatar, Progress, Tooltip } from 'frappe-ui'
import { userById, placeById, colorOf } from '../lib/store'

const props = defineProps<{ thread: any; reach: number }>()
const geoPlaces = computed(() => (props.thread.geo?.places ?? []).map(placeById).filter(Boolean))
const seenPct = computed(() => (props.reach ? Math.min(100, Math.round((props.thread.seenBy.length / props.reach) * 100)) : 0))
</script>

<template>
  <div class="space-y-8 p-6">
    <section>
      <h2 class="text-sm text-ink-gray-6">{{ __('Audience') }}</h2>
      <div class="mt-3 space-y-2">
        <div v-for="p in geoPlaces" :key="p.id" class="flex items-center gap-2.5 py-1">
          <span class="inline-flex size-6 shrink-0 items-center justify-center rounded-4" :class="[colorOf(p.color).soft, colorOf(p.color).ink]">
            <span class="lucide-map-pin size-3.5" aria-hidden="true" />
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
      <div v-if="thread.geo" class="mt-2 flex justify-between gap-4 text-sm">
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
      <h2 class="text-sm text-ink-gray-6">{{ __('Acknowledged') }}</h2>
      <div class="mt-2.5 flex items-center gap-2">
        <div class="flex -space-x-1.5">
          <Tooltip v-for="uid in thread.acks.slice(0, 6)" :key="uid" :text="userById(uid).name">
            <Avatar :label="userById(uid).name" :image="userById(uid).image" size="sm" class="ring-2 ring-[color:var(--surface-base)]" />
          </Tooltip>
        </div>
        <span class="text-sm text-ink-gray-7 tabular-nums">{{ __('{0} of {1}', thread.acks.length, reach) }}</span>
      </div>
    </section>

  </div>
</template>
