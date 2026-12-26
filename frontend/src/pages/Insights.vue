<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Button, FormControl, PageHeader, PageHeaderBackButton, Skeleton, TabButtons, Tooltip, toast, useCall } from 'frappe-ui'
import { __ } from '../lib/translate'
import { useMe, tagById, colorOf, errorText, placeById, isMobile } from '../lib/store'
import StatusPage from '../components/StatusPage.vue'

const AreaChart = defineAsyncComponent(() => import('frappe-ui/charts').then((charts) => charts.AreaChart))
const BarChart = defineAsyncComponent(() => import('frappe-ui/charts').then((charts) => charts.BarChart))

const me = useMe()
const RANGES = [
  { label: __('7 days'), value: '7d' },
  { label: __('30 days'), value: '30d' },
  { label: __('90 days'), value: '90d' },
]
const range = ref('30d')
const insights = useCall<any>({
  url: '/api/v2/method/creche_connect.insights.get_insights',
  params: () => ({ period: range.value }),
  immediate: me.value.admin,
  refetch: true,
  onError: (e) => toast.error(errorText(e, __('Could not load insights'))),
})
const data = computed(() => insights.data)
const wholeNumbers = computed(() => (isMobile.value ? undefined : { echartOptions: { minInterval: 1 } }))
const levelDates = computed(() => (isMobile.value ? undefined : { echartOptions: { axisLabel: { rotate: 0, hideOverlap: true } } }))

const TILES = [
  ['JK', __('Jammu & Kashmir'), 3, 0],
  ['PB', __('Punjab'), 2, 1], ['HP', __('Himachal Pradesh'), 3, 1], ['UK', __('Uttarakhand'), 4, 1],
  ['RJ', __('Rajasthan'), 1, 2], ['HR', __('Haryana'), 2, 2], ['UP', __('Uttar Pradesh'), 3, 2], ['BR', __('Bihar'), 4, 2], ['SK', __('Sikkim'), 5, 2], ['AS', __('Assam'), 6, 2], ['AR', __('Arunachal Pradesh'), 7, 2],
  ['GJ', __('Gujarat'), 0, 3], ['MP', __('Madhya Pradesh'), 1, 3], ['CG', __('Chhattisgarh'), 2, 3], ['JH', __('Jharkhand'), 3, 3], ['WB', __('West Bengal'), 4, 3], ['ML', __('Meghalaya'), 5, 3], ['NL', __('Nagaland'), 6, 3],
  ['MH', __('Maharashtra'), 1, 4], ['TS', __('Telangana'), 2, 4], ['OD', __('Odisha'), 3, 4], ['TR', __('Tripura'), 5, 4], ['MN', __('Manipur'), 6, 4],
  ['GA', __('Goa'), 0, 5], ['KA', __('Karnataka'), 1, 5], ['AP', __('Andhra Pradesh'), 2, 5], ['MZ', __('Mizoram'), 5, 5],
  ['KL', __('Kerala'), 1, 6], ['TN', __('Tamil Nadu'), 2, 6],
] as const
const stateName = (code: string) => placeById(code)?.name ?? code

const nf = new Intl.NumberFormat('en-IN')
const pct = (n: number) => `${Math.round(n * 100)}%`

const stateByCode = computed(() => data.value?.states ?? {})
const states = computed(() =>
  Object.entries(stateByCode.value)
    .map(([code, s]: [string, any]) => ({ code, ...s }))
    .sort((a, b) => b.reach - a.reach),
)

const kpis = computed(() => {
  const k = data.value.kpis
  const p = data.value.previous
  const delta = (key: string, count = false) => {
    if (p[key] == null || (count && !p[key])) return null
    const d = k[key] - p[key]
    const few = count && p[key] < 20
    const change = few ? d : Math.round((count ? d / p[key] : d) * 100)
    const size = Math.abs(change)
    let text: string
    if (!change) text = __('No change')
    else if (few) text = change > 0 ? __('{0} more', size) : __('{0} fewer', size)
    else if (count) text = change > 0 ? __('{0} higher', `${size}%`) : __('{0} lower', `${size}%`)
    else text = change > 0 ? __('{0} points higher', size) : __('{0} points lower', size)
    return { sign: Math.sign(change), text }
  }
  return [
    { label: __('Threads started'), value: nf.format(k.threads), delta: delta('threads', true) },
    { label: __('People reached'), value: nf.format(k.reached), delta: delta('reached', true) },
    { label: __('Seen rate'), value: pct(k.seenRate), delta: delta('seenRate') },
    k.ackDue
      ? { label: __('Acknowledged'), value: pct(k.ackRate), delta: p.ackDue ? delta('ackRate') : null }
      : { label: __('Acknowledged'), value: '—', delta: null, note: __('No one was asked') },
    { label: __('Reactions'), value: nf.format(k.reactions), delta: delta('reactions', true) },
  ]
})

