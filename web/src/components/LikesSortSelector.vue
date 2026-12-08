<script setup lang="ts">
import { computed } from 'vue'
import { Listbox, ListboxButton, ListboxOptions, ListboxOption } from '@headlessui/vue'
import { ArrowUpDown, Check, ChevronDown } from 'lucide-vue-next'
import type { LikesSortMode } from '../composables/useLikesDisplay'
import { useI18n } from '../i18n'

const { bi } = useI18n()
const props = defineProps<{ modelValue: LikesSortMode }>()
const emit = defineEmits<{ 'update:modelValue': [value: LikesSortMode] }>()
const options = computed<readonly { value: LikesSortMode; label: string }[]>(() => [
  { value: 'default', label: bi('顺序', 'Default order') },
  { value: 'added', label: bi('添加时间（新→旧）', 'Date added (newest)') },
  { value: 'name', label: bi('名称（A→Z）', 'Title (A→Z)') },
])
const label = computed(() => options.value.find(option => option.value === props.modelValue)?.label)
</script>

<template>
  <Listbox v-slot="{ open }" as="div" class="relative" :model-value="modelValue"
    @update:model-value="emit('update:modelValue', $event)">
    <ListboxButton :aria-label="bi('排序方式', 'Sort by')" :title="bi('排序方式', 'Sort by')"
      class="likes-sort-trigger inline-flex max-w-[38vw] items-center gap-2 rounded-full border border-gray-200 bg-white px-3 py-1.5 text-sm font-medium text-gray-600 shadow-sm hover:text-blue-600 transition-colors"
      :class="{ 'border-blue-200 text-blue-600': open }">
      <ArrowUpDown :size="15" class="shrink-0" aria-hidden="true" />
      <span class="truncate">{{ label }}</span>
      <ChevronDown :size="14" class="shrink-0 transition-transform" :class="{ 'rotate-180': open }" aria-hidden="true" />
    </ListboxButton>
    <ListboxOptions :aria-label="bi('排序方式', 'Sort by')"
      class="likes-sort-menu absolute right-0 z-30 mt-2 w-52 rounded-2xl border border-gray-200 bg-white p-1.5 shadow-xl outline-none">
      <ListboxOption v-for="option in options" :key="option.value" v-slot="{ active, selected }"
        as="template" :value="option.value">
        <li class="likes-sort-option flex cursor-pointer items-center justify-between rounded-xl px-3 py-2 text-sm transition-colors"
          :class="{ 'bg-blue-50 text-blue-600 font-medium': selected, 'bg-gray-100': active && !selected }">
          <span>{{ option.label }}</span>
          <Check v-if="selected" :size="15" aria-hidden="true" />
        </li>
      </ListboxOption>
    </ListboxOptions>
  </Listbox>
</template>

<style scoped>
:global(body[data-theme] .likes-sort-trigger),
:global(body[data-theme] .likes-sort-menu) {
  border-color: var(--t-border);
  background-color: var(--t-panel);
  color: var(--t-text);
}

:global(body[data-theme] .likes-sort-option[data-headlessui-state~='active']) {
  background-color: var(--t-subtle);
}

:global(body[data-theme] .likes-sort-option[aria-selected='true']) {
  color: var(--t-accent);
  background-color: var(--t-accentSoft);
}
</style>
