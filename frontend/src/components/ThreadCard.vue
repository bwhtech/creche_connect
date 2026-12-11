<script lang="ts">
import { defineAsyncComponent, h } from 'vue'
import { LoadingIndicator } from 'frappe-ui'

const loadReplyPreview = () => import('./ReplyPreview.vue')
const ReplyPreview = defineAsyncComponent({
  loader: loadReplyPreview,
  loadingComponent: () => h(LoadingIndicator, { class: 'mx-auto my-4 size-5 text-ink-gray-6' }),
})
</script>

<script setup lang="ts">
import { computed, onDeactivated, ref, shallowRef } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useResizeObserver } from '@vueuse/core'
import { Avatar, Badge, Button } from 'frappe-ui'
import AudienceChips from './AudienceChips.vue'
import Poll from './Poll.vue'
import TagChips from './TagChips.vue'
import Reactions from './Reactions.vue'
import ReshareButton from './ReshareButton.vue'
import SaveButton from './SaveButton.vue'
import FileViewer from './FileViewer.vue'
import { __ } from '../lib/translate'
import { acknowledge, isMobile, online, shareThread, userById, policyOf, when, withPreviews, fetchLatestReplies } from '../lib/store'

const props = defineProps<{ thread: any; first?: boolean }>()
const router = useRouter()
const to = computed(() => `/threads/${props.thread.id}`)
const parts = computed(() => {
  const doc = new DOMParser().parseFromString(withPreviews(props.thread.body, props.first), 'text/html')
  const nodes = [...doc.body.querySelectorAll('img, video, audio')]
  const media = nodes[0]?.outerHTML
  nodes.forEach((n) => n.remove())
  doc.body.querySelectorAll('p:empty').forEach((p) => p.remove())
  return { text: doc.body.innerHTML.trim(), media, more: nodes.length > 1 }
})
const body = ref<HTMLElement>()
const clipped = ref(false)
useResizeObserver(body, () => body.value!.isConnected && (clipped.value = body.value!.scrollHeight > body.value!.clientHeight + 1))

const viewing = ref<{ url: string; name: string } | null>(null)
onDeactivated(() => (viewing.value = null))
function open(e: MouseEvent) {
  if (e.target instanceof HTMLImageElement && e.target.closest('.card-media')) {
    viewing.value = { url: e.target.src, name: e.target.alt || props.thread.title }
    return
  }
  const controls = 'a, button, input, audio, video, [role=button]'
  if (e.composedPath().some((el) => el instanceof Element && el.matches(controls)) || getSelection()?.toString()) return
  router.push(to.value)
}

const acking = ref(false)
const justAcked = ref(false)
async function ack() {
  acking.value = true
  await acknowledge(props.thread)
  acking.value = false
  justAcked.value = !props.thread.needsAck
  setTimeout(() => (justAcked.value = false), 3000)
}

const expanded = ref(false)
const replyLabel = computed(() => {
  const n = props.thread.replyCount
  if (!n) return __('Reply')
  return expanded.value ? __('Hide replies') : n === 1 ? __('Show 1 reply') : __('Show {0} replies', n)
})
const replies = shallowRef<Promise<any>>()
let repliesAt = -1
function toggle() {
  expanded.value = !expanded.value
  if (expanded.value && repliesAt !== props.thread.replyCount) {
    repliesAt = props.thread.replyCount
    replies.value = repliesAt ? fetchLatestReplies(props.thread.id, 3) : Promise.resolve({ replies: [] })
  }
}
</script>

