<script setup lang="ts">
import { computed, ref } from 'vue'
import { BottomSheet, Dialog } from 'frappe-ui'
import PeopleList from './PeopleList.vue'
import { isMobile, placeById, placeIcon, rootPlace, userById, DESIGNATIONS, NATIONAL_DESIGNATIONS } from '../lib/store'
import { __, lang } from '../lib/translate'

const props = defineProps<{ geo?: any }>()
const open = ref(false)
const places = computed(() => (props.geo?.places ?? []).map(placeById).filter(Boolean))
const people = computed<string[]>(() => props.geo?.people ?? [])
const names = computed(() => (people.value.length ? people.value.map((id) => userById(id).name) : places.value.map((p) => p.name)))
const short = computed(() => (names.value.length > 1 ? `${names.value[0]} +${names.value.length - 1}` : names.value[0]))
const who = computed(() => {
  const g = props.geo
  const plural = (d: string) => (lang !== 'en' ? __(d) : d === 'Head of operations' ? 'Heads of operations' : `${d}s`)
  const national = g.places.includes(rootPlace.value?.id)
  const all = DESIGNATIONS.value.filter((d) => national || !NATIONAL_DESIGNATIONS.value.includes(d)).every((d) => g.designations.includes(d))
  return g.designations.length && !all ? g.designations.map(plural).join(', ') : __('Everyone')
})
</script>

<template>
  <span v-if="names.length" class="inline-flex shrink-0">
    <button type="button" class="inline-flex items-center gap-1 hover:text-ink-gray-8 active:opacity-70 max-md:-my-3 max-md:py-3" :title="__('Who can see this')" @click="open = true">
      <span :class="people.length ? 'lucide-users' : 'lucide-map-pin'" class="size-3 shrink-0" aria-hidden="true" />{{ short }}
    </button>
    <component :is="isMobile ? BottomSheet : Dialog" v-if="open" v-model:open="open" :title="__('Who can see this')">
      <PeopleList v-if="people.length" :ids="people" class="text-left md:max-h-[60dvh]" :class="isMobile && 'px-4 pb-[max(1.5rem,env(safe-area-inset-bottom))]'" @click="open = false" />
      <div v-else class="space-y-4 text-left" :class="isMobile && 'px-4 pb-[max(1.5rem,env(safe-area-inset-bottom))]'">
        <div>
          <p class="pb-1.5 text-sm text-ink-gray-6">{{ __('Places') }}</p>
          <div v-for="p in places" :key="p.id" class="flex items-start gap-2.5 py-1.5">
            <span :class="placeIcon(p.kind)" class="mt-0.5 size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
            <div class="min-w-0">
              <p class="text-base text-ink-gray-8">{{ p.name }}</p>
              <p v-if="p.parent" class="text-sm text-ink-gray-6">{{ __(p.kind) }} · {{ p.parent }}</p>
            </div>
          </div>
        </div>
        <div>
          <p class="pb-1.5 text-sm text-ink-gray-6">{{ __('Who') }}</p>
          <p class="text-p-base text-ink-gray-8">{{ who }}</p>
        </div>
      </div>
    </component>
  </span>
</template>
