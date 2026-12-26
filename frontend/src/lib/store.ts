import { reactive, computed, effectScope, ref, watch, type Ref } from 'vue'
import { call, frappeRequest, dayjs, dayjsLocal, upload, toast } from 'frappe-ui'
import { breakpointsTailwind, createEventHook, useBreakpoints, useDocumentVisibility, useOnline, useStorage } from '@vueuse/core'
import { checkPush, disablePush, enablePush, pushBusy, pushOn, pushSupported } from './push'
import { __ } from './translate'

const COLORS = {
  blue: { dot: 'bg-surface-blue-7', soft: 'bg-surface-blue-2', ink: 'text-ink-blue-6' },
  green: { dot: 'bg-surface-green-7', soft: 'bg-surface-green-2', ink: 'text-ink-green-6' },
  gray: { dot: 'bg-surface-gray-7', soft: 'bg-surface-gray-2', ink: 'text-ink-gray-6' },
  violet: { dot: 'bg-surface-violet-7', soft: 'bg-surface-violet-2', ink: 'text-ink-violet-6' },
  red: { dot: 'bg-surface-red-7', soft: 'bg-surface-red-2', ink: 'text-ink-red-6' },
}
const MAX_AUDIO_MB = 10
const MAX_IMAGE_PX = 1024
async function shrink(file: File) {
  if (!/^image\/(jpeg|heic)$/.test(file.type) || file.size < 300_000) return file
  const image = await createImageBitmap(file).catch(() => null)
  if (!image) return file
  const scale = Math.min(1, MAX_IMAGE_PX / Math.max(image.width, image.height))
  const canvas = Object.assign(document.createElement('canvas'), { width: Math.round(image.width * scale), height: Math.round(image.height * scale) })
  canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height)
  image.close()
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.8))
  return blob && blob.size < file.size ? new File([blob], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' }) : file
}
export const uploadFunction = async (file: File, o?: Parameters<typeof upload>[1]) => {
  if (file.type.startsWith('audio/') && file.size > MAX_AUDIO_MB * 1024 * 1024) throw new Error(__('Audio can be up to {0} MB', MAX_AUDIO_MB))
  return upload(await shrink(file), { ...o, private: !file.type.startsWith('image/'), optimize: true })
}
export const colorOf = (c: string) => COLORS[c] ?? COLORS.blue
export type MessageDoctype = 'CrecheConnect Thread' | 'CrecheConnect Reply'
const PLACE_COLORS = { Country: 'gray', State: 'green', District: 'blue', Block: 'violet' }
export const placeIcon = (kind: string) => ({ Country: 'lucide-globe', State: 'lucide-map' })[kind] ?? 'lucide-map-pin'
export const when = (s: string) => dayjsLocal(s)
dayjs.updateLocale('en', {
  relativeTime: { future: 'in %s', past: '%s', s: 'now', m: '1m', mm: '%dm', h: '1h', hh: '%dh', d: '1d', dd: '%dd', M: '1mo', MM: '%dmo', y: '1y', yy: '%dy' },
})
export const loggedOut = () => !/(^|;\s*)user_id=(?!Guest)/.test(document.cookie)
export function errorText(e, fallback: string): string {
  if (e?.status === 429) return __('Too many requests. Wait a minute and try again.')
  if (e?.status === 403 && loggedOut()) return __("You've been logged out. Reload CrecheConnect to log in again.")
  const server = e?.status < 500 && e?.messages?.find((m) => m !== 'Internal Server Error')
  const tooBig = e?.kind === 'file-size' || (e?.kind === 'server' && e.status === 413)
  const own = (tooBig || (e?.constructor === Error && !e.messages)) && e.message
  return (server || own || fallback).replace(/<[^>]+>/g, '')
}

const BUSY = ['QueryDeadlockError', 'QueryTimeoutError']
async function post(method: string, params = {}, tries = 5) {
  try {
    return await call(method, params)
  } catch (e) {
    if (tries <= 1 || !BUSY.includes(e?.exc_type)) throw e
    await new Promise((r) => setTimeout(r, 150 + Math.random() * 350))
    return post(method, params, tries - 1)
  }
}

export const get = (method: string, params = {}) =>
  frappeRequest({ url: method, method: 'GET', headers: state.ready ? { 'Cache-Control': 'no-cache' } : {}, signal: AbortSignal.timeout(30_000), params: Object.fromEntries(Object.entries(params).filter(([, v]) => v != null)) })

