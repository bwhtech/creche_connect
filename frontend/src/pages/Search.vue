<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useStorage, watchDebounced } from '@vueuse/core'
import { Avatar, Button, MultiSelect, PageHeader, Select, TextInput } from 'frappe-ui'
import StatusPage from '../components/StatusPage.vue'
import { __ } from '../lib/translate'
import { searchThreads, state, useMe, userById, when, isMobile } from '../lib/store'

const route = useRoute()
const router = useRouter()
const list = (v) => (v == null ? [] : [v].flat())
const query = ref((route.query.q as string) ?? '')
const filters = reactive({ tags: list(route.query.tag), authors: list(route.query.author), places: list(route.query.place), days: (route.query.days as string) ?? '' })
const found = ref<any>(null)
let current = ''
const failed = ref(false)
const loading = ref(false)
const typed = computed(() => query.value.trim().length >= 2)
const filtered = computed(() => filters.tags.length || filters.authors.length || filters.places.length || filters.days)
const clearFilters = () => Object.assign(filters, { tags: [], authors: [], places: [], days: '' })
const recent = useStorage<string[]>(`crecheconnect:recent-searches:${useMe().value.id}`, [])

function remember() {
  const q = query.value.trim()
  if (q.length >= 2) recent.value = [q, ...recent.value.filter((r) => r !== q)].slice(0, 8)
}

const tagOptions = computed(() => state.tags.map((t) => ({ label: t.name, value: t.id })))
const authorOptions = computed(() => state.users.map((u) => ({ label: u.name, value: u.id })))
const placeOptions = computed(() => state.places.filter((p) => p.kind !== 'Country').map((p) => ({ label: `${p.name} · ${__(p.kind)}`, value: p.id })))
const dayOptions = [
  { label: __('All time'), value: '' },
  { label: __('Past week'), value: '7' },
  { label: __('Past month'), value: '30' },
  { label: __('Past 3 months'), value: '90' },
  { label: __('Past year'), value: '365' },
]

