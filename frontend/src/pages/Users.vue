<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Avatar, Badge, Button, Dialog, FormControl, PageHeader, PageHeaderBackButton, Switch, TextInput, toast } from 'frappe-ui'
import { List, ListHeader, ListHeaderCell, ListRows, ListRow, ListCell } from 'frappe-ui/list'
import { __ } from '../lib/translate'
import { state, useMe, STATES, DESIGNATIONS, districtsOf, blocksOf, placeById, placePath, placeFrom, saveUser, chain, inPlace, errorText, isMobile } from '../lib/store'

const me = useMe()
const query = ref('')
const stateFilter = ref('')
const stateChoices = computed(() => STATES.value.map((s) => ({ label: s.name, value: s.id })))
const stateOptions = computed(() => [{ label: __('All states'), value: '' }, { label: __('National'), value: 'national' }, ...stateChoices.value])

const people = computed(() =>
  state.users.map((u) => {
    const levels = chain(u.place).reverse().map((p) => p.name)
    return { ...u, levels, where: levels.join(', ') || __('National'), search: `${u.name} ${u.designation} ${__(u.designation)} ${levels.join(' ')}`.toLowerCase() }
  }),
)
const rows = computed(() => {
  const s = stateFilter.value
  const q = query.value.toLowerCase()
  return people.value.filter((u) => {
    if (s === 'national' && u.place) return false
    if (s && s !== 'national' && !(u.place && inPlace(u.place, s))) return false
    return u.search.includes(q)
  })
})

const PAGE_SIZE = 100
const visibleCount = ref(PAGE_SIZE)
watch([query, stateFilter], () => (visibleCount.value = PAGE_SIZE))
const visibleRows = computed(() => rows.value.slice(0, visibleCount.value))

const open = ref(false)
const saving = ref(false)
const tried = ref(false)
watch(open, () => (tried.value = false))
const form = ref(blank())
function blank() {
  return { id: '', email: '', name: '', designation: DESIGNATIONS.value.at(-1) ?? '', state: '', district: '', block: '', canPost: false }
}
function edit(u) {
  const [s, d, b] = chain(u.place).reverse().map((p) => p.id)
  form.value = {
    id: u.id,
    email: u.email,
    name: u.name,
    designation: u.designation,
    state: s ?? '',
    district: d ?? '',
    block: b ?? '',
    canPost: u.canPost,
    enabled: u.enabled,
  }
  open.value = true
}
function add() {
  form.value = blank()
  open.value = true
}
watch(() => form.value.state, (v) => placeById(form.value.district)?.parentId !== v && (form.value.district = '', form.value.block = ''))
watch(() => form.value.district, (v) => placeById(form.value.block)?.parentId !== v && (form.value.block = ''))

const districtOptions = computed(() => [{ label: __('Whole state'), value: '' }, ...districtsOf(form.value.state).map((p) => ({ label: p.name, value: p.id }))])
const blockOptions = computed(() => [{ label: __('Whole district'), value: '' }, ...blocksOf(form.value.district).map((p) => ({ label: p.name, value: p.id }))])
const formPlace = computed(() => placeFrom(form.value.state, form.value.district, form.value.block))