export const isMobile = useBreakpoints(breakpointsTailwind).smaller('md')
export const barsHidden = ref(false)
export const feedTap = createEventHook()
export const online = useOnline()

export const state = reactive({
  ready: false,
  error: '',
  unreachable: false,
  me: null as any,
  users: [] as any[],
  places: [] as any[],
  designations: [] as any[],
  tags: [] as any[],
  resources: [] as any[],
  emojis: [] as string[],
  languages: [] as { name: string; language_name: string }[],
  threads: [] as any[],
  threadsLoaded: false,
  cursor: null as string | null,
  feed: { filter: undefined as string | undefined, tag: undefined as string | undefined },
  counts: { total: 0, tags: {} as Record<string, number>, unread: 0, ack: 0 },
  activity: null as { thread: string } | null,
  update: null as any,
  resyncAt: 0,
})

const placeMap = computed(() => Object.fromEntries(state.places.map((p) => [p.id, p])))
export const placeById = (id: string) => placeMap.value[id]
export const rootPlace = computed(() => state.places.find((p) => p.kind === 'Country'))
export const STATES = computed(() => state.places.filter((p) => p.kind === 'State'))
export const inPlace = (userPlace: string, place: string) =>
  place === rootPlace.value?.id || userPlace === place || (userPlace ?? '').startsWith(place + '-')
export const districtsOf = (s: string) => state.places.filter((p) => p.kind === 'District' && p.parentId === s)
export const blocksOf = (d: string) => state.places.filter((p) => p.kind === 'Block' && p.parentId === d)
export function chain(id: string) {
  const out = []
  for (let p = placeById(id); p && p.kind !== 'Country'; p = placeById(p.parentId)) out.push(p)
  return out
}
export const placePath = (id: string) => (id ? chain(id).map((p) => p.name).join(', ') : __('National'))

export const activeUsers = computed(() => state.users.filter((u) => u.enabled))
export const otherUsers = computed(() => activeUsers.value.filter((u) => u.id !== state.me?.id))
export const peopleByPlace = computed(() => {
  const counts = {}
  for (const u of otherUsers.value) for (const p of chain(u.place)) counts[p.id] = (counts[p.id] ?? 0) + 1
  if (rootPlace.value) counts[rootPlace.value.id] = otherUsers.value.length
  return counts
})

export const DESIGNATIONS = computed(() => state.designations.map((d) => d.name))
export const NATIONAL_DESIGNATIONS = computed(() => state.designations.filter((d) => d.is_national).map((d) => d.name))

const shapeUser = (m) => ({
  id: m.user,
  email: m.email,
  joined: m.joined,
  name: m.full_name,
  designation: m.designation,
  place: m.place ?? '',
  title: m.place && placeById(m.place) ? `${__(m.designation)}, ${placeById(m.place).name}` : __(m.designation ?? ''),
  admin: !!m.is_admin,
  canPost: !!m.can_post,
  image: m.image ?? '',
  enabled: m.enabled !== 0,
})
const userMap = computed(() => Object.fromEntries(state.users.map((u) => [u.id, u])))
export const userById = (id: string) => userMap.value[id] ?? { id, name: id, designation: '', place: '', title: '' }
export const useMe = () => computed(() => state.me)
export const namesOf = (uids: string[]) => uids.map((id) => (id === state.me.id ? __('You') : userById(id).name)).join(', ')

export const hasAudience = (geo) => !!(geo?.places.length || geo?.people?.length)
export const matchesGeo = (u, geo) =>
  !!geo &&
  (!!geo.people?.includes(u.id) ||
    (geo.places.some((p) => inPlace(u.place, p)) && (!geo.designations.length || geo.designations.includes(u.designation))))
export const audienceOf = (geo, authorId?: string) => activeUsers.value.filter((u) => u.id === authorId || matchesGeo(u, geo))
export const reachOf = (a) => activeUsers.value.filter((u) => u.id !== a.authorId && [a.geo, ...(a.reshareGeos ?? [])].some((g) => matchesGeo(u, g))).length
export const allowedPlaces = (u) =>
  u.place ? state.places.filter((p) => p.kind !== 'Country' && inPlace(p.id, u.place)) : state.places

