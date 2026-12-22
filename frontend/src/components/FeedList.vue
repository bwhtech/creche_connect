<script setup lang="ts">
import { Button, Skeleton } from 'frappe-ui'
import ThreadCard from './ThreadCard.vue'
import StatusPage from './StatusPage.vue'
import { __ } from '../lib/translate'

defineProps<{ rows: any[]; loading: boolean }>()
const EMPTY = {
  unread: { icon: 'lucide-check-check', title: __("You're all caught up"), text: __('No unread threads.') },
  ack: { icon: 'lucide-badge-check', title: __('Nothing to acknowledge'), text: __("You've acknowledged everything sent to you.") },
  mentions: { icon: 'lucide-at-sign', title: __('No mentions yet'), text: __('When someone @mentions you, it shows here.') },
  mine: { icon: 'lucide-send', title: __('No posts yet'), text: __('Threads you post show here.') },
  saved: { icon: 'lucide-bookmark', title: __('Nothing saved yet'), text: __('Tap the bookmark on a thread to keep it here.') },
}
const NOTHING = { icon: 'lucide-inbox', title: __('Nothing here'), text: __('No threads match this view yet.') }
</script>

<template>
  <div v-if="loading" class="border-outline-gray-1 max-md:border-t">
    <div v-for="i in 4" :key="i" class="border-b border-outline-gray-1 p-4 md:flex md:gap-2.5">
      <div class="flex items-center gap-2.5 md:contents">
        <Skeleton class="size-10 shrink-0 rounded-full" />
        <Skeleton class="h-3 w-1/3 md:hidden" />
      </div>
      <div class="flex-1 space-y-2.5 max-md:mt-3">
        <Skeleton class="h-3 w-1/3 max-md:hidden" />
        <Skeleton class="h-4 w-2/3" />
        <Skeleton class="h-3 w-full" />
      </div>
    </div>
  </div>

  <div v-else-if="rows.length" class="border-outline-gray-1 max-md:border-t">
    <div v-for="(t, index) in rows" :key="t.id" class="border-b border-outline-gray-1 md:py-1">
      <ThreadCard :thread="t" :first="index === 0" />
    </div>
  </div>

  <div v-else class="py-10 md:rounded-5 md:border md:border-dashed md:border-outline-gray-2 md:py-20">
    <StatusPage v-bind="EMPTY[$route.query.filter as string] ?? NOTHING">
      <Button v-if="Object.keys($route.query).length" :label="__('Show all threads')" route="/" class="mt-2" />
    </StatusPage>
  </div>
</template>
