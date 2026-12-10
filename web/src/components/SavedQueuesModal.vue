<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { apiDelete, apiGet, apiPost } from '../api'
import { useI18n } from '../i18n'
import { Bookmark, ListPlus, Loader2, Play, RefreshCw, Save, Trash2, X } from 'lucide-vue-next'

interface SavedQueueItem {
  id: number
  name: string
  description: string
  item_count: number
  created_at: string | null
  updated_at: string | null
}

const props = defineProps<{
  visible: boolean
  hasTracks: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'loaded', msg: string): void
  (e: 'error', msg: string): void
}>()

const { bi } = useI18n()
const items = ref<SavedQueueItem[]>([])
const loading = ref(false)
const saving = ref(false)
const busyId = ref<number | null>(null)
const queueName = ref('')
const statusMsg = ref('')

async function loadList() {
  loading.value = true
  try {
    const res = await apiGet<{ enabled: boolean; items: SavedQueueItem[] }>('/saved-queues')
    items.value = Array.isArray(res?.items) ? res.items : []
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    loading.value = false
  }
}

async function saveCurrent() {
  const name = queueName.value.trim()
  if (!name) return
  saving.value = true
  statusMsg.value = ''
  try {
    const res = await apiPost<any>('/saved-queues', { name, overwrite: true })
    queueName.value = ''
    const skipped = Number(res?.saved_queue?.skipped_uploads || 0)
    statusMsg.value = skipped > 0
      ? bi(`已保存「${name}」（已跳过 ${skipped} 首临时上传）`, `Saved "${name}" (${skipped} temp uploads skipped)`)
      : bi(`已保存队列清单「${name}」`, `Saved queue "${name}"`)
    await loadList()
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    saving.value = false
  }
}

async function loadSaved(item: SavedQueueItem, mode: 'replace' | 'append') {
  busyId.value = item.id
  try {
    const res = await apiPost<any>(`/saved-queues/${item.id}/load`, { mode, auto_play: true })
    const count = Number(res?.loaded_count || item.item_count || 0)
    emit(
      'loaded',
      mode === 'append'
        ? bi(`已追加清单「${item.name}」（${count} 首）`, `Appended "${item.name}" (${count} tracks)`)
        : bi(`已替换加载清单「${item.name}」（${count} 首）`, `Loaded "${item.name}" (${count} tracks)`),
    )
    emit('close')
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    busyId.value = null
  }
}

async function removeSaved(item: SavedQueueItem) {
  busyId.value = item.id
  try {
    await apiDelete(`/saved-queues/${item.id}`)
    items.value = items.value.filter((q) => q.id !== item.id)
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    busyId.value = null
  }
}

function formatDate(raw: string | null): string {
  if (!raw) return ''
  try {
    return new Date(raw).toLocaleString()
  } catch {
    return raw
  }
}

watch(
  () => props.visible,
  (open) => {
    if (open) {
      statusMsg.value = ''
      void loadList()
    }
  },
)

onMounted(() => {
  if (props.visible) void loadList()
})
</script>

<template>
  <div
    v-if="visible"
    class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm"
    @click.self="emit('close')"
  >
    <div class="w-full max-w-xl overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-2xl">
      <div class="flex items-center justify-between border-b border-gray-100 px-5 py-4">
        <div class="flex items-center gap-2.5">
          <Bookmark :size="19" class="text-blue-600" />
          <h2 class="text-base font-semibold text-gray-900">{{ bi('已存队列清单', 'Saved Queues') }}</h2>
        </div>
        <button
          type="button"
          class="rounded-lg p-1.5 text-gray-400 hover:bg-gray-100 hover:text-gray-600"
          @click="emit('close')"
        >
          <X :size="18" />
        </button>
      </div>

      <div class="space-y-4 p-5">
        <div class="flex gap-2">
          <input
            v-model="queueName"
            type="text"
            maxlength="128"
            :disabled="!hasTracks || saving"
            :placeholder="hasTracks ? bi('输入名称保存当前队列（同名将覆盖）...', 'Name current queue (same name overwrites)...') : bi('当前队列为空，无法保存', 'Current queue is empty')"
            class="input-field flex-1 text-sm"
            @keyup.enter="saveCurrent"
          />
          <button
            type="button"
            class="btn-primary whitespace-nowrap text-sm"
            :disabled="!hasTracks || !queueName.trim() || saving"
            @click="saveCurrent"
          >
            <Loader2 v-if="saving" :size="15" class="animate-spin" />
            <Save v-else :size="15" />
            <span>{{ bi('保存当前', 'Save Current') }}</span>
          </button>
        </div>

        <p v-if="statusMsg" class="rounded-lg border border-green-200 bg-green-50 px-3 py-2 text-xs text-green-700">
          {{ statusMsg }}
        </p>

        <div class="flex items-center justify-between text-xs text-gray-500">
          <span>{{ bi(`共 ${items.length} 份已保存清单`, `${items.length} saved queue(s)`) }}</span>
          <button type="button" class="inline-flex items-center gap-1 hover:text-blue-600" @click="loadList">
            <RefreshCw :size="13" :class="{ 'animate-spin': loading }" />
            {{ bi('刷新', 'Refresh') }}
          </button>
        </div>

        <div class="max-h-80 space-y-2 overflow-y-auto pr-1 scrollbar-thin">
          <div v-if="loading && !items.length" class="py-10 text-center text-sm text-gray-400">
            {{ bi('加载中...', 'Loading...') }}
          </div>
          <div v-else-if="!items.length" class="rounded-xl border border-dashed border-gray-200 py-10 text-center text-sm text-gray-400">
            {{ bi('还没有保存的队列清单，也可在聊天中使用 !save <名称>', 'No saved queues yet. You can also run !save <name> in chat.') }}
          </div>
          <div
            v-for="item in items"
            :key="item.id"
            class="flex items-center justify-between gap-3 rounded-xl border border-gray-200 bg-gray-50/70 px-3.5 py-3"
          >
            <div class="min-w-0 flex-1">
              <div class="truncate text-sm font-semibold text-gray-900">{{ item.name }}</div>
              <div class="mt-0.5 text-xs text-gray-500">
                {{ bi(`${item.item_count} 首歌曲`, `${item.item_count} track(s)`) }}
                <span v-if="item.updated_at"> · {{ formatDate(item.updated_at) }}</span>
              </div>
            </div>
            <div class="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                class="btn-primary px-2.5 py-1.5 text-xs"
                :disabled="busyId === item.id"
                :title="bi('替换当前队列并播放', 'Replace queue and play')"
                @click="loadSaved(item, 'replace')"
              >
                <Play :size="13" />
                <span>{{ bi('替换', 'Replace') }}</span>
              </button>
              <button
                type="button"
                class="btn-secondary px-2.5 py-1.5 text-xs"
                :disabled="busyId === item.id"
                :title="bi('追加到当前队列末尾', 'Append to end of queue')"
                @click="loadSaved(item, 'append')"
              >
                <ListPlus :size="13" />
                <span>{{ bi('追加', 'Append') }}</span>
              </button>
              <button
                type="button"
                class="rounded-lg p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-600"
                :disabled="busyId === item.id"
                :title="bi('删除清单', 'Delete saved queue')"
                @click="removeSaved(item)"
              >
                <Trash2 :size="15" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