const METRICS = [
  { label: __('Seen rate'), value: 'seenRate', fmt: pct },
  { label: __('People reached'), value: 'reach', fmt: nf.format },
  { label: __('Reactions'), value: 'reactions', fmt: nf.format },
]
const metric = ref('seenRate')
const metricDef = computed(() => METRICS.find((m) => m.value === metric.value))
// One hue, light to dark. Literal classes so Tailwind keeps them.
const STEPS = ['bg-surface-blue-2', 'bg-surface-blue-3', 'bg-surface-blue-4', 'bg-surface-blue-5', 'bg-surface-blue-6']
const extent = computed(() => {
  if (metric.value === 'seenRate') return [0, 1]
  const vals = states.value.map((s) => s[metric.value]).filter(Boolean)
  return vals.length ? [Math.min(...vals), Math.max(...vals)] : [0, 0]
})
const stepFor = (v: number) => {
  if (!v) return 'border border-outline-gray-3 bg-surface-gray-2'
  const [lo, hi] = extent.value
  const i = hi === lo ? 4 : Math.min(4, Math.floor(((v - lo) / (hi - lo)) * 5))
  return STEPS[i]
}
const legendStops = computed(() => extent.value.map((v) => metricDef.value.fmt(v)))

const picked = ref('')
const selected = computed(() => (stateByCode.value[picked.value] ? picked.value : states.value[0]?.code))
const sel = computed(() => stateByCode.value[selected.value])
const districts = computed(() => data.value?.districts[selected.value] ?? [])
const maxDistrict = computed(() => Math.max(1, ...districts.value.map((d) => d.reach)))