const tagMap = computed(() => Object.fromEntries(state.tags.map((t) => [t.id, t])))
export const tagById = (id: string) => tagMap.value[id]
const shapeTag = (t) => ({ id: t.name, name: __(t.name), color: t.color })

export function toggleIn(list: string[], v: string) {
  return list.includes(v) ? list.filter((x) => x !== v) : [...list, v]
}

export const canStart = (u) => !!u?.canPost

export const POLICIES = [
  { value: 'everyone', label: __('Everyone'), short: __('Open replies'), icon: 'lucide-messages-square', theme: 'green' },
  { value: 'posters', label: __('Only people who can start threads can reply'), short: __('Leads reply'), icon: 'lucide-shield', theme: 'blue' },
  { value: 'none', label: __('Announcement, replies off'), short: __('Announcement'), icon: 'lucide-megaphone', theme: 'violet' },
]
export const policyOf = (v: string) => POLICIES.find((p) => p.value === v)!

export const excerpt = (html: string) => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim()
export async function shareThread(t) {
  const url = `${location.origin}/c/threads/${t.id}`
  if (navigator.share) {
    try {
      return await navigator.share({ title: t.title, url })
    } catch (e) {
      if ((e as Error).name === 'AbortError') return
    }
  }
  try {
    await navigator.clipboard.writeText(url)
    toast.success(__('Link copied'))
  } catch {
    toast.error(__('Could not copy the link'))
  }
}
export const isBlank = (html: string) => !excerpt(html) && !/<(img|audio|video)/.test(html)
export const isUploading = (html: string) => /<(a(?=[^>]*\sdata-attachment)|img|video)(?![^>]*\ssrc=)[^>]*>/.test(html)
export const withPreviews = (html: string, first = false) =>
  (first ? html.replace('<img ', '<img fetchpriority="high" ') : html)
    .replace(/<img (?!fetchpriority)/g, '<img loading="lazy" ')
    .replace(/<video src="([^"#]+)"/g, '<video preload="metadata" src="$1#t=0.1"')
    .replace(/<img /g, `<img tabindex="0" role="button" aria-label="${__('Open photo')}" `)
export function openFocusedPhoto(e: KeyboardEvent) {
  if (!(e.target instanceof HTMLImageElement)) return
  e.preventDefault()
  e.target.click()
}
const feedRow = (id: string) => state.threads.find((x) => x.id === id)
const dropRow = (id: string) => (state.threads = state.threads.filter((x) => x.id !== id))
const copies = (t) => [...new Set([t, feedRow(t.id)])].filter(Boolean)

function applyBoot(b: any) {
  const places = b.places.map((r) => ({ id: r.name, name: __(r.place_name), kind: r.kind, parentId: r.parent_place, color: PLACE_COLORS[r.kind] }))
  state.places = places
  for (const p of state.places) p.parent = chain(p.parentId).map((x) => x.name).join(', ')
  state.designations = b.designations
  state.tags = b.tags.map(shapeTag)
  state.resources = b.resources.map((r) => ({ ...r, id: r.name, pinned: !!r.pinned }))
  state.emojis = b.emojis
  state.languages = b.languages
  state.users = b.members.map(shapeUser)
  state.me = shapeUser(b.me)
  window.csrf_token = b.csrf_token
  state.ready = true
}

export async function loadBoot() {
  try {
    const b: any = await get('creche_connect.api.get_boot').catch((e) => {
      state.unreachable = e instanceof TypeError || e?.name === 'TimeoutError'
      throw e
    })
    applyBoot(b)
    checkPush()
  } catch (e) {
    state.error = errorText(e, __('Could not load CrecheConnect. Try again in a minute.'))
  }
}

export function applySwUpdate(url: string, data: any) {
  if (!data) return
  const u = new URL(url)
  if (u.pathname.endsWith('.get_boot')) {
    applyBoot(data)
  } else if (u.pathname.endsWith('.get_counts')) {
    if ((u.searchParams.get('filter') ?? undefined) === state.feed.filter) state.counts = data
  } else if (u.pathname.endsWith('.get_threads') && !u.searchParams.has('cursor')) {
    const filter = u.searchParams.get('filter') ?? undefined
    const tag = u.searchParams.get('tag') ?? undefined
    if (filter === state.feed.filter && tag === state.feed.tag) {
      state.threads = data.threads
      state.cursor = data.cursor
      state.threadsLoaded = true
    }
  }
}

export const latest = <A extends any[], R>(fn: (...args: A) => Promise<R>) => {
  let last = 0
  return (...args: A): Promise<R | undefined> => {
    const call = ++last
    return fn(...args).then(
      (r) => (call === last ? r : undefined),
      (e) => {
        if (call === last) throw e
      },
    )
  }
}

const fetchFeed = latest(async (params) => {
  const initial = window.crecheInitialFeed
  delete window.crecheInitialFeed
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value != null) as string[][])
  if (initial?.query === query.toString()) {
    const page = await initial.result
    if (page) return page
  }
  return get('creche_connect.api.get_threads', params)
})
export async function loadThreads(mode: 'reset' | 'more' | 'refresh' = 'reset') {
  if (mode === 'reset') state.cursor = null
  const page: any = await fetchFeed({
    ...state.feed,
    cursor: mode === 'more' ? state.cursor : null,
    limit: mode === 'refresh' ? state.threads.length : null,
  })
  if (!page) return
  state.threads = mode === 'more' ? [...state.threads, ...page.threads] : page.threads
  state.cursor = page.cursor
  state.threadsLoaded = true
}

