<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Avatar, Badge, BottomSheet, Breadcrumbs, Button, Dropdown, PageHeader, PageHeaderBackButton, PageHeaderMobile, Skeleton, TextInput, Tooltip, toast } from 'frappe-ui'
import AudienceChips from '../components/AudienceChips.vue'
import MessageItem from '../components/MessageItem.vue'
import MediaButtons from '../components/MediaButtons.vue'
import TagChips from '../components/TagChips.vue'
import Reactions from '../components/Reactions.vue'
import ReshareButton from '../components/ReshareButton.vue'
import SaveButton from '../components/SaveButton.vue'
import EditHistory from '../components/EditHistory.vue'
import Poll from '../components/Poll.vue'
import ThreadInfo from '../components/ThreadInfo.vue'
import StatusPage from '../components/StatusPage.vue'
import FileViewer from '../components/FileViewer.vue'
import { __ } from '../lib/translate'
import {
  useMe,
  fetchThread,
  fetchOlderReplies,
  acknowledge,
  sendReply,
  markRead,
  userById,
  reachOf,
  policyOf,
  state,
  isBlank,
  isUploading,
  when,
  errorText,
  canDelete,
  isAuthor,
  updateMessage,
  audienceOf,
  hasAudience,
  closePoll,
  isMobile,
  online,
  shareThread,
  confirm,
  confirmDelete,
  connectionError,
  replyDraft,
  loggedOut,
  setNotify,
  withPreviews,
  openFocusedPhoto,
  applyUpdate,
} from '../lib/store'

const RichEditor = defineAsyncComponent(() => import('../components/RichEditor.vue'))
const props = defineProps<{ id: string }>()
const route = useRoute()
const me = useMe()
const thread = ref<any>(null)
const loading = ref(true)
const previewed = ref(false)
const visible = computed(() => !!thread.value)
const author = computed(() => thread.value && userById(thread.value.authorId))
const reach = computed(() => (thread.value ? reachOf(thread.value) : 0))
const showInfo = ref(false)
const people = () => audienceOf(thread.value?.geo, thread.value?.authorId)
const partial = computed(() => !thread.value?.replies)
const seenBefore = ref<string | null>()
const firstNew = computed(() => {
  const since = seenBefore.value
  return since ? (thread.value?.replies ?? []).findIndex((r) => r.at > since && r.authorId !== me.value.id) : -1
})

const removed = ref(false)
const failed = ref(false)
const unavailable = computed(() =>
  failed.value
    ? { icon: 'lucide-wifi-off', title: __('Could not load this thread'), text: __('Check your connection and try again.') }
    : removed.value
    ? { icon: 'lucide-trash-2', title: __('This thread was removed'), text: __("It was deleted, so it can't be opened.") }
    : { icon: 'lucide-lock', title: __("You can't see this thread"), text: __("It was sent to a place or designation that doesn't include you.") },
)
async function load() {
  const row = thread.value?.id !== props.id && state.threads.find((t) => t.id === props.id)
  // Keep the skeleton up when the thread can open at a reply below the post.
  if (row && !route.query.reply && !(row.unread && row.lastVisit && row.replyCount)) {
    thread.value = row
    loading.value = false
    previewed.value = true
  }
  try {
    const t = await fetchThread(props.id)
    if (!t) return
    thread.value = t
    if (seenBefore.value === undefined) seenBefore.value = t.lastVisit
    markRead(t)
  } catch (e) {
    const denied = ['PermissionError', 'DoesNotExistError'].includes(e?.exc_type) && !(e.status === 403 && loggedOut())
    if (thread.value?.replies && !denied) return void (loading.value = false)
    thread.value = null
    failed.value = !denied
    removed.value = denied && e.exc_type === 'DoesNotExistError'
  }
  loading.value = false
}
function reload() {
  thread.value = null
  loading.value = true
  failed.value = false
  previewed.value = false
  seenBefore.value = undefined
  load()
}
watch(() => props.id, reload, { immediate: true })
watch(
  () => state.activity,
  (a) => a?.thread === props.id && load(),
)
watch(() => state.update, (u) => applyUpdate(thread.value, u))
watch(() => state.resyncAt, () => load())

