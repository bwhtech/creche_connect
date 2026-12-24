<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { Avatar, BottomSheet, Button, Popover, Tooltip, toast } from 'frappe-ui'
import { __ } from '../lib/translate'
import { errorText, state, useMe, toggleReaction, namesOf as names, isMobile, userById, type MessageDoctype } from '../lib/store'

const props = defineProps<{ target: any; doctype: MessageDoctype }>()
const me = useMe()
const open = ref(false)

const entries = computed(() => Object.entries(props.target.reactions).sort(([a], [b]) => state.emojis.indexOf(a) - state.emojis.indexOf(b)))
const total = computed(() => entries.value.reduce((n, [, uids]) => n + uids.length, 0))
const reactedByMe = computed(() => entries.value.some(([, uids]) => uids.includes(me.value.id)))
const tab = ref('all')
const tabs = computed(() => [['all', __('All {0}', total.value)], ...entries.value.map(([emoji, uids]) => [emoji, `${emoji} ${uids.length}`])])
const people = computed(() =>
  entries.value.flatMap(([emoji, uids]) => (tab.value === 'all' || tab.value === emoji ? uids.map((uid) => ({ uid, emoji })) : [])),
)
watch(open, () => (tab.value = 'all'))
watch(entries, (e) => tab.value !== 'all' && !e.some(([k]) => k === tab.value) && (tab.value = 'all'))
const pillClass = (mine: boolean) => [
  'inline-flex h-6 shrink-0 items-center gap-1 rounded-full border px-2 text-xs tabular-nums transition first:ml-1.5 active:scale-[0.97]',
  mine ? 'border-outline-blue-2 bg-surface-blue-2 text-ink-blue-8' : 'border-outline-gray-1 bg-surface-gray-1 text-ink-gray-7 hover:bg-surface-gray-2',
]

function toggle(emoji: string) {
  toggleReaction(props.target, emoji, props.doctype).catch((e) => toast.error(errorText(e, __('Could not save your reaction'))))
}
function pick(emoji: string) {
  toggle(emoji)
  open.value = false
}
</script>

<template>
  <div class="flex flex-wrap items-center gap-1.5" @click.stop.prevent>
    <button
      v-if="isMobile && entries.length"
      type="button"
      :class="pillClass(reactedByMe)"
      :aria-label="total === 1 ? __('1 reaction') : __('{0} reactions', total)"
      @click="open = true"
    >
      <span class="whitespace-nowrap text-sm leading-none">{{ entries.slice(0, 3).map(([emoji]) => emoji).join('') }}</span>
      <span>{{ total }}</span>
    </button>
    <Tooltip v-for="[emoji, uids] in isMobile ? [] : entries" :key="emoji" :text="names(uids)">
      <button
        type="button"
        :class="pillClass(uids.includes(me.id))"
        :aria-pressed="uids.includes(me.id)"
        @click="toggle(emoji)"
      >
        <span class="text-sm leading-none">{{ emoji }}</span>
        <span>{{ uids.length }}</span>
      </button>
    </Tooltip>
    <Button v-if="isMobile && !entries.length" size="sm" variant="ghost" icon="lucide-smile-plus" :aria-label="__('Add reaction')" @click="open = true" />
    <Popover v-else-if="!isMobile" v-model:open="open">
      <template #trigger>
        <Button size="sm" variant="ghost" icon="lucide-smile-plus" :aria-label="__('Add reaction')" :tooltip="__('Add reaction')" />
      </template>
      <template #default>
        <div class="flex gap-0.5 rounded-4 bg-surface-elevation-2 p-1 shadow-md">
          <button
            v-for="e in state.emojis"
            :key="e"
            type="button"
            class="flex size-8 items-center justify-center rounded-4 text-lg transition hover:scale-110 hover:bg-surface-gray-2 active:scale-95"
            :class="target.reactions[e]?.includes(me.id) && 'bg-surface-blue-2'"
            :aria-label="__('React with {0}', e)"
            :aria-pressed="!!target.reactions[e]?.includes(me.id)"
            @click="pick(e)"
          >
            {{ e }}
          </button>
        </div>
      </template>
    </Popover>
    <BottomSheet v-if="isMobile" v-model:open="open" :title="__('Reactions')">
      <div class="grid grid-cols-6 gap-2 px-4" :class="entries.length ? 'pb-6' : 'pb-[max(1.5rem,env(safe-area-inset-bottom))]'">
        <button
          v-for="e in state.emojis"
          :key="e"
          type="button"
          class="flex h-12 items-center justify-center rounded-4 text-2xl transition active:scale-95"
          :class="target.reactions[e]?.includes(me.id) ? 'bg-surface-blue-2' : 'bg-surface-gray-1'"
          :aria-label="__('React with {0}', e)"
          :aria-pressed="!!target.reactions[e]?.includes(me.id)"
          @click="toggle(e)"
        >
          {{ e }}
        </button>
      </div>
      <div v-if="entries.length" class="-mt-2 border-t border-outline-gray-1">
        <div class="sticky top-0 z-10 flex overflow-x-auto border-b border-outline-gray-1 bg-surface-base">
          <button
            v-for="[id, label] in tabs"
            :key="id"
            type="button"
            class="shrink-0 border-b-2 px-4 py-3 text-base tabular-nums active:bg-surface-gray-2"
            :aria-pressed="tab === id"
            :class="tab === id ? 'border-current font-medium text-ink-gray-9' : 'border-transparent text-ink-gray-6'"
            @click="tab = id"
          >
            {{ label }}
          </button>
        </div>
        <ul class="divide-y divide-outline-gray-1 px-4 pb-[max(2rem,env(safe-area-inset-bottom))]">
          <li v-for="p in people" :key="p.uid">
            <RouterLink :to="`/people/${p.uid}`" class="-mx-4 flex items-center gap-3 px-4 py-3 active:bg-surface-gray-2" @click="open = false">
            <span class="relative shrink-0">
              <Avatar :label="userById(p.uid).name" :image="userById(p.uid).image" size="2xl" />
              <span class="absolute -right-1 -bottom-1 flex size-5 items-center justify-center rounded-full bg-surface-base text-sm leading-none">{{ p.emoji }}</span>
            </span>
            <span class="min-w-0">
              <span class="block truncate text-base font-medium text-ink-gray-9">{{ p.uid === me.id ? __('You') : userById(p.uid).name }}</span>
              <span class="block truncate text-sm text-ink-gray-6">{{ __(userById(p.uid).designation) }}</span>
            </span>
            </RouterLink>
          </li>
        </ul>
      </div>
    </BottomSheet>
  </div>
</template>
