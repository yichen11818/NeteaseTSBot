<script setup lang="ts">
import { computed } from 'vue'
import { Loader2 } from 'lucide-vue-next'
import { useI18n } from '../i18n'

const props = withDefaults(defineProps<{
  size?: number
  text?: string
  fullScreen?: boolean
}>(), {
  size: 32,
  text: undefined,
  fullScreen: false
})

const { t } = useI18n()
const displayText = computed(() => (props.text === undefined ? t('common.loading') : props.text))
</script>

<template>
  <div 
    class="flex flex-col items-center justify-center p-4"
    :class="{ 'fixed inset-0 bg-white/80 z-50': fullScreen }"
  >
    <Loader2 
      class="animate-spin text-blue-600 mb-3" 
      :size="size"
    />
    <div v-if="displayText" class="text-gray-500 text-sm font-medium">
      {{ displayText }}
    </div>
  </div>
</template>