const fetchCounts = latest((filter?: string) => get('creche_connect.api.get_counts', { filter }))
export async function loadCounts() {
  const counts: any = await fetchCounts(state.feed.filter)
  if (counts) state.counts = counts
}

// The socket namespace must be the site name.
export async function listenForActivity() {
  if (document.readyState !== 'complete') await new Promise((r) => addEventListener('load', r, { once: true }))
  const { io } = await import('socket.io-client')
  const { hostname, protocol, origin } = window.location
  const host = window.socketio_port ? `${protocol}//${hostname}:${window.socketio_port}` : origin
  const site = window.site_name && !window.site_name.includes('{{') ? window.site_name : hostname
  let threadTimer: ReturnType<typeof setTimeout>
  let feedTimer: ReturnType<typeof setTimeout> | undefined
  let stale = false
  const refreshFeed = () => {
    feedTimer = undefined
    stale = false
    loadThreads('refresh')
    loadCounts()
  }
  const socket = io(`${host}/${site}`, { withCredentials: true })
  socket.on('crecheconnect_update', (payload) => {
    state.update = payload
    applyUpdate(feedRow(payload.thread), payload)
  })
  socket.io.on('reconnect', () => setTimeout(() => resync(false).catch(() => {}), Math.random() * 3000))
  socket.on('crecheconnect_activity', (payload) => {
    clearTimeout(threadTimer)
    threadTimer = setTimeout(() => (state.activity = payload), 300)
    if (document.hidden) stale = true
    else feedTimer ??= setTimeout(refreshFeed, 1000 + Math.random() * 4000)
  })
  watch(useDocumentVisibility(), (v) => {
    if (v !== 'visible') return
    const away = Date.now() - state.resyncAt
    if (away > 30_000) resync(away > 600_000)
    else if (stale) refreshFeed()
  })
}

export function resync(boot = true) {
  state.resyncAt = Date.now()
  return Promise.all([boot && loadBoot(), loadCounts(), state.threadsLoaded && loadThreads('refresh')])
}

export const fetchLatestReplies = (id: string, limit: number) => get('creche_connect.api.get_replies', { thread: id, limit })
export async function reloadIfUpdated() {
  const page = await fetch('/c')
  const entry = document.querySelector('script[type=module]')!.getAttribute('src')!
  if (page.ok && !(await page.text()).includes(entry)) location.reload()
}

export const fetchThread = latest((id: string) => get('creche_connect.api.get_thread', { name: id }))
export async function logout() {
  if (!online.value) return toast.error(__("You're offline. Log out once you're back online."))
  await disablePush().catch(() => {})
  if ('caches' in window) for (const key of await caches.keys()) await (key.startsWith('crecheconnect-api:') ? caches.delete(key) : caches.open(key).then((c) => c.delete('/c')))
  await call('logout')
  window.location.href = '/login?redirect-to=/c'
}

export const searchThreads = latest((params) => post('creche_connect.search.search', params))
export const fetchOlderReplies = (id: string, before: string) => get('creche_connect.api.get_replies', { thread: id, before })