const reply = replyDraft(() => props.id)
const replyEmpty = computed(() => isBlank(reply.value))
const replyHint = computed(() => (isMobile.value ? __('Write a reply…') : __('Write a reply…  (Ctrl + Enter to send)')))
const writing = ref(false)
const tapped = ref(false)
async function startWriting() {
  try {
    await import('../components/RichEditor.vue')
    writing.value = true
  } catch {
    if (tapped.value) connectionError()
  }
}
watch(() => thread.value?.canReply, (canReply) => canReply && startWriting(), { immediate: true })
const sending = ref(false)
const mediaBusy = ref(false)
const scroller = ref<HTMLElement>()
const composer = ref<HTMLElement>()
const viewing = ref<{ url: string; name: string; kind?: 'image' } | null>(null)
const openImage = (e: MouseEvent) => {
  const img = e.target
  if (img instanceof HTMLImageElement && img.closest('.rich') && !img.closest('a, [contenteditable=true]')) viewing.value = { url: img.src, name: img.alt || thread.value.title, kind: 'image' }
}
async function send() {
  if (replyEmpty.value || mediaBusy.value || sending.value) return
  sending.value = true
  const id = props.id
  try {
    await sendReply(thread.value)
    nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' }))
  } catch (e) {
    toast.error(errorText(e, __('Could not send your reply')))
    if (['PermissionError', 'DoesNotExistError'].includes(e?.exc_type) && id === props.id) load()
  } finally {
    sending.value = false
  }
}
function focusReply() {
  tapped.value = true
  if (writing.value) composer.value?.querySelector<HTMLElement>('[contenteditable=true]')?.focus()
  else startWriting()
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) send()
}
const acking = ref(false)
async function ack() {
  acking.value = true
  await acknowledge(thread.value)
  acking.value = false
}

const replyBlock = computed(() =>
  thread.value.policy === 'none'
    ? { icon: 'lucide-megaphone', text: __('This is an announcement. Replies are off.') }
    : { icon: 'lucide-shield', text: __('Only people who can start threads can reply here.') },
)
const loadingOlder = ref(false)
async function loadOlder() {
  loadingOlder.value = true
  try {
    const page: any = await fetchOlderReplies(thread.value.id, thread.value.replies[0].id)
    thread.value.replies.unshift(...page.replies)
    thread.value.hasOlder = page.hasOlder
  } catch (e) {
    toast.error(errorText(e, __('Could not load older replies')))
  } finally {
    loadingOlder.value = false
  }
}

const router = useRouter()
const highlighted = ref<string | null>(null)
async function revealReply() {
  const id = route.query.reply as string | undefined
  const loaded = () => thread.value.replies.some((r) => r.id === id)
  if (partial.value) return
  if (!id) {
    if (previewed.value) return
    await nextTick()
    return document.getElementById('new-replies')?.scrollIntoView({ block: 'center' })
  }
  while (!loaded() && thread.value.hasOlder) {
    const count = thread.value.replies.length
    await loadOlder()
    if (thread.value.replies.length === count) return
  }
  if (!loaded()) return toast.info(__('That reply is no longer available'))
  highlighted.value = id
  await nextTick()
  document.getElementById(`reply-${id}`)?.scrollIntoView({ block: 'center' })
  setTimeout(() => (highlighted.value = null), 2500)
}
watch([() => !partial.value && thread.value.id, () => route.query.reply], revealReply)

