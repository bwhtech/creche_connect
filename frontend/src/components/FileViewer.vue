<script lang="ts">
import { isMobile } from '../lib/store'

const KINDS = { pdf: /\.pdf$/i, image: /\.(png|jpe?g|gif|webp)$/i, video: /\.(mp4|mov|webm|m4v)$/i, docx: /\.docx$/i }
export const fileKind = (url: string) => (Object.keys(KINDS) as (keyof typeof KINDS)[]).find((k) => KINDS[k].test(url)) ?? 'other'
export const canView = (url: string) => !['other', isMobile.value && 'pdf'].includes(fileKind(url))
</script>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { onKeyStroke } from '@vueuse/core'
import { Button, LoadingIndicator } from 'frappe-ui'

const props = defineProps<{ file: { url: string; name: string; kind?: 'image' } | null }>()
const emit = defineEmits<{ close: [] }>()

const sameOrigin = (url: string) => new URL(url, location.href).origin === location.origin
const kind = computed(() => {
  if (!props.file) return null
  const k = props.file.kind ?? fileKind(props.file.url)
  return ['pdf', 'docx'].includes(k) && !sameOrigin(props.file.url) ? 'other' : k
})

const docxEl = ref<HTMLElement | null>(null)
const loading = ref(false)
const failed = ref(false)

watch(docxEl, async (el) => {
  if (!el || !props.file) return
  loading.value = true
  failed.value = false
  try {
    const [{ renderAsync }, { default: DOMPurify }, blob] = await Promise.all([
      import('docx-preview'),
      import('dompurify'),
      fetch(props.file.url).then((r) => r.blob()),
    ])
    const draft = document.createElement('div')
    await renderAsync(blob, draft, undefined, { inWrapper: true, renderAltChunks: false, ignoreFonts: true, ignoreWidth: isMobile.value, ignoreHeight: isMobile.value })
    el.innerHTML = DOMPurify.sanitize(draft.innerHTML, { FORCE_BODY: true })
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
})

onKeyStroke('Escape', () => props.file && emit('close'))

const closeButton = ref()
let opener: HTMLElement | null = null
let back: { destroy: () => void; onclose: () => void } | undefined
const trap = async (open: boolean) => {
  if (open) opener = document.activeElement as HTMLElement
  document.getElementById('app')!.inert = open
  back?.destroy()
  back = undefined
  if (!open) return opener?.focus()
  if ('CloseWatcher' in window) {
    back = new (window as any).CloseWatcher()
    back!.onclose = () => emit('close')
  }
  await nextTick()
  closeButton.value?.$el?.focus()
}
watch(() => !!props.file, trap, { immediate: true })
onBeforeUnmount(() => props.file && trap(false))
</script>

<template>
  <Teleport to="body">
    <Transition appear enter-active-class="transition-opacity duration-200 ease-out" leave-active-class="transition-opacity duration-150 ease-out" enter-from-class="opacity-0" leave-to-class="opacity-0">
    <div v-if="file" class="fixed inset-0 z-50 flex flex-col bg-surface-gray-2" role="dialog" aria-modal="true" :aria-label="file.name">
      <div class="flex shrink-0 items-center gap-2 border-b border-outline-gray-1 bg-surface-base px-4 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))]">
        <Button ref="closeButton" variant="ghost" icon="lucide-x" class="-ml-2" :aria-label="__('Close')" @click="emit('close')" />
        <span class="min-w-0 flex-1 truncate text-base font-medium text-ink-gray-8">{{ file.name }}</span>
        <Button :href="file.url" :download="file.name" icon-left="lucide-download" :label="__('Download')" />
      </div>
      <div class="flex min-h-0 flex-1 overflow-auto pb-[env(safe-area-inset-bottom)]">
        <iframe v-if="kind === 'pdf'" :src="file.url" :title="file.name" class="size-full bg-surface-base" />
        <img v-else-if="kind === 'image'" :src="file.url" :alt="file.name" class="m-auto max-h-full max-w-full object-contain" />
        <video v-else-if="kind === 'video'" :src="file.url" controls class="m-auto max-h-full max-w-full" />
        <div v-else-if="kind === 'docx'" class="relative w-full">
          <LoadingIndicator v-if="loading" class="absolute left-1/2 top-10 size-5 text-ink-gray-6" />
          <p v-if="failed" class="p-10 text-center text-p-base text-ink-gray-6">{{ __('Could not open this document. Use Download.') }}</p>
          <div ref="docxEl" class="docx-view" />
        </div>
        <p v-else class="m-auto p-6 text-center text-p-base text-ink-gray-6">{{ __("This file can't be shown here. Use Download.") }}</p>
      </div>
    </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.docx-view :deep(.docx-wrapper) {
  background: transparent;
  padding: 24px 12px;
}
.docx-view :deep(.docx-wrapper > section.docx) {
  max-width: 100%;
  margin-bottom: 16px;
  box-shadow: 0 1px 4px rgb(0 0 0 / 0.12);
}
@media (max-width: 767px) {
  .docx-view :deep(.docx-wrapper > section.docx) {
    padding: 24px 20px !important;
  }
}
</style>
