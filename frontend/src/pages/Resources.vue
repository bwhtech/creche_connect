<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDropZone } from '@vueuse/core'
import { Badge, Button, Dialog, FormControl, PageHeader, PageHeaderBackButton, PageHeaderMobile, Switch, TextInput, toast, useFileUpload } from 'frappe-ui'
import FileViewer, { canView, fileKind } from '../components/FileViewer.vue'
import GeoPicker from '../components/GeoPicker.vue'
import AudienceChips from '../components/AudienceChips.vue'
import { __ } from '../lib/translate'
import { state, useMe, addResource, updateResource, deleteResource, setPinned, errorText, RESOURCE_KINDS, colorOf, isMobile } from '../lib/store'

const me = useMe()
const route = useRoute()
const router = useRouter()
const selected = computed(() => state.resources.find((r) => r.id === route.query.r && (isMobile.value || shown.value.includes(r))) || (isMobile.value ? null : shown.value[0]))
const find = ref('')
const shown = computed(() => state.resources.filter((r) => __(r.title).toLowerCase().includes(find.value.trim().toLowerCase())))
watch(() => route.query.r, (r) => r && !shown.value.some((x) => x.id === r) && (find.value = ''))
const pick = (r) => (isMobile.value && r ? router.push : router.replace)({ query: r ? { r: r.id } : {} })

