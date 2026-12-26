<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Avatar, Breadcrumbs, Button, PageHeader, PageHeaderBackButton, PageHeaderMobile } from 'frappe-ui'
import FeedList from '../components/FeedList.vue'
import StatusPage from '../components/StatusPage.vue'
import AvatarPicker from '../components/AvatarPicker.vue'
import NotFound from './NotFound.vue'
import { __ } from '../lib/translate'
import { connectionError, get, isMobile, latest, placePath, state, userById, useMe, when } from '../lib/store'

const props = defineProps<{ id: string }>()
const user = computed(() => userById(props.id))
const known = computed(() => state.users.some((u) => u.id === props.id))
const me = useMe()
const mine = computed(() => props.id === me.value.id)
const picking = ref(false)
const first = computed(() => user.value.name.split(' ')[0])
const details = computed(() => [
  ...(user.value.email ? [{ label: __('Email'), value: user.value.email, icon: 'lucide-mail' }] : []),
  { label: __('Works in'), value: placePath(user.value.place), icon: 'lucide-map-pin' },
  ...(user.value.joined ? [{ label: __('Joined'), value: when(user.value.joined).format('D MMM YYYY'), icon: 'lucide-calendar' }] : []),
])

const posts = ref<any[]>([])
const cursor = ref<string | null>(null)
const loading = ref(false)
const loadingMore = ref(false)
const failed = ref(false)
const fetchPosts = latest((params) => get('creche_connect.api.get_threads', params))
async function load(more = false) {
  loading.value = !more
  loadingMore.value = more
  failed.value = false
  try {
    const page: any = await fetchPosts({ author: props.id, cursor: more ? cursor.value : null })
    if (!page) return
    posts.value = more ? [...posts.value, ...page.threads] : page.threads
    cursor.value = page.cursor
  } catch {
    if (more) connectionError()
    else failed.value = true
  }
  loading.value = loadingMore.value = false
}
watch(
  () => props.id,
  () => {
    posts.value = []
    cursor.value = null
    load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="flex h-full flex-col bg-surface-base">
    <PageHeaderMobile v-if="isMobile" class="!px-4" :title="__('Profile')">
      <template #prefix><PageHeaderBackButton class="-ml-3" :fallback-route="{ path: '/' }" /></template>
    </PageHeaderMobile>
    <PageHeader v-else>
      <Breadcrumbs :items="[{ label: __('Users'), route: { path: '/users' } }, { label: user.name }]" />
    </PageHeader>

    <NotFound v-if="!known" />
    <div v-else class="min-h-0 flex-1 overflow-y-auto overscroll-contain md:flex md:overflow-hidden">
      <aside class="px-4 pt-8 pb-6 md:w-[22rem] md:shrink-0 md:overflow-y-auto md:border-e md:border-outline-gray-1 md:px-6 md:pt-10">
        <div class="flex flex-col items-center text-center">
          <button v-if="mine" type="button" class="group relative rounded-full active:opacity-70" :aria-label="user.image ? __('Change photo') : __('Add photo')" @click="picking = true">
            <Avatar :label="user.name" :image="user.image" size="3xl" class="!size-24 [&>div]:!text-[2.5rem]" />
            <span class="absolute inset-0 z-10 flex flex-col items-center justify-center gap-1 rounded-full bg-black/60 backdrop-blur-sm text-xs font-medium text-white opacity-0 transition-opacity group-focus-visible:opacity-100 [@media(hover:hover)]:group-hover:opacity-100">
              <span class="lucide-camera size-5" aria-hidden="true" />{{ user.image ? __('Change') : __('Upload') }}
            </span>
            <span class="absolute right-0 bottom-0 z-10 flex size-8 items-center justify-center rounded-full bg-surface-base text-ink-gray-8 shadow-sm ring-1 ring-outline-gray-3 [@media(hover:hover)]:hidden" aria-hidden="true">
              <span class="lucide-camera size-4" />
            </span>
          </button>
          <Avatar v-else :label="user.name" :image="user.image" size="3xl" class="!size-24 [&>div]:!text-[2.5rem]" />
          <h1 class="mt-4 max-w-full text-balance break-words text-3xl font-semibold text-ink-gray-9">{{ user.name }}</h1>
          <p class="mt-0.5 text-p-md text-ink-gray-6">{{ user.title }}</p>
        </div>

        <dl class="mt-6 divide-y divide-outline-gray-1 border-y border-outline-gray-1">
          <div v-for="d in details" :key="d.label" class="flex min-h-12 items-center gap-3 py-2.5">
            <span :class="d.icon" class="size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
            <div class="min-w-0 flex-1">
              <dt class="text-sm text-ink-gray-6">{{ d.label }}</dt>
              <dd class="break-words text-base text-ink-gray-9 max-md:text-lg">{{ d.value }}</dd>
            </div>
          </div>
        </dl>
      </aside>

      <section class="min-w-0 flex-1 md:overflow-y-auto md:overscroll-contain border-t-8 border-surface-gray-1 pb-12 md:border-t-0 md:pt-6">
        <div class="mx-auto max-w-[680px] md:px-3">
          <h2 class="px-4 pt-4 pb-3 text-base !font-semibold text-ink-gray-9 max-md:text-lg md:pt-0">{{ __('Posts by {0}', first) }}</h2>
          <StatusPage v-if="failed && !posts.length" icon="lucide-wifi-off" :title="__('Could not load posts')" :text="__('Check your connection and try again.')" class="py-10">
            <Button :label="__('Try again')" class="mt-2" @click="load()" />
          </StatusPage>
          <FeedList v-else-if="loading || posts.length" :rows="posts" :loading="loading" />
          <StatusPage v-else icon="lucide-send" :title="__('No posts yet')" :text="__('{0} has not posted anything yet.', first)" class="py-10" />
          <Button v-if="cursor" class="mt-4 w-full max-md:mx-4 max-md:w-[calc(100%-2rem)]" :label="__('Load more')" :loading="loadingMore" @click="load(true)" />
        </div>
      </section>
    </div>
    <AvatarPicker v-if="mine" v-model:open="picking" />
  </div>
</template>
