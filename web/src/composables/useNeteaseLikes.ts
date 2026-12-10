import { ref } from 'vue'
import { apiGet } from '../api'
import { DEMO_MODE } from '../demoMode'
import { readServerStorage } from '../servers'
import {
  clearLegacyLocalStorageLikesCache,
  clearLikesCache,
  compactLikesData,
  currentLikesCacheKey,
  readLikesCache,
  writeLikesCache,
  type CompactLikesData,
} from '../utils/likesCache'

const USER_COOKIE_KEY = 'tsbot_user_netease_cookie'

async function requestLikes(useCache: boolean): Promise<CompactLikesData> {
  const cacheKey = currentLikesCacheKey()
  clearLegacyLocalStorageLikesCache(cacheKey)
  const cookie = readServerStorage(USER_COOKIE_KEY)
  if (!cookie && !DEMO_MODE) {
    await clearLikesCache(cacheKey)
    throw new Error('需要先设置网易云音乐 Cookie')
  }
  const cached = useCache ? await readLikesCache(cacheKey, cookie) : null
  if (cached) return cached
  const data = await apiGet<any>('/netease/likes?offset=0&limit=0', { 'X-Netease-Cookie': cookie })
  if (!Array.isArray(data?.songs) || data?.has_more !== false) {
    throw new Error('网易云收藏未完整加载，请刷新重试')
  }
  const compact = compactLikesData(data)
  await writeLikesCache(cacheKey, cookie, compact)
  return compact
}

export function useNeteaseLikes() {
  const error = ref('')
  const likes = ref<CompactLikesData | null>(null)
  const loading = ref(false)

  async function load(forceRefresh = false) {
    if (loading.value) return
    loading.value = true
    error.value = ''
    likes.value = null
    try {
      likes.value = await requestLikes(!forceRefresh)
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : String(cause)
    } finally {
      loading.value = false
    }
  }

  return { error, likes, loading, load }
}
