<script setup lang="ts">
import { computed, onUnmounted, watch } from 'vue'
import { Keyboard, X } from 'lucide-vue-next'
import {
  SHORTCUT_DEFINITIONS,
  type ShortcutCategory,
  type ShortcutDefinition,
} from '../composables/useGlobalShortcuts'
import { useI18n } from '../i18n'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { bi } = useI18n()

interface ShortcutGroup {
  category: ShortcutCategory
  label: string
  items: ShortcutDefinition[]
}

const groups = computed<ShortcutGroup[]>(() => {
  const order: Array<{ category: ShortcutCategory; zh: string; en: string }> = [
    { category: 'playback', zh: '播放控制', en: 'Playback Controls' },
    { category: 'navigation', zh: '视图与抽屉', en: 'Navigation & Views' },
    { category: 'general', zh: '通用与面板', en: 'General & Overlays' },
  ]

  return order
    .map((meta) => ({
      category: meta.category,
      label: bi(meta.zh, meta.en),
      items: SHORTCUT_DEFINITIONS.filter((item) => item.category === meta.category),
    }))
    .filter((group) => group.items.length > 0)
})

function onWindowKeydown(event: KeyboardEvent) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    emit('close')
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (typeof window === 'undefined') return
    if (isOpen) {
      window.addEventListener('keydown', onWindowKeydown, true)
    } else {
      window.removeEventListener('keydown', onWindowKeydown, true)
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onWindowKeydown, true)
  }
})
</script>

<template>
  <Teleport to="body">
    <Transition name="shortcuts-modal">
      <div
        v-if="open"
        class="fixed inset-0 z-[95] flex items-center justify-center bg-black/55 p-4 backdrop-blur-sm"
        role="dialog"
        aria-modal="true"
        :aria-label="bi('键盘快捷键', 'Keyboard Shortcuts')"
        @click.self="emit('close')"
      >
        <div
          class="console-studio-panel flex max-h-[85dvh] w-full max-w-lg flex-col overflow-hidden rounded-2xl shadow-2xl"
        >
          <!-- Header -->
          <div
            class="flex items-center justify-between gap-3 border-b px-5 py-4"
            style="border-color: var(--t-border, #e5e7eb);"
          >
            <div class="flex items-center gap-2.5">
              <div
                class="flex h-8 w-8 items-center justify-center rounded-xl"
                style="background: var(--t-accent-soft, #ecf3ff); color: var(--t-accent, #2563eb);"
              >
                <Keyboard :size="17" />
              </div>
              <div>
                <h2 class="text-base font-semibold leading-tight">
                  {{ bi('全局键盘快捷键', 'Keyboard Shortcuts') }}
                </h2>
                <p class="mt-0.5 text-xs opacity-65">
                  {{ bi('随时操控播放、音量与面板', 'Control playback, volume, and overlays instantly') }}
                </p>
              </div>
            </div>
            <button
              type="button"
              class="rounded-lg p-1.5 opacity-70 transition-opacity hover:opacity-100"
              style="background: var(--t-subtle, #eef1f6);"
              :aria-label="bi('关闭快捷键帮助', 'Close keyboard shortcuts help')"
              @click="emit('close')"
            >
              <X :size="17" />
            </button>
          </div>

          <!-- Body -->
          <div class="studio-drawer-scroll flex-1 space-y-5 overflow-y-auto px-5 py-4">
            <section
              v-for="group in groups"
              :key="group.category"
              class="space-y-2"
            >
              <h3
                class="text-[11px] font-semibold uppercase tracking-wider"
                style="color: var(--t-muted, #6b7280);"
              >
                {{ group.label }}
              </h3>
              <div
                class="divide-y overflow-hidden rounded-xl border"
                style="border-color: var(--t-border, #e5e7eb);"
              >
                <div
                  v-for="shortcut in group.items"
                  :key="shortcut.id"
                  class="flex items-center justify-between gap-3 px-3.5 py-2.5"
                  style="border-color: var(--t-border, #e5e7eb);"
                >
                  <div class="min-w-0 flex-1">
                    <div class="text-sm font-medium leading-snug">
                      {{ bi(shortcut.labelZh, shortcut.labelEn) }}
                    </div>
                    <div
                      v-if="shortcut.descZh || shortcut.descEn"
                      class="mt-0.5 text-[11px] opacity-65"
                    >
                      {{ bi(shortcut.descZh || '', shortcut.descEn || '') }}
                    </div>
                  </div>

                  <div class="flex shrink-0 items-center gap-1.5">
                    <span class="inline-flex items-center gap-1">
                      <template v-for="(key, idx) in shortcut.keys" :key="`${shortcut.id}-k-${idx}`">
                        <span v-if="idx > 0" class="text-[10px] opacity-45">+</span>
                        <kbd class="shortcut-keycap">{{ key }}</kbd>
                      </template>
                    </span>

                    <template v-if="shortcut.altKeys?.length">
                      <span class="text-[10px] opacity-45">/</span>
                      <span class="inline-flex items-center gap-1">
                        <template v-for="(key, idx) in shortcut.altKeys" :key="`${shortcut.id}-a-${idx}`">
                          <span v-if="idx > 0" class="text-[10px] opacity-45">+</span>
                          <kbd class="shortcut-keycap">{{ key }}</kbd>
                        </template>
                      </span>
                    </template>
                  </div>
                </div>
              </div>
            </section>
          </div>

          <!-- Footer note -->
          <div
            class="border-t px-5 py-3 text-[11px] leading-relaxed"
            style="border-color: var(--t-border, #e5e7eb); background: var(--t-subtle, #f3f4f6); color: var(--t-muted, #6b7280);"
          >
            {{
              bi(
                '在输入框中打字时单键快捷键会自动暂停，但 Ctrl+K / ⌘+K 与 Esc 始终可用。',
                'Single-key shortcuts pause automatically while typing in inputs; Ctrl+K / ⌘+K and Esc always remain active.',
              )
            }}
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.shortcut-keycap {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 1.5rem;
  padding: 0.15rem 0.45rem;
  border-radius: 0.42rem;
  border: 1px solid var(--t-border, #d1d5db);
  background-color: var(--t-subtle, #f3f4f6);
  color: var(--t-text, #111827);
  box-shadow: 0 1px 0 var(--t-border, #d1d5db);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.25;
  white-space: nowrap;
}

.shortcuts-modal-enter-active,
.shortcuts-modal-leave-active {
  transition: opacity 150ms ease;
}

.shortcuts-modal-enter-active > div,
.shortcuts-modal-leave-active > div {
  transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1), opacity 150ms ease;
}

.shortcuts-modal-enter-from,
.shortcuts-modal-leave-to {
  opacity: 0;
}

.shortcuts-modal-enter-from > div,
.shortcuts-modal-leave-to > div {
  opacity: 0;
  transform: scale(0.96);
}
</style>
