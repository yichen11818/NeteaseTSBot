<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { Check, ChevronDown, Globe } from 'lucide-vue-next'
import { LOCALE_OPTIONS, useI18n, type LocaleId } from '../i18n'

const props = withDefaults(
  defineProps<{
    variant?: 'default' | 'compact' | 'glass'
    align?: 'left' | 'right'
  }>(),
  {
    variant: 'default',
    align: 'right',
  },
)

const { locale, localeMeta, setLocale, t } = useI18n()

const rootRef = ref<HTMLElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)
const menuRef = ref<HTMLUListElement | null>(null)
const open = ref(false)
const activeIndex = ref(0)

function syncActiveIndex() {
  const idx = LOCALE_OPTIONS.findIndex((item) => item.id === locale.value)
  activeIndex.value = idx >= 0 ? idx : 0
}

function openMenu() {
  syncActiveIndex()
  open.value = true
  void nextTick(() => {
    menuRef.value?.focus({ preventScroll: true })
  })
}

function closeMenu(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  if (restoreFocus) {
    void nextTick(() => {
      triggerRef.value?.focus({ preventScroll: true })
    })
  }
}

function toggleMenu() {
  if (open.value) closeMenu()
  else openMenu()
}

function choose(id: LocaleId) {
  setLocale(id)
  closeMenu(true)
}

function onTriggerKeydown(event: KeyboardEvent) {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    openMenu()
  } else if (event.key === 'Escape') {
    closeMenu()
  }
}

function onMenuKeydown(event: KeyboardEvent) {
  const count = LOCALE_OPTIONS.length
  if (event.key === 'Escape') {
    event.preventDefault()
    closeMenu(true)
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    activeIndex.value = (activeIndex.value + 1) % count
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    activeIndex.value = (activeIndex.value - 1 + count) % count
  } else if (event.key === 'Home') {
    event.preventDefault()
    activeIndex.value = 0
  } else if (event.key === 'End') {
    event.preventDefault()
    activeIndex.value = count - 1
  } else if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    const picked = LOCALE_OPTIONS[activeIndex.value]
    if (picked) choose(picked.id)
  } else if (event.key === 'Tab') {
    closeMenu()
  }
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (target && rootRef.value && !rootRef.value.contains(target)) {
    closeMenu()
  }
}

function onDocumentKeydown(event: KeyboardEvent) {
  if (open.value && event.key === 'Escape') {
    event.preventDefault()
    closeMenu(true)
  }
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocumentPointerDown)
  document.addEventListener('keydown', onDocumentKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeydown)
})
</script>

<template>
  <div ref="rootRef" class="locale-switcher relative inline-flex">
    <button
      ref="triggerRef"
      type="button"
      :class="[
        'locale-switcher-trigger inline-flex shrink-0 items-center justify-center gap-1.5 font-semibold transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400',
        props.variant === 'glass'
          ? 'canvas-pill locale-switcher-trigger--glass h-9 rounded-full px-3 text-xs tracking-wide backdrop-blur-md hover:scale-[1.03] active:scale-[0.97]'
          : props.variant === 'compact'
            ? 'theme-toolbar-btn locale-switcher-trigger--compact rounded-lg border border-gray-200 bg-white/90 px-2.5 py-1.5 text-xs text-gray-600 shadow-sm backdrop-blur-sm hover:bg-gray-100 hover:text-gray-900'
            : 'theme-toolbar-btn locale-switcher-trigger--default rounded-lg px-2.5 py-1.5 text-xs text-gray-600 hover:bg-gray-100 hover:text-gray-900',
      ]"
      :data-active="open ? 'true' : undefined"
      :aria-expanded="open"
      aria-haspopup="listbox"
      :aria-label="t('lang.select')"
      :title="t('lang.select')"
      @click="toggleMenu"
      @keydown="onTriggerKeydown"
    >
      <Globe :size="props.variant === 'glass' ? 14 : 15" class="shrink-0" aria-hidden="true" />
      <span class="whitespace-nowrap">{{ localeMeta.shortLabel }}</span>
      <ChevronDown
        :size="13"
        class="shrink-0 opacity-75 transition-transform duration-150"
        :class="{ 'rotate-180': open }"
        aria-hidden="true"
      />
    </button>

    <Transition name="locale-menu-fade">
      <ul
        v-if="open"
        ref="menuRef"
        role="listbox"
        tabindex="-1"
        :aria-label="t('lang.select')"
        :class="[
          'locale-switcher-menu absolute top-full z-[80] mt-2 min-w-[10.75rem] rounded-xl p-1.5 shadow-xl outline-none',
          props.align === 'left' ? 'left-0 origin-top-left' : 'right-0 origin-top-right',
          props.variant === 'glass' ? 'locale-switcher-menu--glass' : 'locale-switcher-menu--console',
        ]"
        @keydown="onMenuKeydown"
      >
        <li
          v-for="(opt, idx) in LOCALE_OPTIONS"
          :key="opt.id"
          role="option"
          :aria-selected="opt.id === locale"
          :data-selected="opt.id === locale ? 'true' : undefined"
          :data-active="idx === activeIndex ? 'true' : undefined"
          :class="[
            'locale-switcher-option flex cursor-pointer items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left text-xs font-medium transition-colors duration-100',
            props.variant === 'glass' ? 'locale-switcher-option--glass' : 'locale-switcher-option--console',
          ]"
          @click="choose(opt.id)"
          @mouseenter="activeIndex = idx"
        >
          <span class="truncate">{{ opt.label }}</span>
          <Check
            v-if="opt.id === locale"
            :size="14"
            class="locale-switcher-check shrink-0"
            aria-hidden="true"
          />
        </li>
      </ul>
    </Transition>
  </div>