export async function markRead(t) {
  await post('creche_connect.api.mark_read', { name: t.id })
  if (t.unread) loadCounts()
  const row = feedRow(t.id)
  for (const x of [t, row]) if (x) x.unread = false
  if (row && state.feed.filter === 'unread') dropRow(t.id)
  if (t.authorId !== state.me.id && !t.seenBy.includes(state.me.id)) {
    t.seenBy.push(state.me.id)
    if (row) row.seenCount += 1
  }
}

export async function createThread({ title, body, geo, tags, policy, ackRequired, poll }) {
  const res: any = await post('creche_connect.api.create_thread', {
    title,
    content: body,
    places: geo.places,
    designations: geo.designations,
    people: geo.people,
    tags,
    reply_policy: policy,
    ack_required: ackRequired,
    poll_options: poll?.options,
    poll_multiple: poll?.multiple,
    poll_anonymous: poll?.anonymous,
    poll_closes_at: poll?.closesAt,
  })
  for (const t of res.tags) if (!tagById(t.name)) state.tags.push(shapeTag(t))
  loadThreads('refresh')
  loadCounts()
  return res.name
}

export async function addReply(t, body: string) {
  const reply: any = await post('creche_connect.api.add_reply', { thread: t.id, content: body })
  t.replies.push(reply)
  if (copies(t).some((x) => x.unread)) loadCounts()
  for (const x of copies(t)) Object.assign(x, { replyCount: x.replyCount + 1, lastActivity: reply.at, unread: false })
}

export const isAuthor = (authorId: string) => authorId === state.me.id
export const canDelete = (authorId: string) => isAuthor(authorId) || state.me.admin

export async function updateMessage(target, doctype: MessageDoctype, body: string, title?: string) {
  const res: any = await post('creche_connect.api.update_message', { doctype, name: target.id, content: body, title })
  Object.assign(target, { body: res.body, editedAt: res.editedAt })
  if (doctype === 'CrecheConnect Thread') for (const x of copies(target)) Object.assign(x, res)
}

export async function changeLanguage(language: string) {
  try {
    await post('creche_connect.api.set_language', { language })
    location.reload()
  } catch (e) {
    toast.error(errorText(e, __('Could not change the language')))
  }
}

export const fetchEditHistory = (doctype: MessageDoctype, name: string) =>
  get('creche_connect.api.get_edit_history', { doctype, name })

export async function deleteReply(t, reply) {
  await post('creche_connect.api.delete_message', { doctype: 'CrecheConnect Reply', name: reply.id })
  t.replies = t.replies.filter((r) => r.id !== reply.id)
  for (const x of copies(t)) x.replyCount -= 1
}

export const connectionError = () => toast.error(__('Could not load. Check your connection and try again.'))
export const showDialogs = ref(false)
export async function confirm(options) {
  const { dialog } = await import('./dialogs').catch(() => ({ dialog: null }))
  if (!dialog) return connectionError()
  showDialogs.value = true
  dialog.confirm(options)
}

export function confirmDelete(t, reply = null, onDone?: () => void) {
  confirm({
    title: reply ? __('Delete this reply?') : __('Delete this thread?'),
    message: reply ? __('The reply and its reactions will be removed.') : __('All replies, reactions and acknowledgements in it will be removed too.'),
    icon: 'lucide-trash-2',
    theme: 'red',
    confirmLabel: __('Delete'),
    onConfirm: async () => {
      try {
        await (reply ? deleteReply(t, reply) : deleteThread(t))
      } catch (e) {
        throw new Error(errorText(e, __('Could not delete')))
      }
      toast.success(reply ? __('Reply deleted') : __('Thread deleted'))
      onDone?.()
    },
  })
}

let drafts: Ref<Record<string, string>>
export function replyDraft(id: () => string) {
  drafts ??= effectScope(true).run(() => useStorage(`crecheconnect:reply-drafts:${state.me.id}`, {}))!
  return computed({ get: () => drafts.value[id()] ?? '', set: (v) => (drafts.value[id()] = v) })
}
export async function sendReply(t) {
  const { id } = t
  const body = drafts.value[id]
  drafts.value[id] = ''
  try {
    await addReply(t, body)
  } catch (e) {
    const typed = drafts.value[id]
    drafts.value[id] = isBlank(typed) ? body : body + typed
    throw e
  }
}

