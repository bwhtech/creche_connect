<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { Avatar, Button, LoadingIndicator, toast } from 'frappe-ui'
import MessageItem from './MessageItem.vue'
import { __ } from '../lib/translate'
import { audienceOf, confirmDelete, connectionError, errorText, applyUpdate, fetchLatestReplies, isBlank, isUploading, online, state, replyDraft, sendReply } from '../lib/store'

const RichEditor = defineAsyncComponent(() => import('./RichEditor.vue'))
const props = defineProps<{ thread: any; replies: Promise<any> }>()
const emit = defineEmits<{ failed: [] }>()
const to = computed(() => `/threads/${props.thread.id}`)
const latest = ref<any>(null)
const people = () => audienceOf(props.thread.geo, props.thread.authorId)
const writing = ref(false)
const tapped = ref(!props.thread.replyCount)
async function startWriting() {
  try {
    await import('./RichEditor.vue')
    writing.value = true
  } catch {
    if (tapped.value) connectionError()
  }
}
if (props.thread.canReply) startWriting()
onMounted(async () => {
  try {
    const page: any = await props.replies
    latest.value = { id: props.thread.id, replyCount: props.thread.replyCount, replies: page.replies }
  } catch (e) {
    emit('failed')
    toast.error(errorText(e, __('Could not load replies')))
  }
})
watch(() => state.update, (u) => applyUpdate(latest.value, u))
watch(
  () => state.activity,
  async (a) => {
    if (a?.thread !== props.thread.id || !latest.value) return
    const page: any = await fetchLatestReplies(props.thread.id, 3).catch(() => null)
    if (page) latest.value.replies = page.replies
  },
)
const shown = computed(() => latest.value.replies.slice(-3))
const hint = __('Write a reply…')
const draft = replyDraft(() => props.thread.id)
const sending = ref(false)
async function send() {
  if (isBlank(draft.value) || isUploading(draft.value) || !online.value || sending.value) return
  sending.value = true
  try {
    await sendReply(latest.value)
  } catch (e) {
    toast.error(errorText(e, __('Could not send your reply')))
  } finally {
    sending.value = false
  }
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) send()
}
</script>

<template>
  <div class="cursor-auto bg-surface-gray-1 px-2 pt-1 pb-3 reply-preview md:pr-5 md:pl-[3.75rem]">
    <LoadingIndicator v-if="!latest" class="mx-auto my-4 size-5 text-ink-gray-6" />
    <template v-else>
      <RouterLink v-if="thread.replyCount > shown.length" :to="to" class="mx-2 block py-1 text-sm font-medium text-ink-gray-6 hover:text-ink-gray-8 max-md:py-3">
        {{ __('View all {0} replies', thread.replyCount) }}
      </RouterLink>
      <MessageItem v-for="m in shown" :key="m.id" :message="m" :people="people" @delete="confirmDelete(latest, m)" />
      <p v-if="!shown.length && !thread.canReply" class="px-2 py-2 text-sm text-ink-gray-6">{{ __('No replies yet.') }}</p>
      <div v-if="thread.canReply" class="mt-2 flex items-end gap-3 px-2" @keydown="onKey">
        <Avatar :label="state.me.name" :image="state.me.image" size="lg" class="mb-0.5 max-md:hidden" />
        <div class="min-w-0 flex-1 rounded-4 border border-outline-gray-2 bg-surface-base">
          <div class="flex items-end">
            <RichEditor
              v-if="writing"
              v-model="draft"
              :people="people"
              :placeholder="hint"
              :autofocus="tapped"
              content-class="rich max-h-40 min-h-[2.25rem] min-w-0 flex-1 overflow-y-auto px-3 py-1.5 text-p-base text-ink-gray-8"
            />
            <p v-else role="textbox" tabindex="0" :aria-label="hint" class="min-h-[2.25rem] flex-1 cursor-text px-3 py-1.5 text-p-base text-ink-gray-4" @focus="(tapped = true), startWriting()">{{ hint }}</p>
            <Button class="m-1" variant="ghost" icon="lucide-send-horizontal" :aria-label="__('Send reply')" :disabled="!writing || isBlank(draft) || isUploading(draft) || !online" :loading="sending" @click="send" />
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