async function run() {
  const q = query.value.trim()
  const key = JSON.stringify([q, filters])
  current = key
  failed.value = false
  if (route.path === '/search') router.replace({ query: { q: q || undefined, tag: filters.tags, author: filters.authors, place: filters.places, days: filters.days || undefined } })
  if (q.length < 2) return (found.value = null), (loading.value = false)
  loading.value = true
  try {
    const result = await searchThreads({ query: q, ...filters, days: Number(filters.days) || null })
    if (key === current) found.value = result
  } catch {
    if (key === current) (failed.value = true), (found.value = null)
  } finally {
    if (key === current) loading.value = false
  }
}
watch([query, filters], () => {
  current = ''
  if (query.value.trim().length < 2) (found.value = null), (loading.value = false)
  else loading.value = true
}, { deep: true })
watchDebounced([query, filters], run, { debounce: 250, immediate: true, deep: true })
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader class="max-sm:px-4">
      <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('Search') }}</h1>
    </PageHeader>

    <div class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-[860px] px-4 pt-3 pb-20 sm:px-6 md:pt-8">
        <TextInput v-model="query" size="lg" :autofocus="!isMobile" :placeholder="__('Search threads and replies')" :aria-label="__('Search')" aria-describedby="search-hint" @keydown.enter="remember">
          <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
          <template v-if="query" #suffix><button type="button" class="-my-2 -mr-2 flex size-9 items-center justify-center rounded-full text-ink-gray-6 hover:text-ink-gray-8 active:opacity-70" :aria-label="__('Clear')" @mousedown.prevent @click="query = ''"><span class="lucide-x size-4" aria-hidden="true" /></button></template>
        </TextInput>
        <div v-if="typed || filtered" class="mt-3 grid grid-cols-2 gap-2 sm:flex sm:flex-wrap">
          <MultiSelect v-model="filters.tags" :options="tagOptions" variant="outline" :placeholder="__('Tag')" class="w-full sm:w-40" />
          <MultiSelect v-model="filters.authors" :options="authorOptions" variant="outline" :placeholder="__('Author')" class="w-full sm:w-48" />
          <MultiSelect v-model="filters.places" :options="placeOptions" variant="outline" :placeholder="__('Place')" class="w-full sm:w-48" />
          <Select v-model="filters.days" :options="dayOptions" variant="outline" class="w-full sm:w-40" />
        </div>

        <div v-if="typed || filtered" class="mt-3 flex min-h-5 items-center text-sm text-ink-gray-6">
          <p v-if="typed" aria-live="polite">
            <template v-if="loading">{{ __('Searching…') }}</template>
            <template v-else-if="found?.results.length >= 100">{{ __('Showing the first {0} matches. Add words to narrow it down.', found.results.length) }}</template>
            <template v-else-if="found?.results.length">
              {{ found.results.length === 1 ? __('{0} match', found.results.length) : __('{0} matches', found.results.length) }}
            </template>
          </p>
          <button v-if="filtered && (!typed || found?.results.length)" type="button" class="-my-2 -mr-2 ml-auto px-2 py-2 text-ink-gray-7 hover:text-ink-gray-9 active:opacity-70" @click="clearFilters">{{ __('Clear filters') }}</button>
        </div>
        <StatusPage v-if="typed && !loading && failed" class="mt-12" icon="lucide-wifi-off" :title="__('Could not search')" :text="__('Check your connection and try again.')">
          <Button :label="__('Try again')" class="mt-2" @click="run" />
        </StatusPage>
        <StatusPage v-else-if="typed && !loading && found && !found.results.length" class="mt-12" icon="lucide-search-x" :title="__('No matches')" :text="filtered ? __('Try other words, or clear the filters.') : __('Try other words.')">
          <Button v-if="filtered" :label="__('Clear filters')" class="mt-2" @click="clearFilters" />
        </StatusPage>

        <p v-if="(query.trim() || filtered) && !typed" id="search-hint" class="mt-2 text-sm text-ink-gray-6">{{ __('Type at least two letters.') }}</p>
        <StatusPage v-if="!typed && !recent.length" class="mt-16" icon="lucide-search" :title="__('Find a thread or reply')" :text="__('For example, try “attendance register”.')" />
        <div v-if="!typed && recent.length" class="mt-4">
          <div class="flex items-center pb-1 text-sm text-ink-gray-6">
            {{ __('Recent searches') }}
            <button type="button" class="-my-2 -mr-2 ml-auto px-2 py-2 hover:text-ink-gray-8 active:opacity-70" @click="recent = []">{{ __('Clear') }}</button>
          </div>
          <button
            v-for="r in recent"
            :key="r"
            type="button"
            class="-mx-2 flex w-[calc(100%+1rem)] items-center gap-2 rounded-4 px-2 py-2 text-left text-base text-ink-gray-8 hover:bg-surface-gray-1 active:bg-surface-gray-2 max-md:min-h-11"
            @click="query = r"
          >
            <span class="lucide-history size-4 text-ink-gray-6" aria-hidden="true" />
            {{ r }}
          </button>
        </div>

        <div class="mt-4 transition-opacity" :class="loading && 'opacity-50'" :inert="loading">
          <RouterLink
            v-for="r in found?.results ?? []"
            :key="r.id"
            :to="{ path: `/threads/${r.thread}`, query: r.reply ? { reply: r.reply } : {} }"
            class="-mx-2 flex gap-3 rounded-4 px-2 py-3 hover:bg-surface-gray-1 active:bg-surface-gray-2 [&_mark]:bg-surface-blue-2 [&_mark]:text-ink-gray-9"
            @click="remember"
          >
            <Avatar :label="userById(r.authorId).name" :image="userById(r.authorId).image" size="lg" class="mt-0.5" />
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 text-sm text-ink-gray-6">
                <span class="truncate text-ink-gray-7">{{ userById(r.authorId).name }}</span>
                <span class="shrink-0">· {{ r.reply ? __('Reply') : __('Thread') }}</span>
                <span class="ml-auto shrink-0 text-xs">{{ when(r.at * 1000).fromNow() }}</span>
              </div>
              <div class="mt-1 text-base font-medium text-ink-gray-9 [overflow-wrap:anywhere] max-md:line-clamp-2 md:truncate" v-html="r.title" />
              <div class="mt-1 line-clamp-2 text-p-sm text-ink-gray-6 [overflow-wrap:anywhere]" v-html="r.snippet" />
            </div>
          </RouterLink>
        </div>
      </div>
    </div>
  </div>
</template>