<template>
  <div
    class="thread-card cursor-pointer overflow-hidden border-b transition-[box-shadow,border-color] md:rounded-5 md:border md:hover:shadow-sm"
    :class="thread.unread ? 'border-outline-blue-1 bg-surface-blue-1 hover:border-outline-blue-2' : 'border-outline-gray-1 bg-surface-base hover:border-outline-gray-2'"
    @click="open"
  >
    <div class="px-4 pt-3.5 pb-2 min-[360px]:max-md:pl-[4.125rem] md:px-5 md:pt-5 md:pb-3">
      <p v-if="thread.resharedBy" class="mb-1.5 flex items-center gap-1.5 text-xs text-ink-gray-6 min-[360px]:max-md:-ml-5">
        <span class="lucide-repeat-2 size-3.5" aria-hidden="true" />{{ __('{0} reshared', userById(thread.resharedBy).name) }}
      </p>
      <div class="flex items-center gap-2.5 min-[360px]:max-md:-ml-[3.125rem]">
        <Avatar :label="userById(thread.authorId).name" :image="userById(thread.authorId).image" :size="isMobile ? '2xl' : 'xl'" />
        <div class="min-w-0 flex-1">
          <div class="flex items-baseline gap-1">
            <p class="truncate text-sm font-medium text-ink-gray-8 max-md:font-semibold">{{ userById(thread.authorId).name }}</p>
            <span v-if="isMobile" class="shrink-0 text-xs text-ink-gray-6">· {{ when(thread.createdAt).fromNow() }}</span>
          </div>
          <div class="flex items-center gap-1 text-xs text-ink-gray-6">
            <span v-if="userById(thread.authorId).designation" class="truncate">{{ __(userById(thread.authorId).designation) }}{{ isMobile ? '' : ' ·' }}</span>
            <span v-if="!isMobile" class="shrink-0">{{ when(thread.createdAt).fromNow() }}</span>
            <template v-if="thread.geo?.places?.length">{{ isMobile && !userById(thread.authorId).designation ? '' : '·' }} <AudienceChips :geo="thread.geo" /></template>
          </div>
        </div>
      </div>

      <RouterLink :to="to" class="mt-1.5 block text-lg max-md:line-clamp-2 md:mt-3 md:truncate" :class="thread.unread ? 'font-semibold text-ink-gray-9' : 'font-medium text-ink-gray-8'">
        <span v-if="thread.unread" class="sr-only">{{ __('Unread') }}: </span>{{ thread.title }}
      </RouterLink>
      <div v-if="parts.text" ref="body" class="rich mt-1 line-clamp-5 text-p-sm text-ink-gray-7" v-html="parts.text" />
      <div v-if="parts.media" class="rich card-media" v-html="parts.media" />
      <RouterLink v-if="clipped || parts.more" :to="to" class="text-sm text-ink-blue-link">{{ __('Show more') }}</RouterLink>
      <Poll v-if="thread.poll" :thread="thread" class="mt-3 cursor-auto" @click.stop />

      <div v-if="thread.policy !== 'everyone' || thread.tags.length" class="mt-4 flex flex-wrap items-center gap-2">
        <Badge v-if="thread.policy !== 'everyone'" :label="policyOf(thread.policy).short" :theme="policyOf(thread.policy).theme" variant="outline" size="sm">
          <template #prefix><span :class="policyOf(thread.policy).icon" class="size-3" aria-hidden="true" /></template>
        </Badge>
        <TagChips v-if="thread.tags.length" :tags="thread.tags" />
      </div>
      <div v-if="thread.needsAck" class="mt-3 flex items-center gap-3 rounded-4 bg-surface-blue-2 px-3 py-2.5">
        <span class="lucide-badge-check size-4 shrink-0 text-ink-blue-6" aria-hidden="true" />
        <p class="min-w-0 flex-1 break-words text-p-sm text-ink-gray-8">{{ __('{0} asked you to acknowledge this.', userById(thread.authorId).name.split(' ')[0]) }}</p>
        <Button variant="solid" theme="gray" size="sm" :label="__('Acknowledge')" :loading="acking" :disabled="!online" @click="ack" />
      </div>
      <Transition leave-active-class="transition-opacity duration-300" leave-to-class="opacity-0">
        <p v-if="justAcked" class="mt-3 flex items-center gap-1.5 text-sm text-ink-gray-6">
          <span class="lucide-badge-check size-4 shrink-0 text-ink-green-6" aria-hidden="true" />{{ __('You acknowledged this') }}
        </p>
      </Transition>
    </div>
    <fieldset :disabled="!online" class="card-actions flex items-center px-2.5 pb-2 disabled:opacity-50 max-md:justify-between min-[360px]:max-md:pl-[3.75rem] md:gap-3 md:px-3.5 md:pb-3">
      <Reactions :target="thread" doctype="CrecheConnect Thread" />
      <Button
        v-if="thread.replyCount || thread.canReply"
        variant="ghost"
        size="sm"
        :icon="isMobile && !thread.replyCount ? 'lucide-message-square' : undefined"
        :icon-left="isMobile && !thread.replyCount ? undefined : 'lucide-message-square'"
        :icon-right="thread.replyCount && !isMobile ? (expanded ? 'lucide-chevron-up' : 'lucide-chevron-down') : undefined"
        :class="expanded && '!bg-surface-gray-3'"
        :aria-label="replyLabel"
        :aria-expanded="expanded"
        @click="toggle"
      >
        {{ (isMobile && thread.replyCount) || replyLabel }}
      </Button>
      <ReshareButton :thread="thread" />
      <Button variant="ghost" size="sm" :icon="isMobile ? 'lucide-share-2' : undefined" :icon-left="isMobile ? undefined : 'lucide-share-2'" :label="__('Share')" @click="shareThread(thread)" />
      <SaveButton :thread="thread" class="md:ml-auto" />
    </fieldset>
    <ReplyPreview v-if="expanded" :thread="thread" :replies="replies" @failed="(expanded = false), (repliesAt = -1)" />
    <FileViewer v-if="viewing" :file="viewing" @close="viewing = null" />
  </div>
</template>
