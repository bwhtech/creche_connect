<script setup lang="ts">
import { ref } from 'vue'
import { Button, toast } from 'frappe-ui'
import { errorText, setSaved } from '../lib/store'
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
    :icon="thread.saved ? 'lucide-bookmark-check' : 'lucide-bookmark'"
    :aria-label="thread.saved ? __('Remove from saved') : __('Save')"
    :aria-pressed="thread.saved"
    :disabled="busy"
    @click="toggle"
  />
</template>