const editing = ref<{ title: string; body: string } | null>(null)
const saving = ref(false)
const showHistory = ref(false)
const threadMenu = computed(() => [
  { label: __('Share'), icon: 'lucide-share-2', disabled: !online.value, onClick: () => shareThread(thread.value) },
  !isAuthor(thread.value.authorId) && thread.value.notify !== 'Mute' && notifyItem('Follow', __('Follow replies'), __('Unfollow'), 'lucide-bell-plus'),
  thread.value.notify !== 'Follow' && notifyItem('Mute', __('Mute'), __('Unmute'), 'lucide-bell-off'),
  isAuthor(thread.value.authorId) && { label: __('Edit'), icon: 'lucide-pencil', disabled: !online.value, onClick: () => (editing.value = { title: thread.value.title, body: thread.value.body }) },
  thread.value.editedAt && { label: __('Edit history'), icon: 'lucide-history', onClick: () => (showHistory.value = true) },
  thread.value.poll?.canManage && !thread.value.poll.closed && { label: __('Close poll'), icon: 'lucide-lock', disabled: !online.value, onClick: confirmClose },
  canDelete(thread.value.authorId) && { label: __('Delete'), icon: 'lucide-trash-2', theme: 'red', disabled: !online.value, onClick: () => confirmDelete(thread.value, null, () => router.push('/')) },
].filter(Boolean))
function notifyItem(value: 'Follow' | 'Mute', on: string, off: string, icon: string) {
  const active = thread.value.notify === value
  const onClick = () => setNotify(thread.value, active ? '' : value).catch((e) => toast.error(errorText(e, __('Could not change notifications'))))
  return { label: active ? off : on, icon, disabled: !online.value, onClick }
}
function confirmClose() {
  confirm({
    title: __('Close this poll?'),
    message: __('Nobody can vote or change their vote after this. Results stay visible.'),
    confirmLabel: __('Close poll'),
    onConfirm: async () => {
      try {
        await closePoll(thread.value)
      } catch (e) {
        throw new Error(errorText(e, __('Could not close the poll. Try again.')))
      }
      toast.success(__('Poll closed'))
    },
  })
}
async function saveEdit() {
  saving.value = true
  try {
    await updateMessage(thread.value, 'CrecheConnect Thread', editing.value!.body, editing.value!.title)
    editing.value = null
  } catch (e) {
    toast.error(errorText(e, __('Could not save your changes')))
  } finally {
    saving.value = false
  }
}

