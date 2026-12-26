<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { Skeleton } from 'frappe-ui'
import { __ } from '../lib/translate'
import { state, colorOf, get, userById, when } from '../lib/store'

const route = useRoute()
const router = useRouter()

const active = computed(() => route.query.tag as string | undefined)
const tags = computed(() => [
  { id: undefined, name: __('All posts'), dot: 'bg-surface-gray-5', count: state.counts.total },
  ...state.tags
    .map((t) => ({ id: t.id, name: t.name, dot: colorOf(t.color).dot, count: state.counts.tags[t.id] ?? 0 }))
    .filter((t) => t.count || t.id === active.value),
])
const filled = computed(() => state.counts.ack || tags.value.length > 1)
const setTag = (id?: string) => router.push({ path: '/', query: { ...route.query, tag: id } })

const acks = ref<any[]>([])
const acksLoading = ref(false)
watch(
  () => state.counts.ack,
  async (count, _, onCleanup) => {
    if (!count) {
      acks.value = []
      return
    }
    let current = true
    onCleanup(() => { current = false })
    acksLoading.value = true
    const page: any = await get('creche_connect.api.get_threads', { filter: 'ack', limit: 5 }).catch(() => null)
    if (current) acksLoading.value = false
    if (current && page) acks.value = page.threads
  },
  { immediate: true },
)
</script>

<template>
  <aside v-if="!state.threadsLoaded || filled" class="w-[20rem] shrink-0 divide-y divide-outline-gray-1 overflow-y-auto border-outline-gray-1 px-3 pt-2 pb-10" :class="{ 'border-l': filled }">
    <section v-if="state.counts.ack" class="py-4">
      <div class="mb-2 flex items-center gap-2 px-2">
        <h2 class="text-sm text-ink-gray-6">{{ __('Needs your acknowledgment') }}</h2>
        <span class="text-sm text-ink-gray-6 tabular-nums">{{ state.counts.ack }}</span>
        <RouterLink to="/?filter=ack" class="ml-auto text-sm text-ink-gray-6 hover:text-ink-gray-8">{{ __('See all') }}</RouterLink>
      </div>
      <div v-if="acksLoading && !acks.length" class="space-y-2 px-2 py-1.5">
        <Skeleton v-for="i in Math.min(state.counts.ack, 3)" :key="i" class="h-8 w-full" />
      </div>
      <RouterLink v-for="t in acks" :key="t.id" :to="`/threads/${t.id}`" class="flex gap-2.5 rounded-4 px-2 py-1.5 hover:bg-surface-gray-1 active:bg-surface-gray-2">
        <span class="lucide-badge-check mt-0.5 size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
        <span class="min-w-0">
          <span class="line-clamp-2 text-p-sm text-ink-gray-8">{{ t.title }}</span>
          <span class="block truncate text-xs text-ink-gray-6">{{ userById(t.authorId).name }} · {{ when(t.lastActivity).fromNow() }}</span>
        </span>
      </RouterLink>
    </section>
    <section v-if="tags.length > 1" class="py-4">
      <h2 class="mb-2 px-2 text-sm text-ink-gray-6">{{ __('Tags') }}</h2>
      <button
        v-for="t in tags"
        :key="t.id ?? ''"
        type="button"
        class="flex h-8 w-full items-center gap-2.5 rounded-4 px-2 text-left text-base"
        :class="active === t.id ? 'bg-surface-gray-2 text-ink-gray-9' : 'text-ink-gray-7 hover:bg-surface-gray-1 active:bg-surface-gray-2'"
        :aria-pressed="active === t.id"
        @click="setTag(t.id)"
      >
        <span class="size-2 shrink-0 rounded-full" :class="t.dot" aria-hidden="true" />
        <span class="flex-1 truncate">{{ t.name }}</span>
        <span class="text-sm text-ink-gray-6 tabular-nums">{{ t.count }}</span>
      </button>
    </section>

  </aside>
</template>