</template>

<style scoped>
.locale-menu-fade-enter-active,
.locale-menu-fade-leave-active {
  transition: opacity 150ms ease, transform 150ms cubic-bezier(0.22, 1, 0.36, 1);
}

.locale-menu-fade-enter-from,
.locale-menu-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px) scale(0.97);
}

/* Console (default & compact) dropdown: follows active theme variables with crisp contrast */
.locale-switcher-menu--console {
  background-color: var(--t-panel, #ffffff);
  border: 1px solid var(--t-border, #e5e7eb);
  color: var(--t-text, #111827);
  box-shadow: 0 18px 40px rgb(15 23 42 / 0.14);
}

.locale-switcher-option--console {
  color: var(--t-text, #1f2937);
}

.locale-switcher-option--console:hover,
.locale-switcher-option--console[data-active='true'] {
  background-color: var(--t-subtle, #f3f4f6);
}

.locale-switcher-option--console[data-selected='true'],
.locale-switcher-option--console[data-selected='true']:hover {
  background-color: var(--t-accentSoft, #eff6ff);
  color: var(--t-accent, #2563eb);
  font-weight: 600;
}

:global(body.theme-dark .locale-switcher-menu--console) {
  background-color: var(--t-panel, rgb(24 24 27 / 0.96));
  border-color: var(--t-border, rgb(63 63 70));
  box-shadow: 0 20px 44px rgb(0 0 0 / 0.48);
}

:global(body.theme-dark .locale-switcher-option--console) {
  color: var(--t-text, rgb(244 244 245));
}

:global(body.theme-dark .locale-switcher-option--console:hover),
:global(body.theme-dark .locale-switcher-option--console[data-active='true']) {
  background-color: var(--t-subtle, rgb(39 39 42));
}

:global(body.theme-dark .locale-switcher-option--console[data-selected='true']),
:global(body.theme-dark .locale-switcher-option--console[data-selected='true']:hover) {
  background-color: var(--t-accentSoft, rgb(30 58 138 / 0.45));
  color: var(--t-accent, rgb(147 197 253));
}

/* Fullscreen canvas glass variant */
.locale-switcher-trigger--glass {
  border: 1px solid rgb(255 255 255 / 0.18);
  background-color: rgb(15 20 34 / 0.42);
  color: #ffffff;
}

.locale-switcher-trigger--glass:hover,
.locale-switcher-trigger--glass[data-active='true'] {
  background-color: rgb(15 20 34 / 0.62);
}

.locale-switcher-menu--glass {
  background-color: rgb(14 18 32 / 0.86);
  border: 1px solid rgb(255 255 255 / 0.18);
  color: #f8fafc;
  backdrop-filter: blur(22px) saturate(1.3);
  box-shadow: 0 20px 48px rgb(0 0 0 / 0.45);
}

.locale-switcher-option--glass {
  color: rgb(248 250 252 / 0.9);
}

.locale-switcher-option--glass:hover,
.locale-switcher-option--glass[data-active='true'] {
  background-color: rgb(255 255 255 / 0.12);
  color: #ffffff;
}

.locale-switcher-option--glass[data-selected='true'],
.locale-switcher-option--glass[data-selected='true']:hover {
  background-color: rgb(255 255 255 / 0.2);
  color: #ffffff;
  font-weight: 600;
}

/* Light canvas skins (e.g. Sky / daylight Mesh) */
:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-trigger--glass) {
  border-color: rgb(31 35 41 / 0.14);
  background-color: rgb(255 255 255 / 0.66);
  color: #1f2329;
}

:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-trigger--glass:hover),
:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-trigger--glass[data-active='true']) {
  background-color: rgb(255 255 255 / 0.86);
}

:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-menu--glass) {
  background-color: rgb(255 255 255 / 0.9);
  border-color: rgb(15 23 42 / 0.14);
  color: #1f2329;
  box-shadow: 0 18px 42px rgb(15 23 42 / 0.16);
}

:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-option--glass) {
  color: #1f2329;
}

:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-option--glass:hover),
:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-option--glass[data-active='true']) {
  background-color: rgb(15 23 42 / 0.07);
  color: #0f172a;
}

:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-option--glass[data-selected='true']),
:global(.lyrics-canvas[data-skin-tone='light'] .locale-switcher-option--glass[data-selected='true']:hover) {
  background-color: rgb(37 99 235 / 0.12);
  color: #1d4ed8;
  font-weight: 600;
}
</style>
