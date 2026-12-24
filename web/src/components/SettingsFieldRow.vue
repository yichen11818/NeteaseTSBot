<script setup lang="ts">
import { AlertCircle, Check, Eye, EyeOff, Undo2 } from 'lucide-vue-next'
import { formatSettingOption, useI18n } from '../i18n'

export interface SettingFieldItem {
  key: string
  group: string
  label: string
  type: 'string' | 'integer' | 'boolean' | 'secret' | 'password' | 'url' | 'select' | 'multiline'
  value: unknown
  configured: boolean
  sensitive: boolean
  restart: 'none' | 'voice' | 'backend'
  minimum: number | null
  maximum: number | null
  options: string[]
  help: string
}

const props = defineProps<{
  field: SettingFieldItem
  modelValue: unknown
  label: string
  help: string
  dirty?: boolean
  error?: string
  dependent?: boolean
  inactive?: boolean
  demoMode?: boolean
  revealed?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: unknown]
  'toggle-reveal': []
  'clear-secret': []
  'undo-clear-secret': []
}>()

const { bi } = useI18n()

function onBooleanChange(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).checked)
}

function onInput(event: Event) {
  const raw = (event.target as HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement).value
  if (props.field.type === 'integer') {
    if (raw === '') {
      emit('update:modelValue', '')
      return
    }
    const parsed = Number(raw)
    emit('update:modelValue', Number.isFinite(parsed) && /^-?\d+$/.test(raw.trim()) ? parsed : raw)
    return
  }
  emit('update:modelValue', raw)
}
</script>

