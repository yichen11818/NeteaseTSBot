import { createRouter, createWebHashHistory, createWebHistory, type RouteLocationNormalized } from 'vue-router'
import { DEMO_MODE } from './demoMode'
import SearchView from './views/SearchView.vue'
import LikesView from './views/LikesView.vue'
import FavoritesView from './views/FavoritesView.vue'
import PlaylistsView from './views/PlaylistsView.vue'
import PlaylistDetailView from './views/PlaylistDetailView.vue'
import QueueView from './views/QueueView.vue'
import HistoryView from './views/HistoryView.vue'
import LyricsView from './views/LyricsView.vue'
import SettingsView from './views/SettingsView.vue'
import ThemesView from './views/ThemesView.vue'
import LoginView from './views/LoginView.vue'
import ChangePasswordView from './views/ChangePasswordView.vue'
import { refreshAuth } from './auth'
import { routerBase } from './servers'

export const router = createRouter({
  history: DEMO_MODE ? createWebHashHistory(import.meta.env.BASE_URL) : createWebHistory(routerBase()),
  routes: [
    { path: '/', redirect: '/search' },
    { path: '/search', component: SearchView },
    { path: '/likes', component: LikesView },
    { path: '/favorites', component: FavoritesView },
    { path: '/playlists', component: PlaylistsView },
    { path: '/playlist/:id', component: PlaylistDetailView },
    { path: '/queue', component: QueueView },
    { path: '/history', component: HistoryView },
    { path: '/login', name: 'login', component: LoginView, meta: { authPage: true } },
    { path: '/change-password', name: 'change-password', component: ChangePasswordView, meta: { authPage: true, requiresAuth: true } },
    { path: '/settings', component: SettingsView, meta: { requiresAuth: true } },
    { path: '/setup', redirect: { path: '/settings', query: { group: 'teamspeak' } } },
    { path: '/cookie', redirect: { path: '/settings', query: { group: 'authorization' } } },
    { path: '/themes', component: ThemesView },
    { path: '/lyrics', component: LyricsView },
  ],
})

const AUTH_CHECK_TTL_MS = 30_000
let lastAuthCheck = 0

router.beforeEach(async (to: RouteLocationNormalized) => {
  // A forced check on every navigation put one round trip in front of each page
  // switch. Only guarded pages need a fresh answer; the rest reuse the cache and
  // refresh at most every 30s.
  const guarded = Boolean(to.meta.requiresAuth || to.meta.authPage) || to.name === 'login'
  const stale = Date.now() - lastAuthCheck > AUTH_CHECK_TTL_MS
  const status = await refreshAuth(guarded || stale)
  lastAuthCheck = Date.now()
  if (status.authenticated && status.must_change_password && to.name !== 'change-password') {
    return { name: 'change-password' }
  }
  if (to.meta.requiresAuth && !status.authenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.name === 'login' && status.authenticated) {
    return status.must_change_password ? { name: 'change-password' } : '/settings'
  }
  return true
})
