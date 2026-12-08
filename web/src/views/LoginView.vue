<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Globe, LockKeyhole, LogIn } from 'lucide-vue-next'
import BrandLogo from '../components/BrandLogo.vue'
import { login } from '../auth'
import { appConfig } from '../appConfig'
import { useI18n } from '../i18n'

const { t, bi, toggleLocale } = useI18n()

const route = useRoute()
const router = useRouter()
const username = ref('admin')
const password = ref('')
const error = ref('')
const submitting = ref(false)

async function submit() {
  error.value = ''
  submitting.value = true
  try {
    const status = await login(username.value, password.value)
    if (status.must_change_password) {
      await router.replace('/change-password')
    } else {
      await router.replace(String(route.query.redirect || '/settings'))
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <main class="theme-auth-shell min-h-[100dvh] bg-gray-50 flex items-center justify-center px-4 py-10">
    <button
      type="button"
      @click="toggleLocale"
      class="theme-toolbar-btn fixed right-4 top-3 z-50 inline-flex items-center gap-1 rounded-lg border border-gray-200 bg-white/90 px-2.5 py-1.5 text-xs font-semibold text-gray-600 shadow-sm backdrop-blur-sm hover:bg-gray-100 hover:text-gray-900 transition-colors"
      :title="t('lang.switchTo')"
      :aria-label="t('lang.switchTo')"
    >
      <Globe :size="15" />
      <span>{{ t('lang.shortSwitch') }}</span>
    </button>
    <section class="theme-auth-panel w-full max-w-sm bg-white border border-gray-200 rounded-lg shadow-sm p-7">
      <div class="flex items-center gap-3 mb-7">
        <BrandLogo :size="42" />
        <div>
          <h1 class="text-xl font-bold text-gray-900">{{ appConfig.name }}</h1>
          <p class="text-sm text-gray-500">{{ bi('管理员登录', 'Admin Sign In') }}</p>
        </div>
      </div>

      <form class="space-y-5" @submit.prevent="submit">
        <label class="block">
          <span class="block text-sm font-medium text-gray-700 mb-1.5">{{ bi('用户名', 'Username') }}</span>
          <input v-model="username" autocomplete="username" class="input-field w-full" required />
        </label>
        <label class="block">
          <span class="block text-sm font-medium text-gray-700 mb-1.5">{{ bi('密码', 'Password') }}</span>
          <div class="relative">
            <LockKeyhole :size="17" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input v-model="password" type="password" autocomplete="current-password" class="input-field w-full pl-10" required autofocus />
          </div>
        </label>
        <p v-if="error" class="text-sm text-red-600" role="alert">{{ error }}</p>
        <button type="submit" class="btn-primary w-full justify-center" :disabled="submitting">
          <LogIn :size="18" />
          {{ submitting ? bi('正在登录', 'Signing in...') : bi('登录', 'Sign In') }}
        </button>
      </form>

      <p class="mt-6 pt-5 border-t border-gray-100 text-xs leading-5 text-gray-500">
        {{ bi('首次启动密码记录在后端启动日志和受保护的初始密码文件中。', 'The initial password is written to the backend startup logs and the protected initial password file.') }}
      </p>
    </section>
  </main>
</template>