const topics = computed(() => data.value.topics.map((t) => ({ topic: __(t.tag), Reactions: t.reactions })))
const stateBars = computed(() =>
  states.value.map((s) => ({ state: stateName(s.code), Reached: s.reach, Seen: Math.round(s.reach * s.seenRate) })),
)
const maxDesignation = computed(() => Math.max(1, ...data.value.designations.map((d) => d.people)))
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader>
      <PageHeaderBackButton v-if="isMobile" class="-ml-2" :fallback-route="{ path: '/you' }" />
      <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('Insights') }}</h1>
      <div v-if="me.admin" class="ml-auto">
        <TabButtons v-model="range" :options="RANGES" />
      </div>
    </PageHeader>

    <StatusPage v-if="!me.admin" icon="lucide-lock" :title="__('Insights are for admins')">
      <Button :label="__('Back to feed')" route="/" class="mt-2" />
    </StatusPage>

    <StatusPage v-else-if="!data && insights.error" icon="lucide-wifi-off" :title="__('Could not load insights')" :text="__('Check your connection and try again.')">
      <Button :label="__('Try again')" class="mt-2" :loading="insights.loading" @click="insights.reload()" />
    </StatusPage>

    <div v-else-if="!data" data-testid="insights-loading-skeleton" class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-6xl space-y-6 px-3 pt-6 pb-20 sm:px-6">
        <div class="grid grid-cols-2 divide-outline-gray-1 rounded-5 border border-outline-gray-1 sm:grid-cols-5 sm:divide-x">
          <div v-for="i in 5" :key="i" class="space-y-2 px-5 py-4 max-sm:last:col-span-2">
            <Skeleton class="h-3 w-24" />
            <Skeleton class="h-8 w-16" />
            <Skeleton class="h-3 w-20" />
          </div>
        </div>
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <div class="rounded-5 border border-outline-gray-1 p-5">
            <Skeleton class="h-6 w-48" />
            <Skeleton class="mt-2 h-4 w-72 max-w-full" />
            <div class="mt-6 grid grid-cols-8 gap-1.5">
              <Skeleton v-for="i in 32" :key="i" class="aspect-square rounded-4" />
            </div>
          </div>
          <div class="rounded-5 border border-outline-gray-1 p-5">
            <Skeleton class="h-6 w-40" />
            <Skeleton v-for="i in 5" :key="i" class="mt-5 h-4 w-full" />
          </div>
        </div>
        <div class="rounded-5 border border-outline-gray-1 p-5">
          <Skeleton class="h-6 w-36" />
          <Skeleton class="mt-2 h-4 w-72 max-w-full" />
          <Skeleton class="mt-5 h-64 w-full" />
        </div>
      </div>
    </div>

    <div v-else class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-6xl space-y-6 px-3 pt-6 pb-20 sm:px-6">
        <div class="grid grid-cols-2 divide-outline-gray-1 rounded-5 border border-outline-gray-1 sm:grid-cols-5 sm:divide-x">
          <div v-for="k in kpis" :key="k.label" class="px-4 py-2.5 sm:px-5 sm:py-4 max-sm:last-of-type:col-span-2 max-sm:last-of-type:flex max-sm:last-of-type:flex-wrap max-sm:last-of-type:items-baseline max-sm:last-of-type:gap-x-3 max-sm:last-of-type:[&>*]:mt-0">
            <div class="text-sm text-ink-gray-6">{{ k.label }}</div>
            <div class="mt-1.5 text-3xl font-semibold text-ink-gray-9 tabular-nums">{{ k.value }}</div>
            <div v-if="k.delta" class="mt-1 flex items-center gap-1 text-xs text-ink-gray-6 tabular-nums">
              <span :class="!k.delta.sign ? 'lucide-minus' : k.delta.sign > 0 ? 'lucide-trending-up' : 'lucide-trending-down'" class="size-3.5" aria-hidden="true" />
              {{ k.delta.text }}
            </div>
            <div v-else-if="k.note" class="mt-1 text-xs text-ink-gray-6">{{ k.note }}</div>
          </div>
          <p class="col-span-2 border-t border-outline-gray-1 px-4 py-3 text-xs sm:px-5 text-ink-gray-6 sm:col-span-5 sm:!border-l-0">{{ __('Changes compare with the previous {0} days. Seen rate: people reached who opened the thread. Acknowledged: people asked to acknowledge who did.', parseInt(range)) }}</p>
        </div>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <section class="rounded-5 border border-outline-gray-1 p-5">
            <div class="flex flex-wrap items-start gap-3">
              <div class="md:min-w-0 md:flex-1">
                <h2 class="text-lg-semibold text-ink-gray-9">{{ __('Reach across India') }}</h2>
                <p class="mt-0.5 text-sm md:text-balance text-ink-gray-6">{{ __('One tile per state. Pick a state to see its districts.') }}</p>
              </div>
              <TabButtons v-model="metric" class="shrink-0 sm:ml-auto" :options="METRICS" />
            </div>

            <div class="mt-6 grid grid-cols-8 gap-1.5" role="group" :aria-label="__('Map of program states')">
              <template v-for="[code, name, col, row] in TILES" :key="code">
                <Tooltip
                  v-if="stateByCode[code]"
                  :text="`${name}: ${metricDef.fmt(stateByCode[code][metric])}`"
                >
                  <button
                    type="button"
                    class="flex aspect-square flex-col items-center justify-center rounded-4 text-ink-gray-9 transition-transform hover:scale-105"
                    :class="[stepFor(stateByCode[code][metric]), selected === code && 'ring-2 ring-outline-gray-9 ring-offset-2 ring-offset-surface-base']"
                    :style="{ gridColumnStart: col + 1, gridRowStart: row + 1 }"
                    :aria-pressed="selected === code"
                    :aria-label="`${name}, ${metricDef.fmt(stateByCode[code][metric])}`"
                    @click="picked = code"
                  >
                    <span class="text-sm-semibold">{{ code }}</span>
                    <span class="text-2xs tabular-nums">{{ metricDef.fmt(stateByCode[code][metric]) }}</span>
                  </button>
                </Tooltip>
                <div
                  v-else-if="placeById(code)"
                  class="flex aspect-square flex-col items-center justify-center rounded-4 border border-outline-gray-3 bg-surface-gray-2 text-ink-gray-7"
                  :style="{ gridColumnStart: col + 1, gridRowStart: row + 1 }"
                  :title="__('{0}: no reach in this period', name)"
                >
                  <span class="text-sm-semibold">{{ code }}</span>
                  <span class="text-2xs">{{ __('No reach') }}</span>
                </div>
                <div
                  v-else
                  class="flex aspect-square items-center justify-center rounded-4 border border-dashed border-outline-gray-2 text-2xs text-ink-gray-4"
                  :style="{ gridColumnStart: col + 1, gridRowStart: row + 1 }"
                  :title="__('{0}: not in the program', name)"
                >
                  {{ code }}
                </div>
              </template>
            </div>

            <div class="mt-5 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-ink-gray-6">
              <span v-if="extent[1]" class="flex items-center gap-2">
                <span class="tabular-nums">{{ metric === 'seenRate' ? __('Above 0%') : legendStops[0] }}</span>
                <span class="flex overflow-hidden rounded-full"><span v-for="s in STEPS" :key="s" class="h-2 w-8" :class="s" /></span>
                <span class="tabular-nums">{{ legendStops[1] }}</span>
              </span>
              <span class="flex items-center gap-1.5"><span class="size-3 rounded-1 border border-outline-gray-3 bg-surface-gray-2" />{{ __('{0} or no reach', metricDef.fmt(0)) }}</span>
              <span class="flex items-center gap-1.5"><span class="size-3 rounded-1 border border-dashed border-outline-gray-2" />{{ __('Not in the program') }}</span>
            </div>
          </section>

          <section v-if="sel" class="self-start rounded-5 border border-outline-gray-1 p-4 sm:p-5 max-lg:order-first">
            <FormControl v-if="isMobile" :label="__('State')" type="select" :model-value="selected" :options="states.map((s) => ({ label: stateName(s.code), value: s.code }))" :aria-label="__('State')" @update:model-value="picked = $event" />
            <h2 v-else class="text-lg-semibold text-ink-gray-9">{{ stateName(selected) }}</h2>
            <div class="mt-4 grid grid-cols-3 divide-x divide-outline-gray-1">
              <div class="pr-4">
                <div class="text-xs text-ink-gray-6">{{ __('Reached') }}</div>
                <div class="mt-1 text-xl text-ink-gray-9 tabular-nums">{{ nf.format(sel.reach) }}</div>
              </div>
              <div class="px-4">
                <div class="text-xs text-ink-gray-6">{{ __('Seen') }}</div>
                <div class="mt-1 text-xl text-ink-gray-9 tabular-nums">{{ pct(sel.seenRate) }}</div>
              </div>
              <div class="pl-4">
                <div class="text-xs text-ink-gray-6">{{ __('Acknowledged') }}</div>
                <div class="mt-1 text-xl text-ink-gray-9 tabular-nums">{{ sel.ackDue ? pct(sel.ackRate) : '—' }}</div>
                <div v-if="!sel.ackDue" class="text-xs leading-tight text-ink-gray-6">{{ __('No one was asked') }}</div>
              </div>
            </div>

            <div class="mt-6 text-sm text-ink-gray-6">{{ __('People reached by district') }}</div>
            <div class="text-xs text-ink-gray-5">{{ __('Bars compare with the largest district.') }}</div>
            <div class="mt-3 space-y-3">
              <div v-for="d in districts" :key="d.id" class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 sm:grid-cols-[minmax(0,7rem)_minmax(0,1fr)_auto]">
                <span class="truncate text-sm text-ink-gray-8">{{ placeById(d.id)?.name ?? d.id }}</span>
                <div class="h-2 rounded-full bg-surface-gray-2 max-sm:order-last max-sm:col-span-2">
                  <div class="h-2 rounded-full bg-surface-blue-5" :style="{ width: `${(d.reach / maxDistrict) * 100}%` }" />
                </div>
                <span class="text-right text-xs text-ink-gray-6 tabular-nums">{{ nf.format(d.reach) }} · {{ __('{0} seen', pct(d.seenRate)) }}</span>
              </div>
            </div>
          </section>
        </div>

        <section class="rounded-5 border border-outline-gray-1 p-5">
          <h2 class="text-lg-semibold text-ink-gray-9">{{ __('First reads') }}</h2>
          <p class="mt-0.5 text-sm text-ink-gray-6">{{ data.step === 'week' ? __('Per week, people first opening a thread started in this period') : __('Per day, people first opening a thread started in this period') }}</p>
          <div class="mt-4 h-64">
            <AreaChart :data="data.engagement" x="date" y="people" :x-axis="levelDates" :y-axis="wholeNumbers" :series-config="{ people: { label: __('People') } }" />
          </div>
        </section>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section class="rounded-5 border border-outline-gray-1 p-5" :class="!topics.length && 'lg:self-start'">
            <h2 class="text-lg-semibold text-ink-gray-9">{{ __('Reactions by topic') }}</h2>
            <p class="mt-0.5 text-sm text-ink-gray-6">{{ __('Which tags people respond to most') }}</p>
            <p v-if="!topics.length" class="mt-4 text-sm text-ink-gray-6">{{ __('No reactions on tagged threads in this period.') }}</p>
            <div v-else class="mt-4 h-64">
              <BarChart :data="topics" x="topic" y="Reactions" :y-axis="wholeNumbers" :series-config="{ Reactions: { label: __('Reactions') } }" />
            </div>
          </section>

          <section class="rounded-5 border border-outline-gray-1 p-5">
            <h2 class="text-lg-semibold text-ink-gray-9">{{ __('Reach by designation') }}</h2>
            <p class="mt-0.5 text-sm text-ink-gray-6">{{ __('Unique people who received at least one thread') }}</p>
            <div class="mt-5 space-y-4">
              <div v-for="d in data.designations" :key="d.name" class="grid grid-cols-[9.5rem_minmax(0,1fr)_4rem] items-center gap-3">
                <span class="truncate text-sm text-ink-gray-8">{{ __(d.name) }}</span>
                <div class="h-2 rounded-full bg-surface-gray-2">
                  <div class="h-2 rounded-full bg-surface-blue-5" :style="{ width: `${(d.people / maxDesignation) * 100}%` }" />
                </div>
                <span class="text-right text-xs text-ink-gray-6 tabular-nums">{{ nf.format(d.people) }}</span>
              </div>
            </div>
          </section>
        </div>

        <section class="rounded-5 border border-outline-gray-1 p-5">
          <h2 class="text-lg-semibold text-ink-gray-9">{{ __('Reached and seen, by state') }}</h2>
          <p class="mt-0.5 text-sm text-ink-gray-6">{{ __('The gap is people who got a thread but never opened it') }}</p>
          <div class="mt-4 h-72">
            <BarChart :data="stateBars" x="state" :y="['Reached', 'Seen']" :y-axis="wholeNumbers" :series-config="{ Reached: { label: __('Reached') }, Seen: { label: __('Seen') } }" />
          </div>
        </section>

        <section class="rounded-5 border border-outline-gray-1">
          <div class="px-5 pt-5 pb-3">
            <h2 class="text-lg-semibold text-ink-gray-9">{{ __('Most reacted threads') }}</h2>
          </div>
          <p v-if="!data.topThreads.length" class="px-5 pb-5 text-sm text-ink-gray-6">{{ __('No reactions in this period yet.') }}</p>
          <div class="divide-y divide-outline-gray-1">
            <RouterLink
              v-for="(t, i) in data.topThreads"
              :key="t.id"
              :to="`/threads/${t.id}`"
              class="grid grid-cols-[1.5rem_minmax(0,1fr)_7rem_6rem] items-center gap-4 px-5 py-3 hover:bg-surface-gray-1"
            >
              <span class="text-sm text-ink-gray-5 tabular-nums">{{ i + 1 }}</span>
              <div class="min-w-0">
                <div class="truncate text-base text-ink-gray-8">{{ t.title }}</div>
                <div class="mt-0.5 flex gap-1.5">
                  <span
                    v-for="tg in t.tags.map(tagById).filter(Boolean)"
                    :key="tg.id"
                    class="inline-flex items-center gap-1 text-xs text-ink-gray-6"
                  >
                    <span class="size-1.5 rounded-full" :class="colorOf(tg.color).dot" aria-hidden="true" />{{ tg.name }}
                  </span>
                </div>
              </div>
              <span class="text-right text-sm text-ink-gray-7 tabular-nums">{{ t.reactions === 1 ? __('1 reaction') : __('{0} reactions', nf.format(t.reactions)) }}</span>
              <span class="text-right text-sm text-ink-gray-7 tabular-nums">{{ __('{0} seen', pct(t.seenRate)) }}</span>
            </RouterLink>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>