export async function deleteThread(t) {
  await post('creche_connect.api.delete_message', { doctype: 'CrecheConnect Thread', name: t.id })
  state.threads = state.threads.filter((x) => x.id !== t.id)
}

export async function acknowledge(t) {
  try {
    await post('creche_connect.api.acknowledge', { thread: t.id })
  } catch (e) {
    return toast.error(errorText(e, __('Could not acknowledge')))
  }
  loadCounts()
  for (const x of copies(t)) Object.assign(x, { needsAck: false, unread: false, acks: [...x.acks, state.me.id] })
  if (['ack', 'unread'].includes(state.feed.filter)) dropRow(t.id)
}

export async function toggleReshare(t, note = '', geo?: { places: string[]; designations: string[] }) {
  const fresh: any = await post('creche_connect.api.toggle_reshare', { thread: t.id, note, ...geo })
  for (const x of copies(t)) Object.assign(x, fresh)
}

const REACTION_PAUSE = 500
const reacting = new Map<string, { saved?: string; wanted?: string; at: number }>()
const myReaction = (reactions: Record<string, string[]>) => Object.keys(reactions).find((e) => reactions[e].includes(state.me.id))
function withMyReaction(reactions: Record<string, string[]>, emoji?: string) {
  const others = Object.entries(reactions).map(([e, uids]) => [e, uids.filter((id) => id !== state.me.id)] as const)
  const next = Object.fromEntries(others.filter(([, uids]) => uids.length))
  if (emoji) next[emoji] = [...(next[emoji] ?? []), state.me.id]
  return next
}

export async function toggleReaction(target, emoji: string, doctype: MessageDoctype) {
  const key = `${doctype}:${target.id}`
  const mine = myReaction(target.reactions)
  const pending = reacting.get(key)
  const tap = pending ?? { saved: mine, wanted: mine, at: 0 }
  tap.wanted = tap.wanted === emoji ? undefined : emoji
  tap.at = Date.now()
  target.reactions = withMyReaction(target.reactions, tap.wanted)
  if (pending) return
  reacting.set(key, tap)
  const left = () => tap.at + REACTION_PAUSE - Date.now()
  try {
    do {
      while (left() > 0) await new Promise((r) => setTimeout(r, left()))
      const { wanted } = tap
      if (wanted !== tap.saved) await post('creche_connect.api.toggle_reaction', { doctype, name: target.id, emoji: wanted ?? tap.saved })
      tap.saved = wanted
    } while (tap.wanted !== tap.saved)
  } catch (e) {
    target.reactions = withMyReaction(target.reactions, tap.saved)
    throw e
  } finally {
    reacting.delete(key)
  }
}

export function applyUpdate(t, { thread, reply, reactions, poll }) {
  if (t?.id !== thread) return
  const target = reply ? t.replies?.find((r) => r.id === reply) : t
  const tap = reacting.get(`${reply ? 'CrecheConnect Reply' : 'CrecheConnect Thread'}:${reply ?? thread}`)
  if (target) target.reactions = tap ? withMyReaction(reactions, tap.wanted) : reactions
  if (!poll || !t.poll) return
  const { options, ...totals } = poll
  Object.assign(t.poll, totals)
  t.poll.options.forEach((o, i) => Object.assign(o, options[i]))
}

function applyVote(poll, optionId: string) {
  const target = poll.options.find((o) => o.id === optionId)
  const on = !target.mine
  for (const o of poll.options) {
    const pick = o === target ? on : poll.multiple && o.mine
    if (pick === o.mine) continue
    o.mine = pick
    o.count += pick ? 1 : -1
    if (!poll.anonymous) o.voters = toggleIn(o.voters, state.me.id)
  }
  const voted = poll.options.some((o) => o.mine)
  if (voted !== poll.voted) poll.voterCount += voted ? 1 : -1
  poll.voted = voted
}

export async function vote(t, optionId: string) {
  const targets = copies(t).filter((x) => x.poll)
  const before = targets.map((x) => JSON.parse(JSON.stringify(x.poll)))
  for (const x of targets) applyVote(x.poll, optionId)
  try {
    await post('creche_connect.api.vote', { thread: t.id, option: optionId })
    if (t.unread) loadCounts()
    for (const x of targets) x.unread = false
  } catch (e) {
    targets.forEach((x, i) => (x.poll = before[i]))
    throw e
  }
}