async function save() {
  const missing = !form.value.name.trim() ? __('Add a name') : !form.value.email.trim() ? __('Add an email') : ''
  if (missing) {
    if (isMobile.value) return toast.error(missing)
    tried.value = true
    return document.querySelector<HTMLInputElement>('[role=dialog] input:invalid')?.focus()
  }
  const isNew = !form.value.id
  saving.value = true
  try {
    await saveUser(form.value)
    open.value = false
    toast.success(isNew ? __('User added') : __('User updated'))
  } catch (e) {
    toast.error(errorText(e, __('Could not save the user')))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="flex h-full flex-col">
    <PageHeader>
      <PageHeaderBackButton v-if="isMobile" class="-ml-2" :fallback-route="{ path: '/you' }" />
      <h1 class="text-2xl font-semibold text-ink-gray-9">{{ __('Users') }}</h1>
      <Button v-if="me.admin && isMobile" class="ml-auto" variant="solid" theme="gray" icon-left="lucide-user-plus" :label="__('Add')" @click="add" />
      <div v-if="!isMobile" class="ml-auto flex items-center gap-2">
        <div class="w-40">
          <FormControl v-model="stateFilter" type="select" :options="stateOptions" :aria-label="__('Filter by state')" />
        </div>
        <div class="w-56">
          <TextInput v-model="query" :placeholder="__('Search users')" :aria-label="__('Search users')">
            <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
          </TextInput>
        </div>
        <Button v-if="me.admin" variant="solid" theme="gray" icon-left="lucide-user-plus" :label="__('Add user')" @click="add" />
      </div>
    </PageHeader>

    <div class="min-h-0 flex-1 overflow-y-auto">
      <div class="px-3 pt-6 pb-20 sm:px-5">
        <div v-if="isMobile" class="mb-4 flex gap-2">
          <div class="w-32 shrink-0">
            <FormControl v-model="stateFilter" type="select" :options="stateOptions" :aria-label="__('Filter by state')" />
          </div>
          <div class="min-w-0 flex-1">
            <TextInput v-model="query" :placeholder="__('Search users')" :aria-label="__('Search users')">
              <template #prefix><span class="lucide-search size-4 text-ink-gray-6" aria-hidden="true" /></template>
            </TextInput>
          </div>
        </div>
        <p class="mb-5 text-p-sm text-ink-gray-6 max-md:mb-2 max-md:text-xs">
          <span class="max-md:hidden">{{ __('A person’s work area and designation decide which threads they get.') }}</span>
          <span class="tabular-nums md:ml-1">{{ __('{0} of {1} shown.', rows.length, state.users.length) }}</span>
        </p>
        <List :columns="{ base: ['minmax(0,1fr)', '3rem'], md: ['minmax(0,1.4fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', 'minmax(0,1fr)', '8rem', '4rem'] }" :row-height="isMobile ? 72 : 56">
          <ListHeader v-if="!isMobile">
            <ListHeaderCell>{{ __('Name') }}</ListHeaderCell>
            <ListHeaderCell class="max-md:hidden">{{ __('State') }}</ListHeaderCell>
            <ListHeaderCell class="max-md:hidden">{{ __('District') }}</ListHeaderCell>
            <ListHeaderCell class="max-md:hidden">{{ __('Block') }}</ListHeaderCell>
            <ListHeaderCell class="max-md:hidden">{{ __('Posting') }}</ListHeaderCell>
            <ListHeaderCell />
          </ListHeader>
          <ListRows :items="visibleRows" v-slot="{ item }">
            <ListRow>
              <ListCell>
                <div class="flex min-w-0 items-center gap-3">
                  <Avatar :label="item.name" :image="item.image" size="lg" />
                  <div class="min-w-0">
                    <div class="flex min-w-0 items-center gap-1.5">
                      <RouterLink :to="`/people/${item.id}`" class="truncate text-base font-medium text-ink-gray-9 hover:underline max-md:pointer-events-none">{{ item.name }}</RouterLink>
                      <Badge v-if="item.admin" :label="__('Admin')" theme="blue" variant="subtle" size="sm" />
                      <Badge v-if="!item.enabled" :label="__('Disabled')" theme="red" variant="subtle" size="sm" />
                    </div>
                    <div class="truncate text-xs text-ink-gray-6">{{ __(item.designation) }}</div>
                    <div class="flex min-w-0 gap-1 text-xs text-ink-gray-6 md:hidden"><span class="truncate">{{ item.where }}</span><span v-if="item.canPost && !item.admin" class="shrink-0 font-medium text-ink-green-7">· {{ __('Can start threads') }}</span></div>
                  </div>
                </div>
              </ListCell>
              <ListCell class="max-md:hidden">
                <span class="truncate text-sm" :class="item.place ? 'text-ink-gray-7' : 'text-ink-gray-6'">{{ item.levels[0] || __('National') }}</span>
              </ListCell>
              <ListCell class="max-md:hidden"><span class="truncate text-sm" :class="item.levels[1] ? 'text-ink-gray-7' : 'text-ink-gray-4'">{{ item.levels[1] || '—' }}</span></ListCell>
              <ListCell class="max-md:hidden"><span class="truncate text-sm" :class="item.levels[2] ? 'text-ink-gray-7' : 'text-ink-gray-4'">{{ item.levels[2] || '—' }}</span></ListCell>
              <ListCell class="max-md:hidden">
                <Badge v-if="item.canPost" :label="__('Can start threads')" theme="green" variant="subtle" size="sm" />
                <Badge v-else :label="__('Read and reply')" theme="gray" variant="subtle" size="sm" />
              </ListCell>
              <ListCell class="justify-end">
                <Button v-if="me.admin" size="sm" variant="ghost" icon="lucide-pencil" :aria-label="__('Edit {0}', item.name)" @click="edit(item)" />
              </ListCell>
            </ListRow>
          </ListRows>
        </List>
        <Button v-if="rows.length > visibleCount" class="mt-4 w-full" :label="__('Show more')" @click="visibleCount += PAGE_SIZE" />
        <div v-if="!rows.length" class="flex flex-col items-center gap-2 py-16 text-center">
          <span class="lucide-users size-6 text-ink-gray-5" aria-hidden="true" />
          <p class="text-sm text-ink-gray-6">{{ __('No users match.') }}</p>
        </div>
      </div>
    </div>

    <Dialog v-model:open="open" :title="form.id ? __('Edit user') : __('Add user')">
      <div class="-mx-4 max-h-[70dvh] space-y-5 overflow-y-auto overscroll-contain px-4 sm:-mx-6 sm:px-6">
        <FormControl v-model="form.name" :label="__('Full name')" required :error="tried && !form.name.trim() ? __('Add a name') : undefined" />
        <FormControl v-model="form.email" type="email" :label="__('Email')" required :disabled="!!form.id" :error="tried && !form.email.trim() ? __('Add an email') : undefined" />
        <FormControl v-model="form.designation" type="select" :label="__('Designation')" :options="DESIGNATIONS.map((d) => ({ label: __(d), value: d }))" />

        <div class="rounded-5 border border-outline-gray-1 p-4">
          <div class="mb-3 flex items-center gap-1.5 text-sm text-ink-gray-6">
            <span class="lucide-map-pin size-3.5" aria-hidden="true" /> {{ __('Work area') }}
          </div>
          <div class="grid gap-3 sm:grid-cols-3">
            <FormControl
              v-model="form.state"
              type="select"
              :label="__('State')"
              :options="[{ label: __('National'), value: '' }, ...stateChoices]"
            />
            <FormControl v-model="form.district" type="select" :label="__('District')" :options="districtOptions" :disabled="!form.state" />
            <FormControl v-model="form.block" type="select" :label="__('Block')" :options="blockOptions" :disabled="!form.district" />
          </div>
          <p class="mt-3 text-p-xs text-ink-gray-6">{{ placePath(formPlace) }}</p>
        </div>

        <Switch
          v-model="form.canPost"
          :label="__('Can start threads')"
          :description="formPlace ? __('When on, they can post to people in {0}.', placePath(formPlace)) : __('When on, they can post to people anywhere in India.')"
        />
        <Switch
          v-if="form.id"
          v-model="form.enabled"
          :label="__('Active')"
          :disabled="form.id === me.id"
          :description="__('Turn off to log them out and block login. Their posts stay.')"
        />

        <div class="sticky bottom-0 flex justify-end gap-2 bg-surface-elevation-1 pt-1">
          <Button :variant="isMobile ? 'subtle' : 'ghost'" :label="__('Cancel')" @click="open = false" />
          <Button variant="solid" theme="gray" :label="form.id ? __('Save') : __('Add user')" :loading="saving" @click="save" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
