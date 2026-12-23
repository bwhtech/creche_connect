<script setup lang="ts">
import { ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import { errorText, isMobile, setSaved } from '../lib/store'
import { __ } from '../lib/translate'

const props = defineProps<{ thread: any }>()
const busy = ref(false)
async function toggle() {
  busy.value = true
  await setSaved(props.thread, !props.thread.saved).catch((e) => toast.error(errorText(e, __('Could not save'))))
  busy.value = false
}
</script>

<template>
  <Button
    variant="ghost"
    size="sm"
    :aria-label="thread.saved ? __('Remove from saved') : __('Save')"
    :tooltip="isMobile ? undefined : thread.saved ? __('Remove from saved') : __('Save')"
    :aria-pressed="thread.saved"
    :disabled="busy"
    @click="toggle"
  >
    <template #icon>
      <svg viewBox="0 0 24 24" class="size-4" :class="thread.saved ? 'text-ink-gray-9' : 'text-ink-gray-7'" :fill="thread.saved ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" aria-hidden="true">
        <path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z" />
      </svg>
    </template>
  </Button>
</template>
