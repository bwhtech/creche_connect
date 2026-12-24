<script setup lang="ts">
import { computed, onActivated, onDeactivated, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { Button, Dropdown, PageHeader, TabButtons } from 'frappe-ui'
import FeedList from '../components/FeedList.vue'
import TagFilter from '../components/TagFilter.vue'
import { __ } from '../lib/translate'
import FeedSidebar from '../components/FeedSidebar.vue'
import StatusPage from '../components/StatusPage.vue'
import { state, useMe, canStart, tagById, connectionError, reloadIfUpdated, resync, loadThreads, loadCounts, isMobile, barsHidden, feedTap } from '../lib/store'

const me = useMe()
const route = useRoute()
const router = useRouter()
const loading = computed(() => !state.threadsLoaded)

const filter = computed(() => route.query.filter as string | undefined)
const tag = computed(() => tagById(route.query.tag as string))

const failed = ref(false)
function reload() {
  failed.value = false
  loadThreads().catch(() => (failed.value = !state.threadsLoaded))
}

watch(
  () => route.path === '/' && [filter.value, route.query.tag as string | undefined],
  (key) => {
    if (!key) return
    const [f, t] = key
    if (state.threadsLoaded && f === state.feed.filter && t === state.feed.tag) return
    const filterChanged = f !== state.feed.filter
    state.feed = { filter: f, tag: t }
    state.threadsLoaded = false
    reload()
    if (filterChanged) loadCounts().catch(() => {})
  },
  { immediate: true },
)

const scroller = ref<HTMLElement>()
let scrollTop = 0
onBeforeRouteLeave(() => {
  scrollTop = scroller.value?.scrollTop ?? 0
})
const active = ref(true)
onActivated(() => {
  active.value = true
  if (scroller.value) scroller.value.scrollTop = scrollTop
})
onDeactivated(() => {
  active.value = false
  barsHidden.value = false
})

let lastTop = 0
function toggleBars(e: Event) {
  const top = Math.max((e.currentTarget as HTMLElement).scrollTop, 0)
  if (top && Math.abs(top - lastTop) < 10) return
  barsHidden.value = top > lastTop && top > 100
  lastTop = top
}

const loadingMore = ref(false)
async function more() {
  loadingMore.value = true
  try {
    await loadThreads('more')
  } catch {
    connectionError()
  } finally {
    loadingMore.value = false
  }
}

const pull = ref(0)
const pulling = ref(false)
const refreshing = ref(false)
let startY = 0
function pullStart(e: TouchEvent) {
  pulling.value = !refreshing.value && (e.currentTarget as HTMLElement).scrollTop <= 0
  startY = e.touches[0].clientY
}
function pullMove(e: TouchEvent) {
  if (pulling.value) pull.value = Math.min(Math.max(e.touches[0].clientY - startY, 0) / 2, 80)
}
async function refresh() {
  refreshing.value = true
  await Promise.all([resync(), reloadIfUpdated()]).catch(connectionError)
  refreshing.value = false
}
async function pullEnd() {
  if (!pulling.value) return
  pulling.value = false
  if (pull.value >= 60) await refresh()
  pull.value = 0
}
feedTap.on(() => {
  scroller.value?.scrollTo({ top: 0, behavior: 'smooth' })
  if (!refreshing.value) refresh()
})

const count = (n: number) => (n ? ` ${n}` : '')
const filters = computed(() => [
  { label: __('All'), value: '' },
  { label: `${__('Unread')}${count(state.counts.unread)}`, value: 'unread' },
  { label: `${__('To acknowledge')}${count(state.counts.ack)}`, value: 'ack' },
  { label: __('Mentions'), value: 'mentions' },
  ...(canStart(me.value) ? [{ label: __('My posts'), value: 'mine' }] : []),
])
const setFilter = (f: string) => router.push({ path: '/', query: { ...route.query, filter: f || undefined } })
const setTag = (id?: string) => router.push({ path: '/', query: { ...route.query, tag: id } })
const moreFilters = computed(() => [
  { group: __('Show'), options: filters.value.slice(3).map((f) => ({ label: f.label, onClick: () => setFilter(f.value) })) },
  {
    group: __('Tags'),
    options: state.tags.filter((t) => state.counts.tags[t.id]).map((t) => ({ label: `${t.name}${count(state.counts.tags[t.id])}`, onClick: () => setTag(t.id) })),
  },
].filter((g) => g.options.length))
const applied = computed(() => [
  ...filters.value.slice(3).filter((f) => f.value === filter.value).map((f) => ({ label: f.label, clear: () => setFilter('') })),
  ...(tag.value ? [{ label: tag.value.name, clear: () => setTag() }] : []),
])

const title = computed(
  () => ({ unread: __('Unread'), ack: __('To acknowledge'), mentions: __('Mentions'), mine: __('My posts'), saved: __('Saved') })[filter.value ?? ''] ?? __('Feed'),
)
</script>

<template>
  <div class="flex h-full flex-col">
    <h1 v-if="isMobile" class="sr-only">{{ title }}</h1>
    <PageHeader v-else-if="active">
      <h1 class="truncate text-2xl font-semibold text-ink-gray-9">{{ title }}</h1>
      <Button v-if="canStart(me)" class="ml-auto max-md:hidden" variant="solid" theme="gray" icon-left="lucide-plus" :label="__('New thread')" route="/new" />
    </PageHeader>

    <div class="flex min-h-0 flex-1">
      <div ref="scroller" class="min-w-0 flex-1 overflow-y-auto" @touchstart.passive="pullStart" @touchmove.passive="pullMove" @touchend="pullEnd" @touchcancel="pullEnd" @scroll.passive="toggleBars">
        <div
          v-if="isMobile"
          class="flex items-end justify-center gap-2 overflow-hidden text-sm text-ink-gray-6"
          :class="!pulling && 'transition-[height]'"
          :style="{ height: `${refreshing ? 48 : pull}px` }"
          aria-hidden="true"
        >
          <span
            class="mb-3 size-5 transition-transform"
            :class="refreshing ? 'lucide-loader-circle animate-spin' : ['lucide-arrow-down', pull >= 60 && 'rotate-180']"
          />
          <span class="mb-3 leading-5">{{ refreshing ? __('Refreshing') : pull >= 60 ? __('Release to refresh') : __('Pull to refresh') }}</span>
        </div>
        <div v-if="isMobile" data-testid="feed-top-bar" class="sticky top-0 z-10 bg-surface-base px-3 pb-2 transition-transform duration-200 motion-reduce:transition-none sm:px-6" :class="barsHidden && '-translate-y-full'">
          <div v-if="filter === 'saved'" class="flex h-12 items-center gap-1">
            <Button variant="ghost" icon="lucide-chevron-left" :aria-label="__('Back')" route="/you" />
            <span class="text-lg font-semibold text-ink-gray-9">{{ __('Saved') }}</span>
          </div>
          <template v-else>
            <div class="relative flex h-12 items-center justify-center gap-2">
              <img :src="'/assets/creche_connect/logo-small.png'" alt="" class="size-7 rounded-4" />
              <span class="text-2xl font-semibold text-ink-gray-9">Creche</span>
              <Dropdown :options="moreFilters" align="end">
                <Button :variant="applied.length ? 'subtle' : 'ghost'" size="lg" class="!absolute -right-2" icon="lucide-list-filter" :aria-label="__('More filters')" />
              </Dropdown>
            </div>
            <TabButtons fluid size="md" class="[&_[data-slot=tab-button]>span]:!h-9 [&_[data-slot=tab-button]]:!flex-auto [&_[data-state=inactive]_*]:!text-ink-gray-7" :model-value="filter ?? ''" :options="filters.slice(0, 3)" @update:model-value="setFilter" />
            <div v-if="applied.length" class="mt-3 flex flex-wrap gap-2">
              <Button v-for="f in applied" :key="f.label" size="sm" icon-right="lucide-x" :aria-label="__('Remove filter {0}', f.label)" @click="f.clear">{{ f.label }}</Button>
            </div>
          </template>
        </div>
        <div class="mx-auto max-w-[860px] pb-[calc(5rem+env(safe-area-inset-bottom))] md:px-6 md:pt-8 lg:max-w-[680px]">
          <TagFilter v-if="!isMobile && filter !== 'saved'" class="lg:hidden" />
          <div class="md:mt-8 lg:mt-0">
            <StatusPage v-if="failed" class="py-10" icon="lucide-wifi-off" :title="__('Could not load threads')" :text="__('Check your connection and try again.')">
              <Button :label="__('Try again')" class="mt-2" @click="reload" />
            </StatusPage>
            <FeedList v-else :rows="state.threads" :loading="loading" />
            <Button v-if="state.cursor" class="mt-4 w-full max-md:mx-4 max-md:w-[calc(100%-2rem)]" :label="__('Load more')" :loading="loadingMore" @click="more" />
          </div>
        </div>
      </div>
      <FeedSidebar v-if="!isMobile" class="hidden lg:block" />
    </div>
  </div>
</template>
