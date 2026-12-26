<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useStorage } from '@vueuse/core'
import { BottomSheet, Breadcrumbs, Button, DateTimePicker, FormControl, PageHeader, PageHeaderBackButton, PageHeaderMobile, Switch, TabButtons, TextInput, toast } from 'frappe-ui'
import { Editor, EditorContent, EditorFixedMenu, InsertImage, minimalToolbar } from 'frappe-ui/editor'
import AudiencePicker from '../components/AudiencePicker.vue'
import AudienceChips from '../components/AudienceChips.vue'
import MediaButtons from '../components/MediaButtons.vue'
import StatusPage from '../components/StatusPage.vue'
import { __ } from '../lib/translate'
import dayjs from 'dayjs'
import { editorKit } from '../lib/editor'
import { state, audienceOf, hasAudience, userById, useMe, canStart, createThread, reachOf, toggleIn, colorOf, errorText, placeById, POLICIES, isMobile, online } from '../lib/store'

const me = useMe()
const router = useRouter()
const key = `crecheconnect:compose-draft:${me.value.id}`
const text = useStorage(key, { title: '', body: '' })
const blankAudience = () => ({ by: 'place', places: [] as string[], designations: [] as string[], people: [] as string[] })
const draft = useStorage(`${key}:audience`, blankAudience(), undefined, { mergeDefaults: true })
draft.value.people = draft.value.people.filter((id) => userById(id).enabled)
const byName = computed(() => draft.value.by === 'name')
const policy = useStorage(`${key}:policy`, 'everyone')
const ackRequired = useStorage(`${key}:ack`, false)
const picked = useStorage<string[]>(`${key}:tags`, [])
const addedTags = useStorage<any[]>(`${key}:new-tags`, [])
const kind = useStorage(`${key}:kind`, 'discussion')
const isPoll = computed(() => kind.value === 'poll')
const KINDS = [
  { label: __('Discussion'), value: 'discussion' },
  { label: __('Poll'), value: 'poll' },
]
const blankPoll = () => ({ options: ['', ''], multiple: false, anonymous: false, closesAt: '' })
const poll = useStorage(`${key}:poll`, blankPoll())
const filledOptions = computed(() => poll.value.options.map((o) => o.trim()).filter(Boolean))
const MAX_OPTIONS = 10
function insertOptions(at: number, labels: string[]) {
  const room = MAX_OPTIONS - poll.value.options.length + 1
  poll.value.options.splice(at, 1, ...labels.slice(0, room))
  const next = at + Math.min(labels.length, room)
  nextTick(() => document.getElementById(`compose-option-${Math.min(next, poll.value.options.length)}`)?.focus())
}
function addOptionAfter(i: number) {
  if (poll.value.options[i + 1] === '') insertOptions(i + 1, [''])
  else if (poll.value.options.length < MAX_OPTIONS) insertOptions(i, [poll.value.options[i], ''])
}
function pasteOptions(i: number, e: ClipboardEvent) {
  const lines = (e.clipboardData?.getData('text') ?? '').split('\n').map((l) => l.trim().slice(0, 140)).filter(Boolean)
  if (lines.length < 2) return
  e.preventDefault()
  poll.value.options = [...poll.value.options.slice(0, i + 1), ...poll.value.options.slice(i + 1).filter((o) => o.trim())]
  if (lines.length > MAX_OPTIONS - poll.value.options.length + 1) toast.error(__('Only {0} options fit in this poll.', MAX_OPTIONS))
  insertOptions(i, lines)
}
function setDeadline(on: boolean) {
  poll.value.closesAt = on ? dayjs().add(3, 'day').hour(18).minute(0).second(0).format('YYYY-MM-DD HH:mm:ss') : ''
}
const newTag = ref('')
const tags = computed(() => [...state.tags, ...addedTags.value])
const posting = ref(false)
const mediaBusy = ref(false)
let mounted = true
onBeforeUnmount(() => (mounted = false))
const triedPosting = ref(false)
const choosingAudience = ref(false)
const choosingReplies = ref(false)
const replyPolicies = POLICIES.filter((p) => p.value !== 'posters')
const chosen = computed(() => (byName.value ? draft.value.people.map((id) => userById(id).name) : draft.value.places.map((id) => placeById(id).name)))
const pickSome = computed(() => (byName.value ? __('Pick at least one person') : __('Pick at least one place')))
const people = computed(() => (reach.value === 1 ? __('{0} person', 1) : __('{0} people', reach.value)))
function askAudience(message?: string) {
  if (isMobile.value) return (choosingAudience.value = true)
  const section = document.getElementById('compose-audience')
  section?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  section?.querySelector('input')?.focus({ preventScroll: true })
  if (message) toast.error(message)
}

