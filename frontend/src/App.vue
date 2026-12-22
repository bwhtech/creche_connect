<script setup lang="ts">
import { computed, h, onMounted, ref, watch, watchEffect } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import { refAutoReset, useTitle } from '@vueuse/core'
import { DesktopShell, MobileShell, MobileNav, MobileNavItem, Badge, Sidebar, SidebarHeader, SidebarItem, ScrollArea, Button, Avatar, Dropdown, Skeleton, useColorScheme } from 'frappe-ui'
import StatusPage from './components/StatusPage.vue'
import AvatarPicker from './components/AvatarPicker.vue'
import { __, lang } from './lib/translate'
import { state, loadBoot, loadCounts, listenForActivity, useMe, canStart, RESOURCE_KINDS, logout, isMobile, online, togglePush, changeLanguage, barsHidden, feedTap } from './lib/store'
import { pushBusy, pushOffered, pushOn } from './lib/push'

const me = useMe()
onMounted(() => {
  loadBoot()
  loadCounts().catch(() => {})
  listenForActivity()
})
const offline = { icon: 'lucide-wifi-off', title: __("You're offline"), text: __("Check your mobile data or Wi-Fi. CrecheConnect will carry on from here once you're back online.") }
watch(online, (on) => on && !state.ready && loadBoot())
const reload = () => window.location.reload()
const route = useRoute()
const router = useRouter()

const isActive = (to: string) => {
  const [path, qs] = to.split('?')
  if (path !== route.path) return false
  return path !== '/' || (new URLSearchParams(qs).get('filter') ?? '') === ((route.query.filter as string) ?? '')
}

const unreadCount = computed(() => state.counts.unread)
const ackCount = computed(() => state.counts.ack)
const checkMark = ({ selected }) => (selected ? h('span', { class: 'lucide-check size-4 shrink-0 text-ink-gray-7' }) : null)
useTitle(computed(() => (unreadCount.value ? `(${unreadCount.value}) CrecheConnect` : 'CrecheConnect')))
const pinned = computed(() => state.resources.filter((r) => r.pinned))

const mainNav = computed(() => [
  { label: __('Feed'), icon: 'lucide-rss', to: '/' },
  { label: __('Unread'), icon: 'lucide-circle-dot', to: '/?filter=unread', count: unreadCount.value },
  { label: __('To acknowledge'), icon: 'lucide-badge-check', to: '/?filter=ack', count: ackCount.value, class: 'lg:hidden' },
  { label: __('Mentions'), icon: 'lucide-at-sign', to: '/?filter=mentions' },
  ...(canStart(me.value) ? [{ label: __('My posts'), icon: 'lucide-send', to: '/?filter=mine' }] : []),
  { label: __('Saved'), icon: 'lucide-bookmark', to: '/?filter=saved' },
])
const { resolvedColorScheme, toggleColorScheme } = useColorScheme()
watchEffect(() => {
  const color = resolvedColorScheme.value === 'dark' ? '#0f0f0f' : '#ffffff'
  document.querySelectorAll('meta[name=theme-color]').forEach((m) => m.setAttribute('content', color))
})
// iOS only re-reads the status bar colour when a layer at the top appears or disappears
const statusBarTint = refAutoReset(false, 500)
watch(resolvedColorScheme, () => (statusBarTint.value = true))
const pickingAvatar = ref(false)
const userMenu = computed(() => [
  { label: __('View profile'), icon: 'lucide-user', onClick: () => router.push(`/people/${me.value.id}`) },
  { label: me.value.image ? __('Change photo') : __('Add photo'), icon: 'lucide-circle-user-round', onClick: () => (pickingAvatar.value = true) },
  ...(pushOffered ? [{ label: pushOn.value ? __('Turn off notifications') : __('Turn on notifications'), icon: pushBusy.value ? 'lucide-loader-circle animate-spin' : pushOn.value ? 'lucide-bell-off' : 'lucide-bell', disabled: pushBusy.value, onClick: togglePush }] : []),
  resolvedColorScheme.value === 'dark'
    ? { label: __('Light mode'), icon: 'lucide-sun', onClick: toggleColorScheme }
    : { label: __('Dark mode'), icon: 'lucide-moon', onClick: toggleColorScheme },
  ...(state.languages.length > 1
    ? [{ label: __('Language'), icon: 'lucide-languages', submenu: state.languages.map((l) => ({ label: l.language_name, selected: l.name === lang, slots: { suffix: checkMark }, onClick: () => changeLanguage(l.name) })) }]
    : []),
  { label: __('Log out'), icon: 'lucide-log-out', onClick: logout },
])
const savedView = computed(() => route.path === '/' && route.query.filter === 'saved')
const showTabs = computed(() => !/^\/(threads|new|people)/.test(route.path))
</script>

