<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Avatar, Button, Checkbox, TabButtons, TextInput } from 'frappe-ui'
import GeoPicker from './GeoPicker.vue'
import { __ } from '../lib/translate'
import { isMobile, otherUsers, placePath, toggleIn, userById } from '../lib/store'

defineProps<{ error?: string }>()
const draft = defineModel<{ by: string; places: string[]; designations: string[]; people: string[] }>({ required: true })

const MODES = [
  { label: __('By place'), value: 'place' },
  { label: __('By name'), value: 'name' },
]
const MAX_SHOWN = 80
const query = ref('')
const people = computed(() => otherUsers.value.map((u) => ({ ...u, search: `${u.name} ${u.title} ${placePath(u.place)}`.toLowerCase() })))
const results = computed(() => {
  const words = query.value.toLowerCase().split(/\s+/)
  return people.value.filter((u) => words.every((w) => u.search.includes(w)))
})
const toggle = (id: string) => (draft.value.people = toggleIn(draft.value.people, id))

const chips = ref<HTMLElement>()
watch(
  () => draft.value.people.length,
  (now, before) => now > before && nextTick(() => chips.value?.scrollTo({ left: chips.value.scrollWidth, top: chips.value.scrollHeight, behavior: 'smooth' })),
)
</script>

<template>
  <div>
    <TabButtons
      v-model="draft.by"
      size="md"
      :fluid="isMobile"
      :aria-label="__('Who is this for?')"
      class="mb-6 max-md:w-full [&_[data-state=active]]:font-medium [&_[data-state=active]_*]:!text-ink-gray-9 [&_[data-state=inactive]_*]:!text-ink-gray-7"
      :options="MODES"
    />
    <GeoPicker v-if="draft.by === 'place'" v-model="draft" :error="error" />
    <div v-else>
      <p v-if="error" class="text-p-sm text-ink-red-6" role="alert">{{ error }}</p>
      <p v-else class="text-p-sm text-ink-gray-6" aria-live="polite">
        {{ !draft.people.length ? __('No one chosen yet') : draft.people.length === 1 ? __('1 person chosen') : __('{0} people chosen', draft.people.length) }}
      </p>
      <div ref="chips" class="mt-1 flex min-h-9 items-center gap-1.5 max-md:-mx-4 max-md:overflow-x-auto max-md:px-4 max-md:[scrollbar-width:none] md:max-h-28 md:flex-wrap md:overflow-y-auto">
        <Button v-for="id in draft.people" :key="id" class="shrink-0 max-md:!h-9" size="sm" variant="subtle" icon-right="lucide-x" :aria-label="__('Remove {0}', userById(id).name)" @click="toggle(id)">{{ userById(id).name }}</Button>
        <span v-if="!draft.people.length" class="text-p-sm text-ink-gray-6">{{ __('Tick names below, or search.') }}</span>
      </div>
      <div class="mt-3 overflow-clip rounded-5 border border-outline-gray-1">
        <div class="border-b border-outline-gray-1 bg-surface-base p-2 max-md:sticky max-md:top-0 max-md:z-10">
          <TextInput v-model="query" :size="isMobile ? 'lg' : 'sm'" :placeholder="__('Name, designation or place…')" :aria-label="__('Search people')">
            <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
            <template v-if="query" #suffix><button type="button" class="-my-2 -mr-2 flex size-9 items-center justify-center rounded-full text-ink-gray-6 hover:text-ink-gray-8 active:opacity-70" :aria-label="__('Clear')" @mousedown.prevent @click="query = ''"><span class="lucide-x size-4" aria-hidden="true" /></button></template>
          </TextInput>
        </div>
        <div class="divide-y divide-outline-gray-1 md:max-h-80 md:overflow-y-auto">
          <label v-for="u in results.slice(0, MAX_SHOWN)" :key="u.id" class="flex min-h-12 cursor-pointer items-center gap-3 px-4 py-1.5 select-none hover:bg-surface-gray-1 active:bg-surface-gray-2">
            <Checkbox :model-value="draft.people.includes(u.id)" :aria-label="u.name" @update:model-value="toggle(u.id)" />
            <Avatar :label="u.name" :image="u.image" size="lg" />
            <span class="min-w-0">
              <span class="block truncate text-sm text-ink-gray-8">{{ u.name }}</span>
              <span class="block truncate text-xs text-ink-gray-6">{{ u.title }}</span>
            </span>
          </label>
          <p v-if="results.length > MAX_SHOWN" class="px-4 py-3 text-center text-sm text-ink-gray-6">{{ __('Showing {0} of {1}. Type more to narrow it down.', MAX_SHOWN, results.length) }}</p>
          <p v-if="!results.length" class="px-4 py-6 text-center text-sm text-ink-gray-6">{{ query ? __('No one matches “{0}”', query) : __('No other people yet') }}</p>
        </div>
      </div>
    </div>
  </div>
</template>