const isFile = (url: string) => url.startsWith('/private/files/')
const isVideo = (url: string) => fileKind(url) === 'video'
const fileName = (url: string) => decodeURIComponent(url.split('/').pop())
const fileLabel = (f) => (f.label ? __(f.label) : null) || (isFile(f.url) ? fileName(f.url) : f.url.replace(/^https?:\/\//, ''))
const fileIcon = (f) => (!isFile(f.url) ? 'lucide-link' : isVideo(f.url) ? 'lucide-file-video' : 'lucide-file-text')
const kindOf = (r) => ({ ...RESOURCE_KINDS[r.kind], ...colorOf(RESOURCE_KINDS[r.kind].color) })
const viewing = ref(null)
const viewable = (f) => isFile(f.url) && canView(f.url)
const view = (f) => (viewing.value = { url: f.url, name: fileLabel(f) })
const filesCount = (r) => (r.files.length === 1 ? __('{0} file', r.files.length) : __('{0} files', r.files.length))

const showNew = ref(false)
const editing = ref(null)
const blankForm = () => ({ title: '', kind: 'Document', description: '', files: [], places: [], designations: [] })
const form = ref(blankForm())
const link = ref('')
const saving = ref(false)
const restricted = ref(false)
const { upload, isUploading, progress } = useFileUpload()
const picker = ref<HTMLInputElement>()
const linking = ref(false)
const zone = ref<HTMLElement>()
const SOURCES = [
  { label: __('My device'), icon: 'lucide-monitor', go: () => picker.value?.click() },
  { label: __('Link'), icon: 'lucide-link', go: () => (linking.value = true) },
]

async function uploadFiles(files: FileList | File[] | null | undefined) {
  const list = [...(files ?? [])]
  if (picker.value) picker.value.value = ''
  for (const file of list) {
    try {
      addFile((await upload(file, { private: true })).file_url)
    } catch (e) {
      toast.error(errorText(e, __('Could not upload {0}', file.name)))
    }
  }
}
const { isOverDropZone } = useDropZone(zone, { onDrop: uploadFiles, multiple: true })
const guessKind = (url: string) => (!isFile(url) ? 'Link' : isVideo(url) ? 'Video' : 'Document')

function addFile(url: string) {
  form.value.files.push({ label: '', url })
}
function addLink() {
  if (!link.value.trim()) return
  addFile(link.value.trim())
  link.value = ''
  linking.value = false
}
function openNew() {
  editing.value = null
  form.value = blankForm()
  restricted.value = false
  linking.value = false
  link.value = ''
  showNew.value = true
}
function openEdit(r) {
  editing.value = r
  form.value = { title: r.title, kind: r.kind, description: r.description || '', files: r.files.map(({ label, url }) => ({ label, url })), places: [...r.places], designations: [...r.designations] }
  restricted.value = !!r.places.length
  linking.value = false
  link.value = ''
  showNew.value = true
}
const tried = ref(false)
watch(showNew, () => (tried.value = false))
async function save() {
  addLink()
  const missing =
    !form.value.title.trim() || !form.value.files.length
      ? __('Add a title and at least one file or link')
      : restricted.value && !form.value.places.length && __('Pick at least one place, or turn off the limit')
  if (missing) {
    if (isMobile.value) return toast.error(missing)
    tried.value = true
    await nextTick()
    const first = document.querySelector<HTMLElement>('[role=dialog] :is(input:invalid, [role=alert])')
    first?.scrollIntoView({ block: 'center' })
    return first?.focus()
  }
  if (!restricted.value) Object.assign(form.value, { places: [], designations: [] })
  if (form.value.kind !== 'Course') form.value.kind = guessKind(form.value.files[0].url)
  saving.value = true
  try {
    if (editing.value) await updateResource(editing.value, { ...form.value })
    else pick(await addResource({ ...form.value }))
    showNew.value = false
    toast.success(editing.value ? __('Resource updated') : __('Resource added'))
  } catch (e) {
    toast.error(errorText(e, editing.value ? __('Could not update the resource') : __('Could not add the resource')))
  } finally {
    saving.value = false
  }
}
const confirmingDelete = ref(false)
const deleteActions = [
  { label: __('Cancel'), onClick: ({ close }) => close() },
  { label: __('Delete'), variant: 'solid', theme: 'red', onClick: remove },
]
async function remove({ close }) {
  try {
    await deleteResource(editing.value)
    close()
    showNew.value = false
    pick(null)
    toast.success(__('Resource deleted'))
  } catch (e) {
    toast.error(errorText(e, __('Could not delete the resource')))
  }
}
function togglePin(r, pinned: boolean) {
  setPinned(r, pinned).catch(() => {
    r.pinned = !pinned
    toast.error(__('Could not update the resource'))
  })
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeaderMobile v-if="isMobile && selected" :title="__(selected.title)">
      <template #prefix><PageHeaderBackButton :fallback-route="{ path: '/resources' }" /></template>
      <template v-if="me.admin" #suffix>
        <Button icon="lucide-pencil" :aria-label="__('Edit resource')" variant="ghost" @click="openEdit(selected)" />
      </template>
    </PageHeaderMobile>
    <PageHeader v-else class="max-sm:px-4">
      <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('Resources') }}</h1>
      <Button v-if="me.admin" class="ml-auto" variant="solid" theme="gray" icon-left="lucide-plus" :label="isMobile ? __('Add') : __('Add resource')" @click="openNew" />
    </PageHeader>

    <div class="flex min-h-0 flex-1">
      <aside v-if="!isMobile || !selected" class="space-y-0.5 overflow-y-auto p-2 max-md:px-4 max-md:pt-3 md:w-[18rem] md:shrink-0 md:border-r md:border-outline-gray-1" :class="isMobile && 'flex-1'">
        <TextInput v-if="state.resources.length > 6" v-model="find" class="mb-2" :size="isMobile ? 'lg' : 'sm'" :placeholder="__('Search resources')" :aria-label="__('Search resources')">
          <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
        </TextInput>
        <button
          v-for="r in shown"
          :key="r.id"
          class="flex w-full items-center gap-3 rounded-4 px-2 py-2 text-left"
          :aria-current="selected?.id === r.id || undefined"
          :class="[selected?.id === r.id ? 'bg-surface-gray-3' : 'hover:bg-surface-gray-1 active:bg-surface-gray-2', 'max-md:-mx-2 max-md:w-[calc(100%+1rem)]']"
          @click="pick(r)"
        >
          <span class="inline-flex size-8 shrink-0 items-center justify-center rounded-5" :class="[kindOf(r).soft, kindOf(r).ink]">
            <span :class="kindOf(r).icon" class="size-4" aria-hidden="true" />
          </span>
          <div class="min-w-0 flex-1">
            <div class="truncate text-base text-ink-gray-8">{{ __(r.title) }}</div>
            <div class="truncate text-xs text-ink-gray-6">{{ kindOf(r).label }}<template v-if="r.files.length > 1"> · {{ filesCount(r) }}</template></div>
          </div>
          <span v-if="isMobile" class="lucide-chevron-right size-4 shrink-0 text-ink-gray-4" aria-hidden="true" />
        </button>
        <p v-if="!state.resources.length" class="px-2 py-10 text-center text-p-sm text-ink-gray-6">{{ __('No resources yet.') }}</p>
        <p v-else-if="!shown.length" class="px-2 py-10 text-center text-p-sm text-ink-gray-6">{{ __('No resources match.') }}</p>
      </aside>

      <div v-if="selected" class="min-w-0 flex-1 overflow-y-auto">
        <div class="mx-auto max-w-[720px] px-4 pt-6 pb-20 sm:px-6 md:pt-8">
          <div class="flex items-start gap-3">
            <span class="inline-flex size-10 shrink-0 items-center justify-center rounded-5" :class="[kindOf(selected).soft, kindOf(selected).ink]">
              <span :class="kindOf(selected).icon" class="size-5" aria-hidden="true" />
            </span>
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2">
                <h2 class="text-xl font-semibold text-ink-gray-9">{{ __(selected.title) }}</h2>
                <Badge class="max-md:hidden" :label="kindOf(selected).label" :theme="kindOf(selected).color" variant="subtle" size="sm" />
              </div>
              <p v-if="selected.description" class="mt-1 text-p-sm text-ink-gray-6">{{ __(selected.description) }}</p>
              <AudienceChips v-if="me.admin && selected.places.length" :geo="selected" class="mt-2 text-sm text-ink-gray-6" />
            </div>
            <template v-if="me.admin && !isMobile">
              <Switch :model-value="selected.pinned" :label="__('Pinned')" @update:model-value="togglePin(selected, $event)" />
              <Button icon="lucide-pencil" :aria-label="__('Edit resource')" variant="ghost" @click="openEdit(selected)" />
            </template>
          </div>
          <div v-if="selected.files.length > 1" class="mt-6 text-sm text-ink-gray-6">{{ filesCount(selected) }}</div>
          <div class="mt-6 divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-1 p-1" :class="selected.files.length > 1 && '!mt-2'">
            <a
              v-for="(f, i) in selected.files"
              :key="f.url + i"
              :href="f.url"
              target="_blank"
              rel="noopener"
              class="flex items-center gap-3 rounded-4 px-3 py-2.5 hover:bg-surface-gray-1 active:bg-surface-gray-2"
              @click.exact="viewable(f) && ($event.preventDefault(), view(f))"
            >
              <span v-if="selected.files.length > 1" class="w-4 shrink-0 text-right text-xs text-ink-gray-6 tabular-nums">{{ i + 1 }}</span>
              <span :class="fileIcon(f)" class="size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
              <span class="min-w-0 flex-1 truncate text-base text-ink-gray-8" :title="fileLabel(f)">{{ fileLabel(f) }}</span>
              <span :class="viewable(f) ? 'lucide-eye' : 'lucide-arrow-up-right'" class="size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
            </a>
          </div>
        </div>
      </div>
    </div>

    <Dialog v-model:open="showNew" :title="editing ? __('Edit resource') : __('Add resource')">
      <div class="-mx-4 max-h-[70dvh] space-y-4 overflow-y-auto overscroll-contain px-4 sm:-mx-6 sm:px-6">
        <FormControl v-model="form.title" :label="__('Title')" required :error="tried && !form.title.trim() ? __('Add a title') : undefined" />
        <FormControl v-model="form.description" :label="__('Short description')" :placeholder="__('Optional')" />
        <div>
          <div class="mb-1.5 text-xs text-ink-gray-6">{{ __('Files and links') }}<span class="ml-1 text-ink-red-6 max-md:hidden" aria-hidden="true">*</span></div>
          <div v-if="form.files.length" class="mb-2 divide-y divide-outline-gray-1 rounded-4 border border-outline-gray-2">
            <div v-for="(f, i) in form.files" :key="f.url + i" class="flex items-center gap-2 px-2 py-1.5">
              <span :class="fileIcon(f)" class="size-4 shrink-0 text-ink-gray-6" aria-hidden="true" />
              <TextInput v-model="f.label" class="min-w-0 flex-1" variant="ghost" :placeholder="fileLabel({ url: f.url })" :aria-label="__('File name')" />
              <Button size="sm" variant="ghost" icon="lucide-x" :aria-label="__('Remove file')" @click="form.files.splice(i, 1)" />
            </div>
          </div>
          <div
            class="rounded-4 border border-dashed px-3 py-6 text-center transition-colors"
            ref="zone"
            :class="isOverDropZone ? 'border-outline-gray-4 bg-surface-gray-2' : 'border-outline-gray-3'"
          >
            <div v-if="linking" class="flex gap-2">
              <TextInput v-model="link" class="flex-1" placeholder="https://" :aria-label="__('Link')" autofocus @keydown.enter="addLink" />
              <Button variant="solid" theme="gray" :label="__('Add link')" @click="addLink" />
              <Button icon="lucide-x" :aria-label="__('Cancel link')" @click="linking = false; link = ''" />
            </div>
            <template v-else>
              <p class="text-p-sm text-ink-gray-6">{{ isUploading ? __('Uploading {0}%…', progress) : __('Drag and drop files here or add from') }}</p>
              <div class="mt-4 flex justify-center gap-8">
                <button
                  v-for="s in SOURCES"
                  :key="s.label"
                  type="button"
                  class="group flex flex-col items-center gap-1.5 text-sm text-ink-gray-7"
                  :disabled="isUploading"
                  @click="s.go"
                >
                  <span class="inline-flex size-10 items-center justify-center rounded-full bg-surface-gray-2 group-hover:bg-surface-gray-3">
                    <span :class="s.icon" class="size-5 text-ink-gray-7" aria-hidden="true" />
                  </span>
                  {{ s.label }}
                </button>
              </div>
            </template>
            <input ref="picker" type="file" multiple class="hidden" @change="uploadFiles(picker?.files)" />
          </div>
          <p v-if="tried && !form.files.length" class="mt-1.5 text-p-sm text-ink-red-6" role="alert">{{ __('Add at least one file or link') }}</p>
        </div>
        <div>
          <Switch v-model="restricted" :label="__('Only some places and designations')" :description="__('Leave off to show it to every member')" />
          <GeoPicker v-if="restricted" v-model="form" class="mt-3" :error="tried && !form.places.length ? __('Pick at least one place, or turn off the limit') : undefined" />
        </div>
        <div class="sticky bottom-0 flex justify-end gap-2 bg-surface-elevation-1 pt-2">
          <Button v-if="editing" class="mr-auto" theme="red" icon-left="lucide-trash-2" :label="__('Delete')" @click="confirmingDelete = true" />
          <Button :variant="isMobile ? 'subtle' : 'ghost'" :label="__('Cancel')" @click="showNew = false" />
          <Button variant="solid" theme="gray" :label="editing ? __('Save') : __('Add')" :loading="saving" :disabled="isUploading" @click="save" />
        </div>
      </div>
    </Dialog>

    <Dialog
      v-model:open="confirmingDelete"
      :title="__('Delete this resource?')"
      :message="__('It will be removed from the resources list and the sidebar.')"
      icon="lucide-trash-2"
      theme="red"
      :actions="deleteActions"
    />
    <FileViewer :file="viewing" @close="viewing = null" />
  </div>
</template>
