<script setup lang="ts">
import { Editor, EditorContent } from 'frappe-ui/editor'
import { editorKit } from '../lib/editor'

const props = defineProps<{ people: () => any[]; contentClass: string; placeholder?: string; autofocus?: boolean }>()
const model = defineModel<string>()
const kit = editorKit(props.people)
</script>

<template>
  <Editor v-slot="{ editor }" v-model="model" :extensions="kit" :placeholder="placeholder" :autofocus="autofocus">
    <EditorContent :class="contentClass" />
    <slot :editor="editor" />
  </Editor>
</template>
