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
import { __ } from '../lib/translate'
import {
  useMe,
  fetchThread,
  fetchOlderReplies,
  acknowledge,
  addReply,
  markRead,
  userById,
  reachOf,
  policyOf,
  state,
  isBlank,
  when,
  errorText,
  canDelete,
  isAuthor,
  updateMessage,
  audienceOf,
  closePoll,
  isMobile,
  shareThread,
  confirm,
  confirmDelete,
  connectionError,
  replyDraft,
  clearDraft,
  setNotify,
  withPreviews,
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
const unavailable = computed(() =>
  removed.value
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
    thread.value = null
    removed.value = e?.exc_type === 'DoesNotExistError'
  }
  loading.value = false
}
watch(() => props.id, () => {
  thread.value = null
  loading.value = true
  previewed.value = false
  seenBefore.value = undefined
  load()
}, { immediate: true })
watch(
  () => state.activity,
  (a) => a?.thread === props.id && load(),
)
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
const scroller = ref<HTMLElement>()
async function send() {
  if (replyEmpty.value || sending.value) return
  sending.value = true
  const id = props.id
  try {
    await addReply(thread.value, reply.value)
    clearDraft(id)
    nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' }))
  } catch (e) {
    toast.error(errorText(e, __('Could not send your reply')))
  } finally {
    sending.value = false
  }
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
  highlighted.value = id
  await nextTick()
  document.getElementById(`reply-${id}`)?.scrollIntoView({ block: 'center' })
  setTimeout(() => (highlighted.value = null), 2500)
}
watch([() => !partial.value && thread.value.id, () => route.query.reply], revealReply)

