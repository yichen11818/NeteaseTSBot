<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, ChevronDown, Copy, ExternalLink, HelpCircle, LockKeyhole, LogIn } from 'lucide-vue-next'
import BrandLogo from '../components/BrandLogo.vue'
import LocaleSwitcher from '../components/LocaleSwitcher.vue'
import { login } from '../auth'
import { appConfig } from '../appConfig'
import { DOCS_URL } from '../projectLinks'
import { useI18n } from '../i18n'

const { isEn, bi } = useI18n()

const route = useRoute()
const router = useRouter()
const username = ref('admin')
const password = ref('')
const error = ref('')
const submitting = ref(false)
const helpOpen = ref(false)
const copiedId = ref('')

const faqUrl = computed(() => (isEn.value ? `${DOCS_URL}en/faq/` : `${DOCS_URL}faq/`))

const passwordCommands = computed(() => [
  {
    id: 'linux-init',
    label: bi('Linux / macOS 查看初始密码', 'Linux / macOS — Read initial password'),
    cmd: 'cat ./logs/initial-admin-password.txt',
  },
  {
    id: 'win-init',
    label: bi('Windows PowerShell 查看初始密码', 'Windows PowerShell — Read initial password'),
    cmd: 'Get-Content .\\logs\\initial-admin-password.txt',
  },
  {
    id: 'docker-reset',
    label: bi('Docker 忘记密码重置命令', 'Docker — Reset forgotten password'),
    cmd: 'docker compose -f docker-compose.prebuilt.yml exec backend python -m backend.admin_cli reset-password',
  },
])

async function copyCmd(id: string, text: string) {
  let ok = false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      ok = true
    }
  } catch {
    ok = false
  }
  if (!ok) {
    try {
      const el = document.createElement('textarea')
      el.value = text
      el.style.position = 'fixed'
      el.style.opacity = '0'
      document.body.appendChild(el)
      el.select()
      ok = document.execCommand('copy')
      document.body.removeChild(el)
    } catch {
      ok = false
    }
  }
  if (ok) {
    copiedId.value = id
    setTimeout(() => {
      if (copiedId.value === id) copiedId.value = ''
    }, 2000)
  }
}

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
    <div class="fixed right-4 top-3 z-50">
      <LocaleSwitcher variant="compact" align="right" />
    </div>
    <section class="theme-auth-panel w-full max-w-md bg-white border border-gray-200 rounded-lg shadow-sm p-7">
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

      <div class="mt-6 pt-5 border-t border-gray-100">
        <button
          type="button"
          class="flex w-full items-center justify-between gap-2 text-left text-xs font-medium text-gray-600 hover:text-blue-600 transition-colors"
          @click="helpOpen = !helpOpen"
        >
          <span class="inline-flex items-center gap-1.5">
            <HelpCircle :size="15" />
            {{ bi('找不到初始密码 / 忘记密码？一键复制查看命令', 'Need the initial password or forgot it? Copy commands') }}
          </span>
          <ChevronDown :size="15" :class="['transition-transform', helpOpen ? 'rotate-180' : '']" />
        </button>

        <div v-if="helpOpen" class="mt-3 space-y-2.5 text-xs">
          <p class="leading-5 text-gray-500">
            {{ bi('首次启动时后端会为 admin 生成一次性随机密码，并写入 logs/initial-admin-password.txt（首次改密后自动删除）。在服务器部署目录执行以下命令即可查看或重置：', 'On first boot, the backend writes a one-time random password for admin to logs/initial-admin-password.txt (auto-deleted after password change). Run in your deployment folder:') }}
          </p>
          <div
            v-for="item in passwordCommands"
            :key="item.id"
            class="rounded-md border border-gray-200 bg-gray-50 p-2.5"
          >
            <div class="flex items-center justify-between gap-2 mb-1">
              <span class="font-medium text-gray-700">{{ item.label }}</span>
              <button
                type="button"
                class="inline-flex items-center gap-1 rounded border border-gray-200 bg-white px-2 py-0.5 text-[11px] font-medium text-gray-700 hover:border-blue-300 hover:text-blue-600"
                @click="copyCmd(item.id, item.cmd)"
              >
                <Check v-if="copiedId === item.id" :size="12" class="text-emerald-600" />
                <Copy v-else :size="12" />
                {{ copiedId === item.id ? bi('已复制', 'Copied') : bi('复制', 'Copy') }}
              </button>
            </div>
            <code class="block overflow-x-auto whitespace-nowrap font-mono text-[11px] text-gray-800">{{ item.cmd }}</code>
          </div>
          <div class="pt-1 text-right">
            <a
              :href="faqUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
            >
              {{ bi('查看完整排错文档', 'Open Troubleshooting Docs') }}
              <ExternalLink :size="12" />
            </a>
          </div>
        </div>
      </div>
    </section>
  </main>
</template>
