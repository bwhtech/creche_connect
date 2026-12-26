<script setup lang="ts">
import { computed, ref } from 'vue'
import { BottomSheet, Button, Dialog, Dropdown, Switch, Textarea, Tooltip, toast } from 'frappe-ui'
import { __ } from '../lib/translate'
import { errorText, isMobile, namesOf, reachOf, state, toggleReshare } from '../lib/store'
import GeoPicker from './GeoPicker.vue'

const props = defineProps<{ thread: any }>()
const MAX_NOTE = 500
const busy = ref(false)
const open = ref(false)
const note = ref('')
const toTeam = ref(false)
const geo = ref({ places: [], designations: [] })
const count = computed(() => props.thread.reshares.length)
const reach = computed(() => (geo.value.places.length ? reachOf({ geo: geo.value, authorId: state.me.id }) : 0))
const mine = computed(() => props.thread.reshares.includes(state.me.id))
const choosing = ref(false)
const trigger = computed(() => ({
  variant: 'ghost',
  size: 'sm',
  icon: count.value ? undefined : 'lucide-repeat-2',
  iconLeft: count.value ? 'lucide-repeat-2' : undefined,
  class: mine.value && '!text-ink-green-6',
  loading: busy.value && !open.value,
  'aria-label': mine.value ? __('Reshared') : __('Reshare'),
  tooltip: isMobile.value ? undefined : mine.value ? __('Reshared') : __('Reshare to the feed'),
}))
const menu = computed(() =>
  mine.value
    ? [{ label: __('Undo reshare'), icon: 'lucide-undo-2', onClick: () => toggle() }]
    : [
        { label: __('Reshare now'), icon: 'lucide-repeat-2', onClick: () => toggle() },
        { label: __('Add a note or more people…'), icon: 'lucide-pencil-line', onClick: () => (open.value = true) },
      ],
)

async function toggle(withNote = false) {
  busy.value = true
  try {
    await toggleReshare(props.thread, withNote ? note.value : '', withNote && toTeam.value ? geo.value : undefined)
    if (mine.value) toast.success(__('Reshared'))
    open.value = false
    if (withNote) (note.value = ''), (toTeam.value = false), (geo.value = { places: [], designations: [] })
  } catch (e) {
    toast.error(errorText(e, __('Could not reshare')))
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <template v-if="thread.canReshare || mine">
    <Button v-if="isMobile" v-bind="trigger" @click="choosing = true"><template v-if="count">{{ count }}</template></Button>
    <Dropdown v-else :options="menu" align="start">
      <Button v-bind="trigger"><template v-if="count">{{ count }}</template></Button>
    </Dropdown>
  </template>
  <Tooltip v-else-if="count" :text="__('Reshared by {0}', namesOf(thread.reshares))">
    <Button variant="ghost" size="sm" icon-left="lucide-repeat-2" disabled :aria-label="__('Reshared by {0}', namesOf(thread.reshares))">{{ count }}</Button>
  </Tooltip>
  <BottomSheet v-if="isMobile" v-model:open="choosing" :title="__('Reshare')">
    <div class="px-2 pb-[max(1rem,env(safe-area-inset-bottom))]">
      <button v-for="o in menu" :key="o.label" type="button" class="flex min-h-14 w-full items-center gap-3 rounded-4 px-2 text-base text-ink-gray-9 active:bg-surface-gray-2" @click="choosing = false; o.onClick()">
        <span :class="[o.icon, 'size-5 text-ink-gray-7']" aria-hidden="true" />{{ o.label }}
      </button>
    </div>
  </BottomSheet>
  <component :is="isMobile ? BottomSheet : Dialog" v-if="open" v-model:open="open" :title="__('Reshare')">
    <div class="space-y-4" :class="isMobile ? 'px-4' : '-mx-4 max-h-[70dvh] overflow-y-auto overscroll-contain px-4 sm:-mx-6 sm:px-6'">
      <div class="rounded-4 bg-surface-gray-1 px-3 py-2.5">
        <p class="truncate text-sm font-medium text-ink-gray-9">{{ thread.title }}</p>
        <p class="mt-0.5 text-p-sm text-ink-gray-6">{{ __('Moves this thread back to the top of the feed. People in your area who can already see it will see your note.') }}</p>
      </div>
      <Textarea
        v-model="note"
        variant="outline"
        class="resize-none"
        :rows="4"
        :maxlength="MAX_NOTE"
        :placeholder="__('Add your thoughts (optional)…')"
        :aria-label="__('Your thoughts')"
        :autofocus="!isMobile"
      />
      <p v-if="note.length > MAX_NOTE - 50" class="!mt-2 text-right text-xs text-ink-gray-6 tabular-nums" aria-live="polite">{{ MAX_NOTE - note.length === 1 ? __('1 character left') : __('{0} characters left', MAX_NOTE - note.length) }}</p>
      <div>
        <Switch v-model="toTeam" :label="__('Also send to a selected audience')" :description="__('Pick places and designations in your area')" />
        <GeoPicker v-if="toTeam" v-model="geo" class="mt-3" />
      </div>
      <div class="sticky bottom-0 z-10 -mx-4 flex flex-wrap justify-end gap-2 px-4 pt-2" :class="[toTeam && 'border-t border-outline-gray-1 pt-3', isMobile ? 'bg-surface-base pb-[max(1rem,env(safe-area-inset-bottom))]' : 'bg-surface-elevation-1 sm:-mx-6 sm:px-6']">
        <p v-if="toTeam" class="mr-auto self-center text-p-sm max-md:basis-full md:min-w-0 md:flex-1" :class="!geo.places.length ? 'text-ink-gray-6' : reach ? 'text-ink-gray-7' : 'text-ink-red-6'" aria-live="polite">
          {{ !geo.places.length ? __('Pick at least one place') : reach === 1 ? __('1 person matches this selection') : reach ? __('{0} people match this selection', reach) : __('No one matches this audience. Change the place or designation.') }}
        </p>
        <Button v-if="!isMobile" variant="ghost" :label="__('Cancel')" @click="open = false" />
        <Button variant="solid" theme="gray" :size="isMobile ? 'lg' : 'sm'" :class="isMobile && 'w-full'" :label="__('Reshare')" :disabled="toTeam && !reach" :loading="busy" @click="toggle(true)" />
      </div>
    </div>
  </component>
</template>