const sameAuthor = (i: number) => i > 0 && thread.value.replies[i - 1].authorId === thread.value.replies[i].authorId && when(thread.value.replies[i - 1].at).isSame(when(thread.value.replies[i].at), 'day')
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeaderMobile v-if="isMobile" class="!px-4" :title="__('Thread')">
      <template #prefix><PageHeaderBackButton class="-ml-3" :fallback-route="{ path: '/' }" /></template>
    </PageHeaderMobile>
    <PageHeader v-else>
      <Breadcrumbs :items="[{ label: __('Feed'), route: { path: '/' } }, { label: __('Thread') }]" />
      <Button v-if="visible" class="ml-auto lg:hidden" variant="ghost" icon-left="lucide-users" :label="__('Thread details')" :disabled="partial" @click="showInfo = true" />
    </PageHeader>

    <div v-if="loading" data-testid="thread-loading-skeleton" class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-[770px] space-y-6 px-4 pt-5 pb-12 sm:px-6 md:pt-10">
        <Skeleton class="h-7 w-3/4 md:h-9" />
        <div class="flex items-center gap-2.5">
          <Skeleton class="size-8 rounded-full" />
          <div class="space-y-2">
            <Skeleton class="h-3 w-28" />
            <Skeleton class="h-3 w-44" />
          </div>
        </div>
        <div class="space-y-3 pt-3">
          <Skeleton class="h-4 w-full" />
          <Skeleton class="h-4 w-full" />
          <Skeleton class="h-4 w-3/4" />
        </div>
        <div class="space-y-3 border-t border-outline-gray-1 pt-6">
          <Skeleton class="h-5 w-24" />
          <div v-for="i in 3" :key="i" class="flex gap-3">
            <Skeleton class="size-8 shrink-0 rounded-full" />
            <div class="flex-1 space-y-2">
              <Skeleton class="h-3 w-1/4" />
              <Skeleton class="h-3 w-full" />
            </div>
          </div>
        </div>
      </div>
    </div>

    <StatusPage v-else-if="!visible" v-bind="unavailable">
      <Button v-if="failed" :label="__('Try again')" class="mt-2" @click="reload" />
      <Button v-else :label="__('Back to feed')" route="/" class="mt-2" />
    </StatusPage>

    <div v-else class="flex min-h-0 flex-1">
      <div class="flex min-w-0 flex-1 flex-col">
        <div ref="scroller" class="zoomable min-h-0 flex-1 overflow-y-auto" @click="openImage" @keydown.enter.space="openFocusedPhoto">
          <div class="mx-auto max-w-[770px] px-4 pt-5 pb-12 sm:px-6 md:pt-10">
            <TextInput v-if="editing" v-model="editing.title" size="lg" maxlength="140" :aria-label="__('Topic')" />
            <h1 v-else class="text-2xl font-semibold break-words text-ink-gray-9 md:text-3xl md:font-semibold">{{ thread.title }}</h1>
            <div class="mt-4 flex min-h-7 items-center gap-2.5">
              <RouterLink :to="`/people/${thread.authorId}`" class="shrink-0 rounded-full active:opacity-70" tabindex="-1" aria-hidden="true"><Avatar :label="author.name" :image="author.image" size="xl" /></RouterLink>
              <div class="min-w-0 flex-1">
                <RouterLink :to="`/people/${thread.authorId}`" class="block w-fit max-w-full truncate text-sm font-medium text-ink-gray-8 hover:underline active:opacity-70">{{ author.name }}</RouterLink>
                <div class="flex flex-wrap items-center gap-x-1 text-xs text-ink-gray-6">
                  <span v-if="author.title">{{ author.title }} ·</span>
                  <span>{{ when(thread.createdAt).fromNow() }}</span>
                  <span v-if="hasAudience(thread.geo)" class="flex items-center gap-1">· <AudienceChips :geo="thread.geo" /></span>
                  <Tooltip v-if="thread.editedAt" :text="__('Edited {0}', when(thread.editedAt).format('DD MMM YYYY, h:mm A'))">
                    <span>{{ __('(edited)') }}</span>
                  </Tooltip>
                </div>
              </div>
              <Dropdown
                v-if="!partial && threadMenu.length && !editing"
                class="-mr-1.5 ml-auto shrink-0"
                align="end"
                :options="threadMenu"
                :button="{ icon: 'lucide-ellipsis', variant: 'ghost', 'aria-label': __('Thread actions') }"
              />
              <span v-else-if="partial && !editing" class="-mr-1.5 size-7 shrink-0" aria-hidden="true" />
            </div>

            <div v-if="editing" class="mt-6 md:mt-8">
              <div class="rounded-4 border border-outline-gray-2 bg-surface-base">
                <RichEditor v-model="editing.body" :people="people" content-class="rich min-h-[10rem] px-3 py-2 text-p-md text-ink-gray-8" />
              </div>
              <div class="mt-2 flex justify-end gap-2">
                <Button :variant="isMobile ? 'subtle' : 'ghost'" :label="__('Cancel')" @click="editing = null" />
                <Button variant="solid" theme="gray" :label="__('Save')" :disabled="!editing.title.trim() || isUploading(editing.body) || !online" :loading="saving" @click="saveEdit" />
              </div>
            </div>
            <div v-else class="rich mt-6 text-p-md md:mt-8 text-ink-gray-8" v-html="withPreviews(thread.body)" />
            <Poll v-if="thread.poll" :thread="thread" class="mt-6 md:mt-8" />
            <div v-if="thread.needsAck" class="mt-6 flex md:mt-8 items-center gap-3 rounded-5 bg-surface-blue-2 px-4 py-3.5">
              <span class="lucide-badge-check size-5 shrink-0 text-ink-blue-6" aria-hidden="true" />
              <p class="flex-1 text-p-sm text-ink-gray-8">
                {{ __('{0} asked everyone in the audience to acknowledge this thread.', author.name.split(' ')[0]) }}
              </p>
              <Button variant="solid" theme="gray" :label="__('Acknowledge')" :loading="acking" :disabled="partial || !online" @click="ack" />
            </div>
            <p v-else-if="thread.ackRequired && thread.acks.includes(me.id)" class="mt-6 flex items-center gap-2 text-sm text-ink-gray-6 md:mt-8">
              <span class="lucide-badge-check size-4 shrink-0 text-ink-green-6" aria-hidden="true" />{{ __('You acknowledged this') }}
            </p>
            <button v-if="isMobile && !partial" type="button" class="mt-3 -mb-2 flex min-h-11 items-center gap-1.5 text-sm text-ink-gray-6 active:opacity-70" @click="showInfo = true">
              <span class="lucide-eye size-4" aria-hidden="true" />{{ __('Seen by {0} of {1}', thread.seenBy.length, reach) }}<template v-if="thread.ackRequired"> · {{ __('{0} acknowledged', thread.acks.length) }}</template>
              <span class="lucide-chevron-right size-4" aria-hidden="true" />
            </button>

            <div class="mt-5 space-y-4 md:mt-8 md:space-y-6">
              <TagChips v-if="thread.tags.length" :tags="thread.tags" />
              <fieldset :disabled="!online" class="-mx-1.5 flex flex-wrap items-center gap-x-4 gap-y-2 disabled:opacity-50 md:gap-x-2"><Reactions :target="thread" doctype="CrecheConnect Thread" /><Button v-if="thread.canReply" variant="ghost" size="sm" icon-left="lucide-message-square" :label="__('Reply')" @click="focusReply" /><ReshareButton :thread="thread" /><Button variant="ghost" size="sm" :icon="isMobile ? 'lucide-share-2' : undefined" :icon-left="isMobile ? undefined : 'lucide-share-2'" :label="__('Share')" @click="shareThread(thread)" /><SaveButton :thread="thread" class="ml-auto" /></fieldset>
              <div v-for="r in thread.reshareNotes" :key="r.user" class="flex gap-2.5">
                <span class="lucide-repeat-2 mt-0.5 size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
                <p class="min-w-0 text-p-sm text-ink-gray-8 [overflow-wrap:anywhere]">
                  <span class="font-medium text-ink-gray-9">{{ __('{0} reshared', userById(r.user).name) }}:</span>
                  <span class="whitespace-pre-line">{{ r.note }}</span>
                </p>
              </div>
            </div>

            <div v-if="thread.replyCount" class="mt-8 flex items-center gap-2 border-b border-outline-gray-1 pb-3">
              <span class="text-lg-semibold text-ink-gray-8">
                {{ thread.replyCount === 1 ? __('1 reply') : __('{0} replies', thread.replyCount) }}
              </span>
              <Badge v-if="thread.policy !== 'everyone'" :label="policyOf(thread.policy).short" :theme="policyOf(thread.policy).theme" variant="subtle" size="sm" class="ml-auto">
                <template #prefix><span :class="policyOf(thread.policy).icon" class="size-3" aria-hidden="true" /></template>
              </Badge>
            </div>
            <div v-if="partial" class="space-y-3 pt-4">
              <Skeleton v-for="i in 3" :key="i" class="h-10 w-full" />
            </div>
            <TransitionGroup
              v-else
              tag="div"
              class="-mx-2 space-y-1 pt-3"
              enter-active-class="transition duration-200 ease-[cubic-bezier(0.23,1,0.32,1)]"
              enter-from-class="opacity-0 translate-y-2 motion-reduce:translate-y-0"
              leave-active-class="transition-opacity duration-150 ease-out"
              leave-to-class="opacity-0"
            >
              <Button v-if="thread.hasOlder" key="older" class="mx-2 mb-2" variant="ghost" :label="__('Load older replies')" :loading="loadingOlder" @click="loadOlder" />
              <div v-for="(m, i) in thread.replies" :key="m.id" class="space-y-1">
                <div v-if="i === firstNew" id="new-replies" class="flex items-center gap-2 px-2 py-1 text-xs font-medium text-ink-blue-7">
                  <span class="h-px flex-1 bg-surface-blue-4" aria-hidden="true" />{{ __('New') }}
                </div>
                <MessageItem
                  :id="`reply-${m.id}`"
                  :message="m"
                  :people="people"
                  :compact="sameAuthor(i) && i !== firstNew"
                  class="transition-colors duration-700"
                  :class="{ 'bg-surface-gray-2': highlighted === m.id }"
                  @delete="confirmDelete(thread, m)"
                />
              </div>
              <p v-if="!thread.replies.length && thread.policy !== 'none'" key="empty" class="mx-2 mt-4 border-t border-outline-gray-1 pt-4 text-sm text-ink-gray-6">{{ __('No replies yet.') }}</p>
            </TransitionGroup>
          </div>
        </div>

        <div class="border-t border-outline-gray-1 bg-surface-base">
          <div class="mx-auto max-w-[770px] px-4 py-2 sm:px-6 sm:py-4">
            <div v-if="!online && thread.canReply" class="flex items-center gap-2 rounded-4 bg-surface-gray-2 px-3 py-3 text-sm text-ink-gray-6">
              <span class="lucide-wifi-off size-4 shrink-0" aria-hidden="true" />{{ __('You can reply once you are back online.') }}
            </div>
            <template v-else-if="thread.canReply">
              <div ref="composer" class="rounded-4 border border-outline-gray-2 bg-surface-base" @keydown="onKey">
                <RichEditor
                  v-if="writing && !partial"
                  v-slot="{ editor }"
                  v-model="reply"
                  :people="people"
                  :placeholder="replyHint"
                  :autofocus="tapped"
                  content-class="rich max-h-60 min-h-[2.5rem] overflow-y-auto px-3 py-2 text-p-base text-ink-gray-8 sm:min-h-[3.5rem]"
                >
                  <div class="flex items-center px-1 pb-1">
                    <MediaButtons v-model:busy="mediaBusy" :editor="editor" />
                    <Button class="ml-auto" variant="solid" theme="gray" icon="lucide-send-horizontal" :aria-label="__('Send reply')" :disabled="replyEmpty || mediaBusy" :loading="sending" @click="send" />
                  </div>
                </RichEditor>
                <div v-else role="textbox" tabindex="0" :inert="partial" :aria-label="replyHint" class="cursor-text" @focus="tapped = true; startWriting()">
                  <p class="min-h-[2.5rem] px-3 py-2 text-p-base text-ink-gray-4 sm:min-h-[3.5rem]">{{ replyHint }}</p>
                  <div class="flex px-1 pb-1"><Button class="ml-auto" variant="solid" theme="gray" icon="lucide-send-horizontal" :aria-label="__('Send reply')" disabled /></div>
                </div>
              </div>
            </template>
            <div v-else class="flex items-center gap-2 rounded-4 bg-surface-gray-2 px-3 py-3 text-sm text-ink-gray-6">
              <span :class="replyBlock.icon" class="size-4 shrink-0" aria-hidden="true" />
              {{ replyBlock.text }}
            </div>
          </div>
        </div>
      </div>

      <aside v-if="!isMobile" class="hidden w-[20rem] shrink-0 overflow-y-auto border-l border-outline-gray-1 lg:block">
        <ThreadInfo v-if="!partial" :thread="thread" :reach="reach" />
      </aside>
    </div>

    <BottomSheet v-if="visible && !partial" v-model:open="showInfo" :title="__('Thread details')">
      <ThreadInfo :thread="thread" :reach="reach" class="pb-[max(1.5rem,env(safe-area-inset-bottom))]" />
    </BottomSheet>
    <EditHistory v-if="showHistory" v-model:open="showHistory" doctype="CrecheConnect Thread" :name="thread.id" />
    <FileViewer :file="viewing" @close="viewing = null" />
  </div>
</template>