export async function closePoll(t) {
  const res: any = await post('creche_connect.api.close_poll', { thread: t.id })
  for (const x of copies(t)) if (x.poll) Object.assign(x.poll, { closed: true, closesAt: res.closesAt })
}

const NOTIFY_TOASTS = {
  Follow: __("You'll get a notification for every reply"),
  Mute: __("You won't get notifications from this thread unless someone mentions you"),
  '': __('Notifications for this thread are back to normal'),
}
export async function setNotify(t, notify: '' | 'Follow' | 'Mute') {
  await post('creche_connect.api.set_notify', { name: t.id, notify })
  for (const x of copies(t)) x.notify = notify
  toast.success(NOTIFY_TOASTS[notify])
}

export async function setSaved(t, saved: boolean) {
  for (const x of copies(t)) x.saved = saved
  try {
    await post('creche_connect.api.set_saved', { name: t.id, saved })
  } catch (e) {
    for (const x of copies(t)) x.saved = !saved
    throw e
  }
  if (!saved && state.feed.filter === 'saved') {
    dropRow(t.id)
    loadCounts()
  }
  if (saved) toast.success(__('Saved'))
}

export async function setAvatar(image: string | null) {
  await post('creche_connect.api.set_avatar', { image })
  state.me.image = userById(state.me.id).image = image ?? ''
}

export const remindPoll = (t) => post('creche_connect.api.remind_poll', { thread: t.id })

export const placeFrom = (s: string, district: string, block: string) => block || district || s || ''

export async function saveUser(form) {
  const user = shapeUser(
    await post('creche_connect.api.save_member', {
      email: form.email.trim(),
      full_name: form.name.trim(),
      designation: form.designation,
      place: placeFrom(form.state, form.district, form.block),
      can_post: form.canPost,
      is_new: !form.id,
      enabled: form.enabled,
    }),
  )
  const i = state.users.findIndex((u) => u.id === user.id)
  if (i === -1) state.users.push(user)
  else state.users[i] = user
  if (user.id === state.me.id) state.me = user
}

export const RESOURCE_KINDS = {
  Video: { label: __('Video'), icon: 'lucide-circle-play', color: 'red' },
  Course: { label: __('Course'), icon: 'lucide-graduation-cap', color: 'violet' },
  Document: { label: __('Document'), icon: 'lucide-file-text', color: 'blue' },
  Link: { label: __('Link'), icon: 'lucide-link', color: 'green' },
}

const audienceRows = (places: string[], designations: string[]) => ({
  places: places.map((place) => ({ place })),
  designations: designations.map((designation) => ({ designation })),
})

export async function addResource({ title, kind, files, description, places, designations }) {
  const doc: any = await post('frappe.client.insert', {
    doc: { doctype: 'CrecheConnect Resource', title, kind, files, description, ...audienceRows(places, designations) },
  })
  const r = { ...doc, id: doc.name, pinned: !!doc.pinned, places, designations }
  state.resources.push(r)
  return r
}

export async function updateResource(r, { title, kind, files, description, places, designations }) {
  await post('frappe.client.set_value', {
    doctype: 'CrecheConnect Resource',
    name: r.id,
    fieldname: { title, kind, files, description, ...audienceRows(places, designations) },
  })
  Object.assign(r, { title, kind, files, description, places, designations })
}

export async function deleteResource(r) {
  await post('frappe.client.delete', { doctype: 'CrecheConnect Resource', name: r.id })
  state.resources = state.resources.filter((x) => x.id !== r.id)
}

export async function setPinned(r, pinned: boolean) {
  r.pinned = pinned
  await post('frappe.client.set_value', { doctype: 'CrecheConnect Resource', name: r.id, fieldname: 'pinned', value: pinned ? 1 : 0 })
}

export async function togglePush() {
  if (!pushSupported) return toast.info(__('On iPhone, add CrecheConnect to your Home Screen first: tap Share, then Add to Home Screen. Open it from there and turn notifications on.'), { duration: 10000 })
  if (pushBusy.value) return
  pushBusy.value = true
  try {
    await (pushOn.value ? disablePush() : enablePush())
    toast.success(pushOn.value ? __('Notifications are on for this device') : __('Notifications are off for this device'))
  } catch (e) {
    toast.error(errorText(e, __('Could not change notifications')))
  } finally {
    pushBusy.value = false
  }
}
