<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { Avatar, Button, Dropdown, Tooltip, toast } from 'frappe-ui'
import Reactions from './Reactions.vue'
import EditHistory from './EditHistory.vue'
import { __ } from '../lib/translate'
import { canDelete, isAuthor, errorText, isBlank, isUploading, online, updateMessage, userById, when, withPreviews } from '../lib/store'

const RichEditor = defineAsyncComponent(() => import('./RichEditor.vue'))
const props = defineProps<{ message: any; people: () => any[]; compact?: boolean }>()
const emit = defineEmits<{ delete: [] }>()
const author = computed(() => userById(props.message.authorId))
const body = computed(() => withPreviews(props.message.body))
const draft = ref<string | null>(null)
const saving = ref(false)
const showHistory = ref(false)
const menu = computed(() => [
  isAuthor(props.message.authorId) && { label: __('Edit'), icon: 'lucide-pencil', disabled: !online.value, onClick: () => (draft.value = props.message.body) },
  props.message.editedAt && { label: __('Edit history'), icon: 'lucide-history', onClick: () => (showHistory.value = true) },
  canDelete(props.message.authorId) && { label: __('Delete'), icon: 'lucide-trash-2', theme: 'red', disabled: !online.value, onClick: () => emit('delete') },
].filter(Boolean))
async function save() {
  saving.value = true
  try {
    await updateMessage(props.message, 'CrecheConnect Reply', draft.value!)
    draft.value = null
  } catch (e) {
    toast.error(errorText(e, __('Could not save your changes')))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="group flex gap-3 rounded-4 px-2" :class="compact ? 'py-1' : 'pt-3 pb-1'">
    <div class="w-8 shrink-0">
      <RouterLink v-if="!compact" :to="`/people/${message.authorId}`" class="block rounded-full active:opacity-70" tabindex="-1" aria-hidden="true"><Avatar :label="author.name" :image="author.image" size="lg" /></RouterLink>
      <span v-else class="invisible block pt-0.5 text-2xs text-ink-gray-6 tabular-nums group-hover:visible max-md:visible">
        {{ when(message.at).format('HH:mm') }}
      </span>
    </div>
    <div class="min-w-0 flex-1">
      <div v-if="!compact">
        <RouterLink :to="`/people/${message.authorId}`" class="block w-fit max-w-full truncate text-sm font-medium text-ink-gray-9 hover:underline active:opacity-70">{{ author.name }}</RouterLink>
        <div class="flex min-w-0 items-center gap-1 text-xs text-ink-gray-6">
          <span v-if="author.title" class="truncate">{{ author.title }} ·</span>
          <Tooltip :text="when(message.at).format('DD MMM YYYY, h:mm A')">
            <span class="shrink-0">{{ when(message.at).fromNow() }}</span>
          </Tooltip>
        </div>
      </div>
      <div v-if="draft !== null" class="mt-1.5">
        <div class="rounded-4 border border-outline-gray-2 bg-surface-base">
          <RichEditor v-model="draft" :people="people" content-class="rich max-h-60 min-h-[3.5rem] overflow-y-auto px-3 py-2 text-p-base text-ink-gray-8" />
        </div>
        <div class="mt-2 flex justify-end gap-2">
          <Button :label="__('Cancel')" @click="draft = null" />
          <Button variant="solid" theme="gray" :label="__('Save')" :disabled="isBlank(draft) || isUploading(draft) || !online" :loading="saving" @click="save" />
        </div>
      </div>
      <template v-else>
        <div class="rich mt-0.5 text-p-base text-ink-gray-8 max-md:text-p-md" v-html="body" />
        <Tooltip v-if="message.editedAt" :text="__('Edited {0}', when(message.editedAt).format('DD MMM YYYY, h:mm A'))">
          <span class="text-xs text-ink-gray-6">{{ __('(edited)') }}</span>
        </Tooltip>
      </template>
      <fieldset :disabled="!online" class="mt-1.5 -ml-1.5 disabled:opacity-50">
        <Reactions :target="message" doctype="CrecheConnect Reply" />
      </fieldset>
    </div>
    <Dropdown
      v-if="menu.length && draft === null"
      :options="menu"
      align="end"
      :button="{ icon: 'lucide-ellipsis', variant: 'ghost', size: 'sm', 'aria-label': __('Reply actions') }"
      class="-mr-1.5 shrink-0 self-start"
    />
    <EditHistory v-if="showHistory" v-model:open="showHistory" doctype="CrecheConnect Reply" :name="message.id" />
  </div>
</template>
