<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, Checkbox, TextInput } from 'frappe-ui'
import { __ } from '../lib/translate'
import { otherUsers, useMe, allowedPlaces, inPlace, rootPlace, peopleByPlace, DESIGNATIONS, NATIONAL_DESIGNATIONS, toggleIn, colorOf, placeById, placeIcon, isMobile } from '../lib/store'

defineProps<{ error?: string }>()
const draft = defineModel<{ places: string[]; designations: string[] }>({ required: true })

const me = useMe()
const query = ref('')
const root = computed(() => (me.value.place ? placeById(me.value.place) : rootPlace.value))
const isCountry = computed(() => root.value.kind === 'Country')
const allPlaces = computed(() => draft.value.places.length === 1 && draft.value.places[0] === root.value.id)
const toggleAllPlaces = () => (draft.value.places = allPlaces.value ? [] : [root.value.id])

const scope = computed(() => allowedPlaces(me.value).filter((p) => p.id !== root.value.id))
const scopeIds = computed(() => new Set(scope.value.map((p) => p.id)))
const expanded = ref<string[]>([])
const toggleExpand = (id: string) => (expanded.value = toggleIn(expanded.value, id))
const shown = (p) => !scopeIds.value.has(p.parentId) || (expanded.value.includes(p.parentId) && shown(placeById(p.parentId)))
const results = computed(() => {
  const q = query.value.trim().toLowerCase()
  return q ? scope.value.filter((p) => p.name.toLowerCase().includes(q)) : scope.value.filter(shown)
})
const searching = computed(() => !!query.value.trim())
const shownResults = computed(() => (searching.value ? results.value.slice(0, 80) : results.value))
const childCounts = computed(() => {
  const counts = {}
  for (const p of scope.value) counts[p.parentId] = (counts[p.parentId] ?? 0) + 1
  return counts
})
const peopleLabel = (id: string) => {
  const n = peopleByPlace.value[id] ?? 0
  return n === 1 ? __('{0} person', n) : __('{0} people', n)
}
const childLabel = (p) => {
  const n = childCounts.value[p.id]
  if (p.kind === 'State') return n === 1 ? __('{0} district', n) : __('{0} districts', n)
  return n === 1 ? __('{0} block', n) : __('{0} blocks', n)
}
const indent = (kind: string) => (searching.value ? 'pl-4' : ({ Country: 'pl-4', State: 'pl-4', District: 'pl-10', Block: 'pl-16' })[kind])
const covered = (id: string) => draft.value.places.some((a) => a !== id && inPlace(id, a))
const togglePlace = (id: string) =>
  (draft.value.places = draft.value.places.includes(id)
    ? draft.value.places.filter((x) => x !== id)
    : [...draft.value.places.filter((x) => !inPlace(x, id)), id])

watch(
  () => draft.value.places.includes(rootPlace.value?.id),
  (national) => !national && (draft.value.designations = draft.value.designations.filter((d) => !NATIONAL_DESIGNATIONS.value.includes(d))),
)

const inSelected = computed(() => otherUsers.value.filter((u) => draft.value.places.some((p) => inPlace(u.place, p))))
const designations = computed(() =>
  draft.value.places.includes(rootPlace.value?.id)
    ? DESIGNATIONS.value
    : DESIGNATIONS.value.filter((d) => !NATIONAL_DESIGNATIONS.value.includes(d)),
)
const designationCounts = computed(() => {
  const counts = {}
  for (const u of inSelected.value) counts[u.designation] = (counts[u.designation] ?? 0) + 1
  return counts
})
</script>