const geo = computed(() => {
  const audience = byName.value ? { places: [], designations: [], people: draft.value.people } : { ...draft.value, people: [] }
  return hasAudience(audience) ? audience : null
})
const kit = editorKit(() => audienceOf(geo.value))
const reach = computed(() => reachOf({ geo: geo.value, authorId: me.value.id }))
const todo = computed(() => {
  if (!text.value.title.trim() && !geo.value) {
    if (byName.value) return isPoll.value ? __('Add a question, two options and people to post.') : __('Add a topic and pick people to post.')
    return isPoll.value ? __('Add a question, two options and a place to post.') : __('Add a topic and pick a place to post.')
  }
  if (!text.value.title.trim()) return isPoll.value ? __('Add a question') : __('Add a topic')
  if (isPoll.value && filledOptions.value.length < 2) return __('Add at least two options')
  if (!geo.value) return pickSome.value
  return ''
})

function addTag() {
  if (!newTag.value.trim()) return
  const name = newTag.value.trim()
  const existing = tags.value.find((t) => t.name.toLowerCase() === name.toLowerCase())
  if (!existing) addedTags.value.push({ id: name, name, color: 'blue' })
  const id = existing?.id ?? name
  if (!picked.value.includes(id)) picked.value.push(id)
  newTag.value = ''
}

