<script setup lang="ts">
import { computed } from 'vue'
import { Check, ListPlus, Loader2, Play, Plus } from 'lucide-vue-next'
import type { ActionFeedbackState } from '../composables/useActionFeedback'

const props = withDefaults(
  defineProps<{
    kind?: 'queue' | 'play' | 'queue-all'
    state?: ActionFeedbackState
    size?: number
    title?: string
    doneTitle?: string
    disabled?: boolean
    filled?: boolean
    unstyled?: boolean
  }>(),
  {
    kind: 'queue',
    state: 'idle',
    size: 16,
    title: '',
    doneTitle: '',
    disabled: false,
    filled: false,
    unstyled: false,
  },
)

const emit = defineEmits<{
  click: [event: MouseEvent]
}>()

const computedTitle = computed(() => {
  if (props.state === 'done' && props.doneTitle) return props.doneTitle
  return props.title
})

const stateClasses = computed(() => {
  const base = props.unstyled ? ['ts-action-btn'] : ['music-list-action', 'ts-action-btn']
  if (props.state === 'pending') {
    base.push('ts-action-btn--pending')
    if (!props.unstyled) base.push('music-list-action--pending')
  } else if (props.state === 'done') {
    base.push('ts-action-btn--done')
    if (!props.unstyled) base.push('music-list-action--done')
  } else if (props.state === 'error') {
    base.push('ts-action-btn--error')
    if (!props.unstyled) base.push('music-list-action--error')
  }
  return base
})

function onClick(event: MouseEvent) {
  if (props.disabled || props.state === 'pending') return
  emit('click', event)
}
</script>

<template>
  <button
    type="button"
    :class="stateClasses"
    :disabled="disabled || state === 'pending'"
    :aria-busy="state === 'pending' ? 'true' : undefined"
    :data-action-state="state"
    :title="computedTitle || undefined"
    :aria-label="computedTitle || undefined"
    @click="onClick"
  >
    <Transition name="action-icon-pop" mode="out-in">
      <Loader2 v-if="state === 'pending'" key="pending" :size="size" class="animate-spin shrink-0" />
      <Check v-else-if="state === 'done'" key="done" :size="size" class="shrink-0" :stroke-width="2.5" />
      <Play v-else-if="kind === 'play'" key="play" :size="size" class="shrink-0" :fill="filled ? 'currentColor' : 'none'" />
      <ListPlus v-else-if="kind === 'queue-all'" key="queue-all" :size="size" class="shrink-0" />
      <Plus v-else key="queue" :size="size" class="shrink-0" />
    </Transition>
    <slot v-if="state === 'done' && $slots['done-label']" name="done-label" />
    <slot v-else />
  </button>
</template>