<template>
  <div class="h-dvh w-full bg-surface-base text-ink-gray-9">
    <div v-if="isMobile && statusBarTint" data-testid="status-bar-tint" class="pointer-events-none fixed inset-x-0 top-0 z-50 h-3 bg-surface-base bg-clip-text" />
    <StatusPage v-if="!state.ready && (!online || state.unreachable)" v-bind="offline">
      <Button :label="__('Try again')" class="mt-2" @click="reload" />
    </StatusPage>
    <div v-else-if="!state.ready || !route.matched.length" class="flex h-full flex-col items-center justify-center gap-3 text-center">
      <template v-if="state.error">
        <span class="lucide-lock size-6 text-ink-gray-6" aria-hidden="true" />
        <p class="max-w-sm text-p-sm text-ink-gray-7">{{ state.error }}</p>
      </template>
      <div v-else data-testid="app-loading-skeleton" class="flex h-full w-full">
        <aside class="hidden w-56 shrink-0 border-r border-outline-gray-1 p-3 md:block">
          <Skeleton class="h-8 w-36" />
          <div class="mt-8 space-y-2">
            <Skeleton v-for="i in 6" :key="i" class="h-8 w-full" />
          </div>
        </aside>
        <main class="flex-1 p-4 sm:p-6">
          <Skeleton class="h-8 w-32" />
          <div class="mx-auto mt-8 max-w-[860px] border-outline-gray-1 max-md:-mx-4 max-md:border-t sm:max-md:-mx-6">
            <div v-for="i in 4" :key="i" class="border-b border-outline-gray-1 p-4 md:flex md:gap-2.5">
              <div class="flex items-center gap-2.5 md:contents">
                <Skeleton class="size-10 shrink-0 rounded-full" />
                <Skeleton class="h-3 w-1/3 md:hidden" />
              </div>
              <div class="flex-1 space-y-2.5 max-md:mt-3">
                <Skeleton class="h-3 w-1/3 max-md:hidden" />
                <Skeleton class="h-4 w-2/3" />
                <Skeleton class="h-3 w-full" />
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
    <MobileShell v-else-if="isMobile">
      <div class="flex h-full flex-col">
        <p v-if="!online" role="status" class="flex shrink-0 items-center gap-2 bg-surface-gray-2 px-4 py-2 text-sm text-ink-gray-7">
          <span class="lucide-wifi-off size-4 shrink-0" aria-hidden="true" />{{ offline.title }}
        </p>
        <RouterView v-slot="{ Component }">
          <KeepAlive include="Feed">
            <component :is="Component" class="min-h-0 flex-1" :class="!showTabs && 'pb-[env(safe-area-inset-bottom)]'" />
          </KeepAlive>
        </RouterView>
      </div>
      <template v-if="showTabs" #nav>
        <MobileNav :class="route.path === '/' && ['absolute inset-x-0 bottom-0 z-10 transition-transform duration-200 motion-reduce:transition-none', barsHidden && 'translate-y-full']">
          <MobileNavItem :label="__('Feed')" route="/" :active="route.path === '/' && !savedView" @click="savedView ? router.push('/') : route.path === '/' && feedTap.trigger()">
            <template #default="{ active }">
              <span class="relative">
                <span class="lucide-rss block size-6" :class="active ? 'text-ink-gray-8' : 'text-ink-gray-6'" aria-hidden="true" />
                <Badge v-if="unreadCount" class="absolute -top-1.5 left-4" :label="String(unreadCount)" theme="red" variant="solid" size="sm" />
              </span>
            </template>
          </MobileNavItem>
          <MobileNavItem :label="__('Search')" icon="lucide-search" route="/search" :active="route.path === '/search'" />
          <MobileNavItem v-if="canStart(me)" :label="__('New')" icon="lucide-square-pen" route="/new" />
          <MobileNavItem :label="__('Resources')" icon="lucide-library" route="/resources" :active="route.path === '/resources'" />
          <MobileNavItem :label="__('You')" route="/you" :active="['/you', '/users', '/insights'].includes(route.path) || savedView">
            <Avatar :label="me.name" :image="me.image" size="md" />
          </MobileNavItem>
        </MobileNav>
      </template>
    </MobileShell>
    <DesktopShell v-else :scroll="false">
      <template #sidebar>
        <Sidebar width="14rem" class="border-r">
          <SidebarHeader title="CrecheConnect" logo="/assets/creche_connect/logo-small.png" />
          <ScrollArea class="min-h-0 flex-1" viewport-class="px-2 pt-0.5 pb-10">
            <div class="space-y-0.5">
              <SidebarItem :label="__('Search')" icon="lucide-search" route="/search" :active="route.path === '/search'" />
              <SidebarItem v-for="n in mainNav" :key="n.to" :label="n.label" :icon="n.icon" :route="n.to" :active="isActive(n.to)" :class="n.class">
                <template v-if="n.count" #suffix>
                  <span class="mr-2 text-xs text-ink-gray-6 tabular-nums">{{ n.count }}</span>
                </template>
              </SidebarItem>
            </div>

            <div class="px-2 pt-6 pb-1.5 text-sm text-ink-gray-6">{{ __('Program resources') }}</div>
            <div class="space-y-0.5">
              <SidebarItem
                v-for="r in pinned"
                :key="r.id"
                :label="__(r.title)"
                :title="__(r.title)"
                :icon="RESOURCE_KINDS[r.kind].icon"
                :route="{ path: '/resources', query: { r: r.id } }"
                :active="route.path === '/resources' && route.query.r === r.id"
              >
                <template v-if="r.files.length > 1" #suffix>
                  <span class="mr-2 text-xs text-ink-gray-6 tabular-nums">{{ r.files.length }}</span>
                </template>
              </SidebarItem>
              <SidebarItem :label="__('All resources')" icon="lucide-library" route="/resources" :active="route.path === '/resources' && !pinned.some((r) => r.id === route.query.r)" />
            </div>

            <div class="px-2 pt-6 pb-1.5 text-sm text-ink-gray-6">{{ __('Directory') }}</div>
            <div class="space-y-0.5">
              <SidebarItem :label="__('Users')" icon="lucide-users" route="/users" />
              <SidebarItem v-if="me.admin" :label="__('Insights')" icon="lucide-chart-column" route="/insights" />
            </div>
          </ScrollArea>
          <Dropdown :options="userMenu" side="top" align="start">
            <button type="button" class="flex w-full items-center gap-2 border-t border-outline-gray-1 p-3 text-left hover:bg-surface-gray-2">
              <Avatar :label="me.name" :image="me.image" size="md" />
              <div class="min-w-0 flex-1">
                <div class="truncate text-sm text-ink-gray-8">{{ me.name }}</div>
                <div class="truncate text-xs text-ink-gray-6">{{ [me.admin && __('Admin'), me.title].filter(Boolean).join(' · ') }}</div>
              </div>
              <span class="lucide-chevrons-up-down size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
            </button>
          </Dropdown>
        </Sidebar>
      </template>
      <div class="flex h-full flex-col">
        <p v-if="!online" role="status" class="flex shrink-0 items-center gap-2 bg-surface-gray-2 px-4 py-2 text-sm text-ink-gray-7">
          <span class="lucide-wifi-off size-4 shrink-0" aria-hidden="true" />{{ offline.title }}
        </p>
        <RouterView v-slot="{ Component }">
          <KeepAlive include="Feed">
            <component :is="Component" class="min-h-0 flex-1" />
          </KeepAlive>
        </RouterView>
      </div>
    </DesktopShell>
    <AvatarPicker v-if="state.ready" v-model:open="pickingAvatar" />
  </div>
</template>