async function post() {
  triedPosting.value = true
  addTag()
  if (!text.value.title.trim()) {
    document.querySelector<HTMLInputElement>('#compose-topic input, input#compose-topic')?.focus()
    return
  }
  if (isPoll.value && filledOptions.value.length < 2) {
    ;[...document.querySelectorAll<HTMLInputElement>('#compose-options input')].find((el) => !el.value.trim())?.focus()
    return
  }
  if (!geo.value) return askAudience()
  if (!reach.value) return askAudience(__('No one matches this audience. Change the place or designation.'))
  const sentTo = reach.value
  posting.value = true
  const title = text.value.title.trim()
  try {
    const id = await createThread({
      title,
      body: text.value.body || '<p></p>',
      geo: geo.value,
      tags: picked.value,
      policy: policy.value,
      ackRequired: ackRequired.value,
      poll: isPoll.value
        ? { options: filledOptions.value, multiple: poll.value.multiple, anonymous: poll.value.anonymous, closesAt: poll.value.closesAt || null }
        : null,
    })
    text.value = { title: '', body: '' }
    draft.value = blankAudience()
    policy.value = 'everyone'
    ackRequired.value = false
    picked.value = []
    addedTags.value = []
    const one = sentTo === 1
    if (isPoll.value) toast.success(one ? __('Poll sent to {0} person', sentTo) : __('Poll sent to {0} people', sentTo))
    else toast.success(one ? __('Thread sent to {0} person', sentTo) : __('Thread sent to {0} people', sentTo))
    kind.value = 'discussion'
    poll.value = blankPoll()
    if (JSON.parse(localStorage.getItem(key) ?? '{}').title?.trim() === title) for (const k of Object.keys(localStorage)) if (k === key || k.startsWith(`${key}:`)) localStorage.removeItem(k)
    if (mounted && router.currentRoute.value.path === '/new') router.replace(`/threads/${id}`)
  } catch (e) {
    toast.error(errorText(e, __('Could not start the thread')))
  } finally {
    posting.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeaderMobile v-if="isMobile" class="!px-4" :title="isPoll ? __('New poll') : __('New thread')">
      <template #prefix><PageHeaderBackButton class="-ml-3" :fallback-route="{ path: '/' }" /></template>
      <template v-if="canStart(me)" #suffix>
        <Button class="shrink-0 max-[359px]:!px-1.5" variant="solid" theme="gray" :label="__('Post')" :loading="posting" :disabled="mediaBusy || !online" @click="post" />
      </template>
    </PageHeaderMobile>
    <PageHeader v-else>
      <Breadcrumbs :items="[{ label: __('Feed'), route: { path: '/' } }, { label: isPoll ? __('New poll') : __('New thread') }]" />
      <div v-if="canStart(me)" class="ml-auto flex items-center gap-2">
        <Button variant="ghost" :label="__('Cancel')" route="/" />
        <Button variant="solid" theme="gray" icon-left="lucide-send" :label="__('Post')" :loading="posting" :disabled="mediaBusy || !online" @click="post" />
      </div>
    </PageHeader>

    <StatusPage v-if="!canStart(me)" icon="lucide-lock" :title="__('You can’t start threads')" :text="__('An admin can turn on “Can start threads” for you on the Users page.')">
      <Button :label="__('Back to feed')" route="/" class="mt-2" />
    </StatusPage>

    <div v-else class="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden" :inert="posting">
      <div class="min-w-0 flex-1 lg:overflow-y-auto">
        <div class="mx-auto max-w-[770px] space-y-6 px-4 md:space-y-12 pt-6 pb-20 sm:px-6 md:pt-10">
          <section class="space-y-5">
            <div class="flex items-center gap-3">
              <h2 v-if="!isMobile" class="text-xl font-semibold text-ink-gray-9">{{ __("What's it about?") }}</h2>
              <TabButtons
                v-model="kind"
                size="md"
                :fluid="isMobile"
                class="max-md:w-full md:ml-auto [&_[data-state=active]]:font-medium [&_[data-state=active]_*]:!text-ink-gray-9 [&_[data-state=inactive]_*]:!text-ink-gray-7"
                :options="KINDS"
              />
            </div>
            <p v-if="isMobile" class="!mt-2 text-p-sm text-ink-red-6 empty:sr-only" aria-live="polite">{{ triedPosting ? todo : '' }}</p>
            <FormControl id="compose-topic" v-model="text.title" maxlength="140" variant="outline" :size="isMobile ? 'lg' : 'sm'" :label="isPoll ? __('Question') : __('Topic')" :placeholder="isPoll ? __('e.g. Which day suits you for training?') : __('e.g. Attendance register due Friday')" required :error="!isMobile && triedPosting && !text.title.trim() ? (isPoll ? __('Add a question') : __('Add a topic')) : undefined" />
            <div v-if="isPoll">
              <div class="mb-1.5 flex items-baseline text-sm text-ink-gray-6">
                {{ __('Options') }}<span class="ml-1 text-ink-red-6 max-md:hidden" aria-hidden="true">*</span>
                <span class="ml-auto text-ink-gray-6 tabular-nums">{{ __('At least 2, up to {0}', MAX_OPTIONS) }}</span>
              </div>
              <div id="compose-options" class="divide-y divide-outline-gray-2 overflow-hidden rounded-4 border border-outline-gray-2 bg-surface-base">
                <div v-for="(o, i) in poll.options" :key="i" class="group flex items-center gap-2 pr-1.5 pl-3 focus-within:bg-surface-gray-1">
                  <span class="size-4 shrink-0 text-ink-gray-6" :class="poll.multiple ? 'lucide-square' : 'lucide-circle'" aria-hidden="true" />
                  <TextInput
                    v-model="poll.options[i]"
                    variant="ghost"
                    class="flex-1 py-1"
                    maxlength="140"
                    :placeholder="__('Option {0}', i + 1)"
                    :id="`compose-option-${i + 1}`"
                    :aria-label="__('Option {0}', i + 1)"
                    @keydown.enter.prevent="addOptionAfter(i)"
                    @paste="pasteOptions(i, $event)"
                  />
                  <Button
                    v-if="poll.options.length > 2"
                    variant="ghost"
                    size="sm"
                    icon="lucide-x"
                    class="md:opacity-0 md:group-hover:opacity-100 md:focus-visible:opacity-100 md:group-focus-within:opacity-100"
                    :aria-label="__('Remove option {0}', i + 1)"
                    @click="poll.options.splice(i, 1)"
                  />
                </div>
                <button
                  v-if="poll.options.length < MAX_OPTIONS"
                  type="button"
                  class="flex w-full items-center gap-2 px-3 py-2.5 text-left text-sm text-ink-gray-6 hover:bg-surface-gray-1 hover:text-ink-gray-8"
                  @click="addOptionAfter(poll.options.length - 1)"
                >
                  <span class="lucide-plus size-4" aria-hidden="true" />{{ __('Add option') }}
                </button>
              </div>
              <p v-if="!isMobile && triedPosting && filledOptions.length < 2" class="mt-1.5 text-p-sm text-ink-red-6" role="alert">{{ __('Add at least two options') }}</p>
              <p v-if="!isMobile" class="mt-1.5 text-xs text-ink-gray-6">{{ __('Press Enter for the next option, or paste a list to fill them all.') }}</p>
            </div>
            <div>
              <div id="compose-message-label" class="mb-1.5 text-sm text-ink-gray-6">{{ __('Message (optional)') }}</div>
              <div class="rounded-4 border border-outline-gray-2 bg-surface-base">
                <Editor v-slot="{ editor }" v-model="text.body" :extensions="kit">
                  <div class="flex items-center gap-1 border-b border-outline-gray-1 px-1 py-1 max-md:gap-4" @mousedown.prevent>
                    <EditorFixedMenu class="max-md:gap-4" size="sm" :items="[...minimalToolbar.map((i) => ({ ...i, isDisabled: undefined })), InsertImage]" />
                    <MediaButtons v-model:busy="mediaBusy" :editor="editor" />
                  </div>
                  <EditorContent aria-labelledby="compose-message-label" class="rich min-h-[6rem] px-3 py-2 text-p-base text-ink-gray-8" :class="!isPoll && 'md:min-h-[10rem]'" />
                </Editor>
              </div>
            </div>
            <div v-if="isPoll">
              <h3 class="mb-1.5 text-sm text-ink-gray-6">{{ __('Poll settings') }}</h3>
              <div class="divide-y divide-outline-gray-2 rounded-4 border border-outline-gray-2 bg-surface-base [&>*]:px-3 [&>*]:py-2.5">
                <Switch v-model="poll.multiple" :label="__('Allow more than one answer')" />
                <Switch v-model="poll.anonymous" :label="__('Anonymous votes')" />
                <Switch :model-value="!!poll.closesAt" :label="__('Set a deadline')" @update:model-value="setDeadline" />
                <div v-if="poll.closesAt" class="flex items-center justify-between gap-3">
                  <label for="compose-closes" class="shrink-0 text-base leading-tight text-ink-gray-8">{{ __('Voting closes') }}</label>
                  <DateTimePicker id="compose-closes" v-model="poll.closesAt" variant="outline" format="ddd D MMM, h:mm A" />
                </div>
              </div>
            </div>
            <div>
              <div class="mb-2 text-sm text-ink-gray-6">{{ __('Tags (optional)') }}</div>
              <div class="flex flex-wrap items-center gap-2 md:gap-1.5">
                <button
                  v-for="t in tags"
                  :key="t.id"
                  type="button"
                  class="inline-flex h-9 items-center gap-1.5 rounded-full border px-3 text-sm transition active:scale-[0.97] md:h-7 md:px-2.5"
                  :class="
                    picked.includes(t.id)
                      ? [colorOf(t.color).soft, 'border-transparent text-ink-gray-9']
                      : 'border-outline-gray-2 text-ink-gray-6 hover:bg-surface-gray-1'
                  "
                  :aria-pressed="picked.includes(t.id)"
                  @click="picked = toggleIn(picked, t.id)"
                >
                  <span class="size-2 rounded-full" :class="colorOf(t.color).dot" aria-hidden="true" />
                  {{ t.name }}
                </button>
                <label class="inline-flex h-9 cursor-text items-center gap-1 rounded-full md:h-7 border border-dashed border-outline-gray-3 px-2.5 text-ink-gray-6 focus-within:border-solid">
                  <span class="lucide-plus size-3.5" aria-hidden="true" />
                  <input
                    v-model="newTag"
                    class="w-16 border-0 bg-transparent p-0 text-sm text-ink-gray-8 placeholder:text-sm placeholder:text-ink-gray-6 focus:w-32 focus:ring-0 focus:outline-none"
                    :placeholder="__('New tag')"
                    :aria-label="__('New tag')"
                    enterkeyhint="done"
                    @keydown.enter.prevent="addTag"
                  />
                </label>
              </div>
            </div>
          </section>

          <section v-if="!isMobile" id="compose-audience" class="scroll-mt-4">
            <h2 class="text-xl font-semibold text-ink-gray-9">{{ __('Who is this for?') }}</h2>
            <p class="mt-1.5 mb-6 text-p-sm text-ink-gray-6">
              {{ byName ? __('Only the people you choose can see this thread.') : __('Pick where, then optionally who. Everyone who matches sees the thread in their feed.') }}
            </p>
            <AudiencePicker v-model="draft" :error="triedPosting && !geo ? pickSome : undefined" />
            <p v-if="geo && !reach" class="mt-3 flex items-center gap-2 text-p-sm text-ink-red-6" role="status">
              <span class="lucide-circle-alert size-4 shrink-0" aria-hidden="true" />{{ __('No one matches this audience. Change the place or designation.') }}
            </p>
          </section>
        </div>
      </div>

      <aside v-if="!isMobile" class="shrink-0 border-t border-outline-gray-1 lg:w-[20rem] lg:overflow-y-auto lg:border-t-0 lg:border-l">
        <div class="space-y-8 p-6">
          <section>
            <h2 class="text-sm text-ink-gray-6">{{ __('Reach') }}</h2>
            <div v-if="geo" class="mt-1.5 flex items-baseline gap-1.5">
              <span class="text-3xl font-semibold text-ink-gray-9 tabular-nums">{{ reach }}</span>
              <span class="text-sm text-ink-gray-6">{{ reach === 1 ? __('person') : __('people') }}</span>
            </div>
            <AudienceChips v-if="geo" :geo="geo" class="mt-4 text-sm text-ink-gray-6" />
            <p v-if="geo" class="mt-4 text-p-xs text-ink-gray-6">
              {{ byName ? (reach === 1 ? __('Only this person and you.') : __('Only these {0} people and you.', reach)) : draft.designations.length ? __('Only the ticked designations in these places.') : __('Everyone in these places, any designation.') }}
            </p>
            <Button v-if="geo" class="mt-4" icon-left="lucide-pencil" :label="__('Edit audience')" @click="askAudience()" />
            <Button v-else theme="blue" class="mt-3 !text-ink-blue-8" icon-left="lucide-map-pin" :label="__('Choose audience')" @click="askAudience()" />
          </section>
          <section class="space-y-4">
            <h2 class="text-sm text-ink-gray-6">{{ __('Thread rules') }}</h2>
            <FormControl v-model="policy" type="select" variant="outline" :label="__('Who can reply')" :options="replyPolicies.map((p) => ({ label: p.label, value: p.value }))" />
            <Switch v-model="ackRequired" :label="__('Ask for acknowledgment')" :description="__('Readers get a button to confirm they have read it.')" />
          </section>
        </div>
      </aside>
    </div>

    <template v-if="isMobile && canStart(me)">
      <div class="flex shrink-0 items-center justify-between gap-2 border-t border-outline-gray-1 px-1" :inert="posting">
        <Button variant="ghost" size="md" :theme="!geo ? (triedPosting ? 'red' : 'blue') : reach ? 'gray' : 'red'" class="!h-12 min-w-0 !shrink" :class="!geo && !triedPosting && '!text-ink-blue-7'" :icon-left="byName ? 'lucide-users' : 'lucide-map-pin'" @click="choosingAudience = true">
          {{ chosen[0] ?? __('Choose audience') }}
          <template v-if="geo" #suffix><span class="-ml-1 shrink-0 tabular-nums">{{ chosen.length > 1 ? `+${chosen.length - 1} ` : '' }}· {{ people }}</span></template>
        </Button>
        <Button variant="ghost" size="md" class="!h-12 shrink-0" :icon-left="policy === 'none' ? 'lucide-megaphone' : ackRequired ? 'lucide-globe' : 'lucide-settings-2'" @click="choosingReplies = true">
          <template v-if="ackRequired" #prefix><span class="lucide-badge-check size-4 shrink-0 text-ink-blue-6" aria-hidden="true" /></template>
          {{ policy === 'none' ? __('Replies off') : ackRequired ? __('Replies on') : __('Thread rules') }}<template v-if="ackRequired"><span class="max-[379px]:hidden" aria-hidden="true"> · </span><span class="max-[379px]:hidden" aria-hidden="true">{{ __('Ack') }}</span><span class="sr-only">{{ __('Ask for acknowledgment') }}</span></template>
        </Button>
      </div>

      <BottomSheet v-model:open="choosingAudience" :title="__('Who is this for?')">
        <AudiencePicker v-model="draft" class="min-h-[75dvh] px-4 pb-4" />
        <div class="sticky bottom-0 z-10 border-t border-outline-gray-1 bg-surface-base px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
          <p v-if="geo && !reach" class="mb-3 text-p-sm text-ink-red-6" role="status">{{ __('No one matches this audience. Change the place or designation.') }}</p>
          <Button variant="solid" size="lg" class="w-full" :label="geo ? `${__('Done')} · ${people}` : __('Done')" @click="choosingAudience = false" />
        </div>
      </BottomSheet>

      <BottomSheet v-model:open="choosingReplies" :title="__('Thread rules')">
        <div class="px-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
          <p class="text-sm text-ink-gray-6">{{ __('Who can reply') }}</p>
          <label v-for="p in replyPolicies" :key="p.value" class="-mx-4 flex min-h-14 cursor-pointer touch-manipulation select-none items-center gap-3 px-4 text-base text-ink-gray-8 active:bg-surface-gray-2">
            <span :class="p.icon" class="size-5 shrink-0 text-ink-gray-6" aria-hidden="true" />
            <span class="flex-1">{{ p.label }}</span>
            <input v-model="policy" type="radio" name="policy" :value="p.value" class="size-5 border-outline-gray-3 text-ink-gray-9 focus:ring-0" />
          </label>
          <Switch v-model="ackRequired" class="mt-2 border-t border-outline-gray-1 pt-4" :label="__('Ask for acknowledgment')" :description="__('Readers get a button to confirm they have read it.')" />
          <Button variant="solid" size="lg" class="mt-5 w-full" :label="__('Done')" @click="choosingReplies = false" />
        </div>
      </BottomSheet>
    </template>
  </div>
</template>