<template>
  <div
    :class="[
      'settings-field-row transition-opacity',
      props.dependent ? 'settings-dependent-row pl-7 sm:pl-8' : 'px-4 sm:px-5',
      props.dependent ? 'pr-4 sm:pr-5' : '',
      props.inactive ? 'opacity-55 hover:opacity-95' : '',
      props.field.type === 'boolean'
        ? 'py-3.5 flex items-center justify-between gap-4 sm:gap-6'
        : [
            'py-3.5 grid md:grid-cols-[minmax(0,1fr)_minmax(240px,340px)] gap-2 md:gap-8',
            props.help || props.field.type === 'multiline' ? 'items-start' : 'md:items-center',
          ],
    ]"
  >
    <!-- Label & description -->
    <div class="min-w-0">
      <div class="flex flex-wrap items-center gap-1.5">
        <label :for="props.field.key" class="text-sm font-medium text-gray-900 cursor-pointer leading-snug">
          {{ props.label }}
        </label>
        <span
          v-if="props.dirty"
          class="inline-block h-1.5 w-1.5 rounded-full bg-blue-600 shrink-0"
          :title="bi('有未保存更改', 'Unsaved change')"
        />
        <span
          v-if="props.field.sensitive && props.modelValue === null"
          class="inline-flex items-center rounded-full border border-red-200 bg-red-50 px-1.5 py-0.5 text-[10px] font-medium text-red-700"
        >
          {{ bi('保存后清除', 'Will clear') }}
        </span>
        <span
          v-else-if="props.field.sensitive && props.field.configured"
          class="inline-flex items-center gap-0.5 rounded-full border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700"
        >
          <Check :size="10" />
          {{ bi('已配置', 'Configured') }}
        </span>
      </div>
      <p v-if="props.help" class="text-xs leading-5 text-gray-500 mt-0.5">
        {{ props.help }}
      </p>
      <p v-if="props.error && props.field.type === 'boolean'" class="mt-1.5 flex items-center gap-1 text-xs text-red-600">
        <AlertCircle :size="13" class="shrink-0" />
        <span>{{ props.error }}</span>
      </p>
    </div>

    <!-- Boolean pill switch -->
    <label
      v-if="props.field.type === 'boolean'"
      class="inline-flex items-center gap-2.5 cursor-pointer shrink-0 select-none"
    >
      <span
        :class="[
          'text-xs font-medium min-w-[2.5rem] text-right',
          props.modelValue ? 'text-blue-600' : 'text-gray-400',
        ]"
      >
        {{ props.modelValue ? bi('已开启', 'On') : bi('已关闭', 'Off') }}
      </span>
      <input
        :id="props.field.key"
        type="checkbox"
        class="fx-switch"
        :checked="Boolean(props.modelValue)"
        @change="onBooleanChange"
      />
    </label>

    <!-- Non-boolean inputs -->
    <div v-else class="min-w-0 w-full">
      <select
        v-if="props.field.type === 'select'"
        :id="props.field.key"
        :value="props.modelValue ?? ''"
        :class="['input-field !py-2 !px-3 text-sm w-full', props.error ? 'input-field-error' : '']"
        @change="onInput"
      >
        <option v-for="option in props.field.options" :key="option" :value="option">
          {{ formatSettingOption(props.field.key, option) }}
        </option>
      </select>

      <textarea
        v-else-if="props.field.type === 'multiline'"
        :id="props.field.key"
        :value="String(props.modelValue ?? '')"
        rows="3"
        :class="[
          'input-field !py-2 !px-3 text-sm w-full resize-y',
          props.field.key === 'backend.levels_thresholds' ? 'font-mono text-xs' : '',
          props.error ? 'input-field-error' : '',
        ]"
        @input="onInput"
      />

      <div v-else-if="props.field.sensitive" class="min-w-0">
        <div
          v-if="props.modelValue === null"
          class="flex items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50/70 px-3 py-2 text-xs text-red-700"
        >
          <span>{{ bi('已标记清除，点击保存/应用后生效', 'Marked for removal on save/apply') }}</span>
          <button
            type="button"
            class="inline-flex items-center gap-1 rounded px-2 py-0.5 font-medium text-red-700 hover:bg-red-100 shrink-0"
            @click="emit('undo-clear-secret')"
          >
            <Undo2 :size="12" />
            {{ bi('撤销', 'Undo') }}
          </button>
        </div>
        <div v-else class="flex items-center gap-2 min-w-0">
          <div class="relative flex-1 min-w-0">
            <input
              :id="props.field.key"
              :value="String(props.modelValue ?? '')"
              :type="props.revealed ? 'text' : 'password'"
              :placeholder="props.field.configured ? bi('留空表示保持当前值', 'Leave blank to keep current value') : bi('尚未配置', 'Not configured')"
              autocomplete="new-password"
              :disabled="props.demoMode"
              :class="['input-field !py-2 !pl-3 !pr-9 w-full font-mono text-sm', props.error ? 'input-field-error' : '']"
              @input="onInput"
            />
            <button
              type="button"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-700"
              :title="props.revealed ? bi('隐藏', 'Hide') : bi('显示', 'Show')"
              @click="emit('toggle-reveal')"
            >
              <EyeOff v-if="props.revealed" :size="16" />
              <Eye v-else :size="16" />
            </button>
          </div>
          <button
            v-if="props.field.configured && !props.demoMode"
            type="button"
            class="btn-secondary !px-2.5 !py-2 text-xs text-red-600 hover:text-red-700 hover:bg-red-50 shrink-0"
            @click="emit('clear-secret')"
          >
            {{ bi('清除', 'Clear') }}
          </button>
        </div>
      </div>

      <input
        v-else
        :id="props.field.key"
        :value="props.modelValue ?? ''"
        :type="props.field.type === 'integer' ? 'number' : props.field.type === 'url' ? 'url' : 'text'"
        :min="props.field.minimum ?? undefined"
        :max="props.field.maximum ?? undefined"
        :class="[
          'input-field !py-2 !px-3 text-sm w-full',
          props.field.type === 'integer' ? 'tabular-nums' : '',
          props.error ? 'input-field-error' : '',
        ]"
        @input="onInput"
      />

      <p v-if="props.error" class="mt-1.5 flex items-center gap-1 text-xs text-red-600">
        <AlertCircle :size="13" class="shrink-0" />
        <span>{{ props.error }}</span>
      </p>
    </div>
  </div>
</template>