const editing = ref<{ title: string; body: string } | null>(null)
const saving = ref(false)
const showHistory = ref(false)
const showAuthor = ref(false)
const threadMenu = computed(() => [
  { label: __('Share'), icon: 'lucide-share-2', onClick: () => shareThread(thread.value) },
  !isAuthor(thread.value.authorId) && thread.value.notify !== 'Mute' && notifyItem('Follow', __('Follow replies'), __('Unfollow'), 'lucide-bell-plus'),
  thread.value.notify !== 'Follow' && notifyItem('Mute', __('Mute'), __('Unmute'), 'lucide-bell-off'),
  isAuthor(thread.value.authorId) && { label: __('Edit'), icon: 'lucide-pencil', onClick: () => (editing.value = { title: thread.value.title, body: thread.value.body }) },
  thread.value.editedAt && { label: __('Edit history'), icon: 'lucide-history', onClick: () => (showHistory.value = true) },
  thread.value.poll?.canManage && !thread.value.poll.closed && { label: __('Close poll'), icon: 'lucide-lock', onClick: confirmClose },
  canDelete(thread.value.authorId) && { label: __('Delete'), icon: 'lucide-trash-2', theme: 'red', onClick: () => confirmDelete(thread.value, null, () => router.push('/')) },
].filter(Boolean))
function notifyItem(value: 'Follow' | 'Mute', on: string, off: string, icon: string) {
  const active = thread.value.notify === value
  const onClick = () => setNotify(thread.value, active ? '' : value).catch((e) => toast.error(errorText(e, __('Could not change notifications'))))
  return { label: active ? off : on, icon, onClick }
}
function confirmClose() {
  confirm({
    title: __('Close this poll?'),
    message: __('Nobody can vote or change their vote after this. Results stay visible.'),
    confirmLabel: __('Close poll'),
    onConfirm: async () => {
      await closePoll(thread.value)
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

const sameAuthor = (i: number) => i > 0 && thread.value.replies[i - 1].authorId === thread.value.replies[i].authorId
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeaderMobile v-if="isMobile" :title="thread ? thread.title : __('Thread')">
      <template #prefix><PageHeaderBackButton :fallback-route="{ path: '/' }" /></template>
      <template v-if="visible" #suffix>
        <Button variant="ghost" icon="lucide-info" :aria-label="__('Thread details')" :disabled="partial" @click="showInfo = true" />
      </template>
    </PageHeaderMobile>
    <PageHeader v-else>
      <Breadcrumbs class="max-w-lg" :items="[{ label: __('Feed'), route: { path: '/' } }, { label: thread ? thread.title : __('Thread') }]" />
    </PageHeader>

    <div v-if="loading" data-testid="thread-loading-skeleton" class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-[770px] space-y-6 px-4 pt-5 pb-12 sm:px-6 md:pt-10">
        <Skeleton class="h-5 w-36" />
        <Skeleton class="h-9 w-3/4" />
        <div class="flex items-center gap-2.5">
          <Skeleton class="size-10 rounded-full" />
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
      <Button :label="__('Back to feed')" route="/" class="mt-2" />
    </StatusPage>

    <div v-else class="flex min-h-0 flex-1">
      <div class="flex min-w-0 flex-1 flex-col">
        <div ref="scroller" class="min-h-0 flex-1 overflow-y-auto">
          <div class="mx-auto max-w-[770px] px-4 pt-5 pb-12 sm:px-6 md:pt-10">
            <TextInput v-if="editing" v-model="editing.title" size="lg" :aria-label="__('Topic')" />
            <h1 v-else class="text-2xl font-semibold text-ink-gray-9 md:text-3xl">{{ thread.title }}</h1>
            <div class="mt-4 flex min-h-7 items-center gap-2.5">
              <Avatar :label="author.name" :image="author.image" size="md" />
              <Tooltip v-if="!isMobile">
                <template #content>{{ author.name }}<br v-if="author.title" />{{ author.title }}</template>
                <span class="flex min-w-0 items-center gap-2.5 text-sm">
                  <span class="max-w-40 shrink-0 truncate text-ink-gray-8">{{ author.name }}</span>
                  <span class="min-w-0 truncate text-ink-gray-6">{{ author.title }}</span>
                </span>
              </Tooltip>
              <button v-else type="button" class="flex min-w-0 items-center gap-2.5 text-sm" @click="showAuthor = true">
                <span class="max-w-40 shrink-0 truncate text-ink-gray-8">{{ author.name }}</span>
                <span class="min-w-0 truncate text-ink-gray-6">{{ author.title }}</span>
              </button>
              <BottomSheet v-if="showAuthor" v-model:open="showAuthor" :title="__('Posted by')">
                <div class="flex items-center gap-3 px-4 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
                  <Avatar :label="author.name" :image="author.image" size="2xl" />
                  <div class="min-w-0">
                    <p class="text-base text-ink-gray-9">{{ author.name }}</p>
                    <p v-if="author.title" class="text-sm text-ink-gray-6">{{ author.title }}</p>
                  </div>
                </div>
              </BottomSheet>
              <span class="shrink-0 text-sm text-ink-gray-6">· {{ when(thread.createdAt).fromNow() }}</span>
              <span v-if="thread.geo?.places?.length" class="flex shrink-0 items-center gap-1 text-sm text-ink-gray-6">· <AudienceChips :geo="thread.geo" /></span>
              <Tooltip v-if="thread.editedAt" :text="__('Edited {0}', when(thread.editedAt).format('DD MMM YYYY, h:mm A'))">
                <span class="text-sm text-ink-gray-6">{{ __('(edited)') }}</span>
              </Tooltip>
              <Dropdown
                v-if="!partial && threadMenu.length && !editing"
                class="ml-auto shrink-0"
                align="end"
                :options="threadMenu"
                :button="{ icon: 'lucide-ellipsis', variant: 'ghost', 'aria-label': __('Thread actions') }"
              />
              <span v-else-if="partial && !editing" class="size-7 shrink-0" aria-hidden="true" />
            </div>

            <div v-if="thread.needsAck" class="mt-6 flex md:mt-8 items-center gap-3 rounded-5 bg-surface-blue-2 px-4 py-3.5">
              <span class="lucide-badge-check size-5 shrink-0 text-ink-blue-6" aria-hidden="true" />
              <p class="flex-1 text-p-sm text-ink-gray-8">
                {{ __('{0} asked everyone in the audience to acknowledge this thread.', author.name.split(' ')[0]) }}
              </p>
              <Button variant="solid" theme="gray" :label="__('Acknowledge')" :loading="acking" :disabled="partial" @click="ack" />
            </div>
            <p v-else-if="thread.ackRequired && thread.acks.includes(me.id)" class="mt-6 flex items-center gap-2 text-sm text-ink-gray-6 md:mt-8">
              <span class="lucide-badge-check size-4 shrink-0 text-ink-green-6" aria-hidden="true" />You acknowledged this thread
            </p>

            <div v-if="editing" class="mt-6 md:mt-8">
              <div class="rounded-4 border border-outline-gray-2 bg-surface-base">
                <RichEditor v-model="editing.body" :people="people" content-class="rich min-h-[10rem] px-3 py-2 text-p-md text-ink-gray-8" />
              </div>
              <div class="mt-2 flex justify-end gap-2">
                <Button :label="__('Cancel')" @click="editing = null" />
                <Button variant="solid" theme="gray" :label="__('Save')" :disabled="!editing.title.trim() || isBlank(editing.body)" :loading="saving" @click="saveEdit" />
              </div>
            </div>
            <div v-else class="rich mt-6 text-p-md md:mt-8 text-ink-gray-8" v-html="withPreviews(thread.body)" />
            <Poll v-if="thread.poll" :thread="thread" class="mt-6 md:mt-8" />
            <div class="mt-6 space-y-4 border-t border-outline-gray-1 pt-4 md:mt-10 md:space-y-6 md:pt-6">
              <TagChips v-if="thread.tags.length" :tags="thread.tags" />
              <div class="flex items-center gap-2"><Reactions :target="thread" doctype="CrecheConnect Thread" /><ReshareButton :thread="thread" /><SaveButton :thread="thread" class="ml-auto" /></div>
              <div v-for="r in thread.reshareNotes" :key="r.user" class="flex gap-2.5">
                <span class="lucide-repeat-2 mt-0.5 size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
                <p class="text-p-sm text-ink-gray-8">
                  <span class="font-medium text-ink-gray-9">{{ userById(r.user).name }}</span> reshared:
                  <span class="whitespace-pre-line">{{ r.note }}</span>
                </p>
              </div>
            </div>

            <div class="mt-8 flex items-center gap-2 border-b md:mt-12 border-outline-gray-1 pb-3">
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
                <div v-if="i === firstNew" id="new-replies" class="flex items-center gap-2 px-2 py-1 text-xs font-medium text-ink-red-4">
                  <span class="h-px flex-1 bg-surface-red-4" aria-hidden="true" />{{ __('New') }}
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
              <p v-if="!thread.replies.length" key="empty" class="px-2 py-8 text-sm text-ink-gray-6">{{ __('No replies yet.') }}</p>
            </TransitionGroup>
          </div>
        </div>

        <div class="border-t border-outline-gray-1 bg-surface-base">
          <div class="mx-auto max-w-[770px] px-3 py-2 sm:px-6 sm:py-4">
            <template v-if="thread.canReply">
              <div class="rounded-4 border border-outline-gray-2 bg-surface-base" @keydown="onKey">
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
                    <MediaButtons :editor="editor" />
                    <Button class="ml-auto" variant="solid" theme="gray" icon="lucide-send-horizontal" :aria-label="__('Send reply')" :disabled="replyEmpty" :loading="sending" @click="send" />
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
      <ThreadInfo :thread="thread" :reach="reach" class="pb-[env(safe-area-inset-bottom)]" />
    </BottomSheet>
    <EditHistory v-if="showHistory" v-model:open="showHistory" doctype="CrecheConnect Thread" :name="thread.id" />
  </div>
</template>