<template>
  <div class="space-y-8">
    <div>
      <p class="text-base-semibold text-ink-gray-8">{{ __('1. Where') }} <span class="text-ink-red-6" aria-hidden="true">*</span></p>
      <p v-if="!searching && results.some((p) => childCounts[p.id])" class="mt-1 text-p-sm text-ink-gray-6">{{ __('To pick smaller areas, open “districts” or “blocks”.') }}</p>
      <p v-if="error" class="mt-1 text-p-sm text-ink-red-6" role="alert">{{ error }}</p>

      <div class="mt-3 overflow-hidden rounded-5 border border-outline-gray-1">
        <div v-if="scope.length" class="border-b border-outline-gray-1 p-2">
          <TextInput v-model="query" :size="isMobile ? 'lg' : 'sm'" :placeholder="__('Search places…')" :aria-label="__('Search places')">
            <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
            <template v-if="query" #suffix><button type="button" class="-my-2 -mr-2 flex size-9 items-center justify-center rounded-full text-ink-gray-6 hover:text-ink-gray-8 active:opacity-70" :aria-label="__('Clear')" @mousedown.prevent @click="query = ''"><span class="lucide-x size-4" aria-hidden="true" /></button></template>
          </TextInput>
        </div>
        <label v-if="!searching || allPlaces" :class="scope.length && 'border-b'" class="flex cursor-pointer items-center gap-3 border-outline-gray-1 bg-surface-gray-1 py-3 pr-4 pl-4 select-none hover:bg-surface-gray-2 active:bg-surface-gray-3">
          <Checkbox :model-value="allPlaces" @update:model-value="toggleAllPlaces" />
          <span class="inline-flex size-6 shrink-0 items-center justify-center rounded-4" :class="[colorOf(root.color).soft, colorOf(root.color).ink]">
            <span :class="placeIcon(root.kind)" class="size-3.5" aria-hidden="true" />
          </span>
          <div class="min-w-0">
            <div class="truncate text-sm-semibold text-ink-gray-9">{{ isCountry ? root.name : __('All of {0}', root.name) }}</div>
            <div v-if="isCountry" class="truncate text-xs text-ink-gray-6">{{ __('Every state, district and block') }}<span class="md:hidden"> · {{ peopleLabel(root.id) }}</span></div>
            <div v-else class="truncate text-xs text-ink-gray-6 md:hidden">{{ peopleLabel(root.id) }}</div>
          </div>
          <span class="ml-auto text-xs text-ink-gray-6 tabular-nums max-md:hidden md:mr-[7.25rem]">{{ peopleLabel(root.id) }}</span>
        </label>
        <div class="divide-y divide-outline-gray-1 md:max-h-72 md:overflow-y-auto" :class="allPlaces && 'pointer-events-none opacity-50'" :inert="allPlaces">
          <div v-for="p in shownResults" :key="p.id" class="flex items-center gap-1 pr-2 hover:bg-surface-gray-1 active:bg-surface-gray-2" :class="indent(p.kind)">
            <label class="flex min-h-11 min-w-0 flex-1 cursor-pointer items-center gap-3 py-1.5">
              <Checkbox :model-value="covered(p.id) || draft.places.includes(p.id)" :disabled="covered(p.id)" :aria-label="__('Send to {0}', p.name)" @update:model-value="togglePlace(p.id)" />
              <span class="inline-flex size-6 shrink-0 items-center justify-center rounded-4" :class="[colorOf(p.color).soft, colorOf(p.color).ink]">
                <span :class="placeIcon(p.kind)" class="size-3.5" aria-hidden="true" />
              </span>
              <span class="min-w-0">
                <span class="block truncate text-sm text-ink-gray-8">{{ p.name }}</span>
                <span class="block truncate text-xs text-ink-gray-6">{{ __(p.kind) }}{{ p.parent ? ` · ${p.parent}` : '' }}<span class="md:hidden"> · {{ peopleLabel(p.id) }}</span></span>
              </span>
              <span class="ml-auto shrink-0 pr-2 text-xs text-ink-gray-6 tabular-nums max-md:hidden">{{ peopleLabel(p.id) }}</span>
            </label>
            <button
              v-if="childCounts[p.id] && !searching"
              type="button"
              class="group flex min-h-11 shrink-0 items-center justify-end md:w-28"
              :aria-expanded="expanded.includes(p.id)"
              :aria-label="`${childLabel(p)} · ${p.name}`"
              @click="toggleExpand(p.id)"
            >
              <span class="flex h-7 items-center gap-1 rounded-full border border-outline-gray-2 pr-1.5 pl-2.5 text-xs text-ink-gray-7 group-hover:bg-surface-gray-2">
                {{ childLabel(p) }}
                <span class="size-4" :class="expanded.includes(p.id) ? 'lucide-chevron-up' : 'lucide-chevron-down'" aria-hidden="true" />
              </span>
            </button>
            <span v-else-if="!searching" class="shrink-0 md:w-28" aria-hidden="true" />
          </div>
          <p v-if="results.length > shownResults.length" class="px-4 py-3 text-center text-sm text-ink-gray-6">{{ __('Showing {0} of {1}. Type more to narrow it down.', shownResults.length, results.length) }}</p>
          <p v-if="searching && !results.length" class="px-4 py-6 text-center text-sm text-ink-gray-6">{{ __('No place matches “{0}”', query) }}</p>
        </div>
      </div>

      <div v-if="draft.places.length" class="mt-3 flex flex-wrap gap-1.5 max-md:gap-4">
        <Button
          v-for="id in draft.places"
          :key="id"
          size="sm"
          variant="subtle"
          icon-left="lucide-map-pin"
          icon-right="lucide-x"
          :label="`${placeById(id).name} · ${__(placeById(id).kind)}`"
          @click="togglePlace(id)"
        />
      </div>
    </div>

    <div>
      <p class="text-base-semibold text-ink-gray-8">{{ __('2. Designations (optional)') }}</p>
      <p class="mt-1 text-p-sm text-ink-gray-6">{{ draft.places.length ? __('Everyone is included unless you pick some.') : __('Pick a place first.') }}</p>
      <div class="mt-3 grid gap-x-6 gap-y-1 rounded-5 border border-outline-gray-1 p-3 sm:grid-cols-2" :class="!draft.places.length && 'opacity-50'" :inert="!draft.places.length">
        <label class="mb-1 flex cursor-pointer items-center gap-3 rounded-4 bg-surface-gray-1 px-2 py-2 max-md:min-h-11 select-none hover:bg-surface-gray-2 active:bg-surface-gray-3 sm:col-span-2">
          <Checkbox :model-value="!draft.designations.length" :disabled="!draft.places.length" @update:model-value="draft.designations = []" />
          <span class="truncate text-sm-semibold text-ink-gray-9">{{ __('All designations') }}</span>
          <span class="ml-auto text-xs text-ink-gray-6 tabular-nums">{{ draft.places.length ? inSelected.length : '—' }}</span>
        </label>
        <label v-for="d in designations" :key="d" class="flex cursor-pointer items-center gap-3 rounded-4 px-2 py-2 max-md:min-h-11 select-none hover:bg-surface-gray-1 active:bg-surface-gray-2">
          <Checkbox
            :model-value="draft.designations.includes(d)"
            :disabled="!draft.places.length"
            @update:model-value="draft.designations = toggleIn(draft.designations, d)"
          />
          <span class="truncate text-sm text-ink-gray-8">{{ __(d) }}</span>
          <span class="ml-auto text-xs text-ink-gray-6 tabular-nums">{{ draft.places.length ? designationCounts[d] ?? 0 : '—' }}</span>
        </label>
      </div>
    </div>
  </div>
</template>
