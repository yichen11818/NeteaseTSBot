<template>
  <div :class="embedded ? 'theme-authorization-settings' : 'h-full flex flex-col bg-gray-50'">
    <!-- Header -->
    <div v-if="!embedded" class="bg-white/80 backdrop-blur-md border-b border-gray-200 px-6 py-4 sticky top-0 z-20 shadow-sm transition-all duration-300">
      <div class="flex items-center gap-4">
        <h1 class="text-2xl font-bold text-gray-900 tracking-tight flex items-center gap-2">
          <Settings :size="28" class="text-blue-600" />
          {{ bi('系统设置', 'System Settings') }}
        </h1>
        <span class="text-sm text-gray-500 hidden md:inline-block border-l border-gray-200 pl-4 h-5 leading-5">
          {{ bi('管理您的网易云、QQ音乐、酷狗、B站登录状态和系统配置', 'Manage your Netease, QQ Music, Kugou, and Bilibili sessions and system settings') }}
        </span>
      </div>
    </div>

    <!-- Content -->
    <div :class="embedded ? '' : 'flex-1 overflow-y-auto px-4 md:px-6 py-4 md:py-6 pb-24 scrollbar-thin'">
      <div :class="embedded ? 'space-y-4' : 'max-w-4xl mx-auto space-y-6 md:space-y-8 fade-in'">
        <!-- Status Banner -->
        <div v-if="status" class="status-info animate-fade-in shadow-sm rounded-xl border-blue-100 bg-blue-50/50">
          <div class="flex-shrink-0">
            <Info :size="20" />
          </div>
          <span class="font-medium text-blue-700">{{ status }}</span>
        </div>

        <!-- User Login Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <User :size="200" class="text-black" />
          </div>
          
          <div :class="embedded ? 'p-4 md:p-5 relative z-10' : 'p-5 md:p-8 relative z-10'">
            <div :class="embedded ? 'flex items-center justify-between mb-4' : 'flex items-center justify-between mb-6 md:mb-8'">
              <div>
                <h2 :class="embedded ? 'text-base font-semibold text-gray-900 flex items-center gap-2.5' : 'text-xl font-bold text-gray-900 flex items-center gap-3'">
                  {{ bi('用户登录', 'User Login') }}
                  <span 
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      userCookie 
                        ? 'bg-green-50 text-green-700 border-green-200' 
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ userCookie ? bi('已登录', 'Signed in') : bi('未登录', 'Not signed in') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('登录以获取您的歌单和收藏列表（Cookie 存储在本地）', 'Sign in to access your Netease playlists and liked songs (cookie is stored locally in this browser)') }}</p>
              </div>
            </div>

            <div class="flex flex-col md:flex-row gap-8">
              <div class="flex-1 space-y-6">
                <div class="flex flex-wrap gap-3">
                  <button @click="startUserQr" class="btn-primary shadow-blue-200">
                    <QrCode :size="18" />
                    {{ bi('扫码登录', 'QR Code Login') }}
                  </button>
                  <button @click="load" class="btn-secondary">
                    <RefreshCw :size="18" />
                    {{ bi('刷新状态', 'Refresh Status') }}
                  </button>
                  <button 
                    v-if="userCookie" 
                    @click="clearUserCookie" 
                    class="btn-secondary text-red-600 hover:text-red-700 hover:bg-red-50 hover:border-red-200"
                  >
                    <LogOut :size="18" />
                    {{ bi('退出登录', 'Sign Out') }}
                  </button>
                </div>
                
                <div v-if="userCookie" class="p-4 bg-gray-50/50 rounded-xl border border-gray-100 text-sm text-gray-500 break-all font-mono leading-relaxed">
                  <div class="flex items-center gap-2 mb-2 text-gray-700 font-medium">
                    <CheckCircle2 :size="14" class="text-green-500" />
                    {{ bi('Cookie 已保存', 'Cookie saved') }}
                  </div>
                  {{ userCookie.substring(0, 50) }}...
                </div>
              </div>

              <div 
                v-if="userQrImg" 
                class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
              >
                <img :src="userQrImg" alt="user qr" class="w-48 h-48 object-contain rounded-lg" />
                <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                  <Smartphone :size="16" />
                  {{ bi('请使用网易云 App 扫码', 'Scan with the Netease Cloud Music app') }}
                </span>
              </div>
            </div>
          </div>
        </section>

        <!-- Admin Login Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div :class="embedded ? 'p-4 md:p-5 relative z-10' : 'p-5 md:p-8 relative z-10'">
            <div :class="embedded ? 'flex items-center justify-between mb-4' : 'flex items-center justify-between mb-6 md:mb-8'">
              <div>
                <h2 :class="embedded ? 'text-base font-semibold text-gray-900 flex items-center gap-2.5' : 'text-xl font-bold text-gray-900 flex items-center gap-3'">
                  {{ bi('后台播放授权', 'Netease Server Authorization') }}
                  <span 
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      adminStatus 
                        ? 'bg-green-50 text-green-700 border-green-200' 
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ adminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端播放音乐（Cookie 加密存储在服务器，不做返回）', 'Used for server-side music playback (cookie is encrypted on the server and never returned)') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>
                  
                  <div v-if="adminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>
                </div>

                <div 
                  v-if="adminQrImg" 
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="adminQrImg" alt="admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用网易云 App 扫码', 'Scan with the Netease Cloud Music app') }}
                  </span>
                </div>
              </div>

              <!-- Manual Cookie Input -->
              <div :class="embedded ? 'pt-5 border-t border-gray-100' : 'pt-8 border-t border-gray-100'">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input 
                    v-model="adminManualCookie" 
                    type="text" 
                    :placeholder="bi('输入 Cookie 字符串 (MUSIC_U=...)', 'Paste Cookie string (MUSIC_U=...)')" 
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('如果扫码无法使用，您可以手动输入 Cookie。请确保 Cookie 包含 MUSIC_U 字段。', 'If QR login is unavailable, paste your cookie manually. Make sure it includes the MUSIC_U field.') }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- QQ Music Admin Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div :class="embedded ? 'p-4 md:p-5 relative z-10' : 'p-5 md:p-8 relative z-10'">
            <div :class="embedded ? 'flex items-center justify-between mb-4' : 'flex items-center justify-between mb-6 md:mb-8'">
              <div>
                <h2 :class="embedded ? 'text-base font-semibold text-gray-900 flex items-center gap-2.5' : 'text-xl font-bold text-gray-900 flex items-center gap-3'">
                  {{ bi('QQ音乐后台授权', 'QQ Music Server Authorization') }}
                  <span
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      qqAdminStatus
                        ? 'bg-green-50 text-green-700 border-green-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ qqAdminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端点歌播放（Cookie 加密存储在服务器，不做返回）', 'Used for server-side playback (cookie is encrypted on the server and never returned)') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startQQAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>

                  <div v-if="qqAdminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>

                  <!-- Managed Auto-Renewal Status Panel -->
                  <div
                    v-if="qqAdminStatus || qqSession"
                    class="rounded-2xl border border-gray-200 bg-gray-50/70 p-4 md:p-5 space-y-3"
                  >
                    <div class="flex flex-wrap items-center justify-between gap-3">
                      <div class="flex items-center gap-2">
                        <Clock :size="15" class="text-gray-500" />
                        <span class="text-sm font-bold text-gray-900">
                          {{ bi('托管自动续期状态', 'Managed Auto-Renewal Status') }}
                        </span>
                        <span
                          :class="[
                            'text-xs px-2.5 py-0.5 rounded-full font-semibold border',
                            qqRenewalBadgeClass(qqSession?.renewal_status),
                          ]"
                        >
                          {{ qqRenewalLabel(qqSession?.renewal_status) }}
                        </span>
                      </div>
                      <button
                        type="button"
                        @click="refreshQQAdminSession"
                        :disabled="qqRefreshing || !qqAdminStatus"
                        class="btn-secondary text-xs py-1.5 px-3 disabled:opacity-50"
                      >
                        <RefreshCw :size="14" :class="{ 'animate-spin': qqRefreshing }" />
                        {{ qqRefreshing ? bi('续期中…', 'Refreshing…') : bi('立即续期', 'Refresh Now') }}
                      </button>
                    </div>

                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs text-gray-600">
                      <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
                        <div class="text-gray-400">{{ bi('登录账号 (UIN)', 'Account (UIN)') }}</div>
                        <div class="font-mono font-medium text-gray-800 mt-0.5 truncate">
                          {{ qqSession?.uin || '—' }}
                        </div>
                      </div>
                      <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
                        <div class="text-gray-400">{{ bi('最近续期时间', 'Last Refreshed') }}</div>
                        <div class="font-mono font-medium text-gray-800 mt-0.5 truncate">
                          {{ formatSessionTime(qqSession?.last_refresh_at || qqSession?.authorized_at) }}
                        </div>
                      </div>
                      <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
                        <div class="text-gray-400">{{ bi('下次计划续期', 'Next Scheduled Refresh') }}</div>
                        <div class="font-mono font-medium text-gray-800 mt-0.5 truncate">
                          {{ formatSessionTime(qqSession?.next_refresh_at) }}
                        </div>
                      </div>
                    </div>

                    <div
                      v-if="qqSession?.renewal_status === 'reauth_required' || qqSession?.last_error"
                      :class="[
                        'flex items-start gap-2 rounded-xl border px-3 py-2 text-xs',
                        qqSession?.renewal_status === 'reauth_required'
                          ? 'border-red-200 bg-red-50 text-red-700'
                          : 'border-amber-200 bg-amber-50 text-amber-800',
                      ]"
                    >
                      <AlertCircle :size="15" class="shrink-0 mt-0.5" />
                      <span>
                        {{
                          qqSession?.last_error ||
                          bi('QQ 音乐托管登录已失效，请重新点击上方「扫码授权」。', 'QQ Music managed session expired. Please authorize again via QR code.')
                        }}
                      </span>
                    </div>
                    <p
                      v-else-if="qqSession?.renewal_status === 'cookie_only'"
                      class="text-xs text-gray-500 leading-relaxed"
                    >
                      {{
                        bi(
                          '当前为手动 Cookie 模式，不具备自动续期凭据；如需 24 小时定时托管续期，请使用上方「扫码授权」。',
                          'Currently in manual cookie mode without refresh credentials. Use QR Authorization above to enable 24h managed auto-renewal.',
                        )
                      }}
                    </p>
                  </div>
                </div>

                <div
                  v-if="qqAdminQrImg"
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="qqAdminQrImg" alt="qq admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用手机 QQ 扫码', 'Scan with the mobile QQ app') }}
                  </span>
                </div>
              </div>

              <!-- Manual Cookie Input -->
              <div :class="embedded ? 'pt-5 border-t border-gray-100' : 'pt-8 border-t border-gray-100'">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input
                    v-model="qqAdminManualCookie"
                    type="text"
                    :placeholder="bi('输入 Cookie 字符串 (uin=...; p_skey=... 等)', 'Paste Cookie string (uin=...; p_skey=... etc.)')"
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setQQAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('QQ音乐获取播放链接通常需要登录态 cookie。', 'Resolving QQ Music playback URLs usually requires a signed-in cookie.') }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Bilibili Admin Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div :class="embedded ? 'p-4 md:p-5 relative z-10' : 'p-5 md:p-8 relative z-10'">
            <div :class="embedded ? 'flex items-center justify-between mb-4' : 'flex items-center justify-between mb-6 md:mb-8'">
              <div>
                <h2 :class="embedded ? 'text-base font-semibold text-gray-900 flex items-center gap-2.5' : 'text-xl font-bold text-gray-900 flex items-center gap-3'">
                  {{ bi('B站后台授权', 'Bilibili Server Authorization') }}
                  <span
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      bilibiliAdminStatus
                        ? 'bg-green-50 text-green-700 border-green-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ bilibiliAdminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端登录态接口；AI 字幕默认走播放器接口，Chromium 仅作可选兜底', 'Used for authenticated server requests; AI subtitles use the player API by default, with Chromium as an optional fallback') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startBilibiliAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>

                  <div v-if="bilibiliAdminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>

                  <div class="rounded-2xl border border-gray-200 bg-gray-50/60 p-4 md:p-5 space-y-3">
                    <div class="flex items-start justify-between gap-4">
                      <div>
                        <h3 class="text-sm font-bold text-gray-900 flex items-center gap-2">
                          <Puzzle :size="16" class="text-gray-400" />
                          {{ bi('AI 字幕兜底（可选）', 'AI Subtitle Fallback (Optional)') }}
                        </h3>
                        <p class="text-xs text-gray-500 mt-1 leading-relaxed">
                          {{ bi('关闭时不需要 Chromium，字幕直接走登录态播放器接口；开启后仅在同一 Cookie 下拿不到字幕轨时，才用浏览器补抓。', 'When off, Chromium is not required and subtitles are fetched via the authenticated player API. When on, a browser is only used if the API returns no subtitle tracks for the same cookie.') }}
                        </p>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        :aria-checked="bilibiliPlaywrightEnabled"
                        @click="toggleBilibiliPlaywright"
                        :class="[
                          'relative inline-flex h-6 w-11 flex-shrink-0 items-center rounded-full transition-colors',
                          bilibiliPlaywrightEnabled ? 'bg-blue-600' : 'bg-gray-300'
                        ]"
                      >
                        <span
                          :class="[
                            'inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform',
                            bilibiliPlaywrightEnabled ? 'translate-x-5' : 'translate-x-0.5'
                          ]"
                        />
                      </button>
                    </div>

                    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-medium">
                      <span :class="bilibiliPlaywrightDependencyInstalled ? 'text-green-600' : 'text-amber-600'">
                        {{ bi('Python 包：', 'Python package: ') }}{{ bilibiliPlaywrightDependencyInstalled ? bi('已安装', 'Installed') : bi('未安装', 'Not installed') }}
                      </span>
                      <span :class="bilibiliPlaywrightBrowserInstalled ? 'text-green-600' : 'text-amber-600'">
                        {{ bi('Chromium：', 'Chromium: ') }}{{ bilibiliPlaywrightBrowserInstalled ? bi('已就绪', 'Ready') : bi('未安装', 'Not installed') }}
                      </span>
                    </div>

                    <div class="flex flex-wrap items-center gap-2">
                      <button
                        @click="installBilibiliChromium"
                        :disabled="bilibiliPlaywrightInstalling || !bilibiliPlaywrightDependencyInstalled"
                        class="btn-secondary text-xs"
                      >
                        <Download :size="14" />
                        {{
                          bilibiliPlaywrightInstalling
                            ? bi('安装中…', 'Installing…')
                            : bilibiliPlaywrightBrowserInstalled
                              ? bi('重新安装 Chromium', 'Reinstall Chromium')
                              : bi('一键下载 Chromium', 'Download Chromium')
                        }}
                      </button>
                      <span v-if="bilibiliPlaywrightInstallMessage" class="text-xs text-gray-500">
                        {{ bilibiliPlaywrightInstallMessage }}
                      </span>
                    </div>

                    <pre
                      v-if="bilibiliPlaywrightLog"
                      class="max-h-32 overflow-auto rounded-lg bg-gray-900 p-3 text-[11px] leading-relaxed text-gray-200"
                    >{{ bilibiliPlaywrightLog }}</pre>
                  </div>
                </div>

                <div
                  v-if="bilibiliAdminQrImg"
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="bilibiliAdminQrImg" alt="bilibili admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用哔哩哔哩 App 扫码', 'Scan with the Bilibili app') }}
                  </span>
                </div>
              </div>

              <div class="pt-8 border-t border-gray-100">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input
                    v-model="bilibiliAdminManualCookie"
                    type="text"
                    :placeholder="bi('输入 B站 Cookie 字符串 (SESSDATA=...; bili_jct=... 等)', 'Paste Bilibili Cookie string (SESSDATA=...; bili_jct=... etc.)')"
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setBilibiliAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('B站 AI 字幕常常和登录态、账号灰度相关联，建议优先使用扫码登录。', 'Bilibili AI subtitles often depend on login status and account rollout; QR login is recommended.') }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Kugou Music Admin Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div :class="embedded ? 'p-4 md:p-5 relative z-10' : 'p-5 md:p-8 relative z-10'">
            <div :class="embedded ? 'flex items-center justify-between mb-4' : 'flex items-center justify-between mb-6 md:mb-8'">
              <div>
                <h2 :class="embedded ? 'text-base font-semibold text-gray-900 flex items-center gap-2.5' : 'text-xl font-bold text-gray-900 flex items-center gap-3'">
                  {{ bi('酷狗音乐后台授权（可选）', 'Kugou Music Server Authorization (Optional)') }}
                  <span
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      kugouAdminStatus
                        ? 'bg-green-50 text-green-700 border-green-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ kugouAdminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">
                  {{ bi('酷狗直连搜索与试听默认免登录；如需 VIP/高音质播放或减少风控，可扫码或手动配置登录 Cookie', 'Kugou direct search works without login; sign in optionally for VIP/higher quality or to reduce verification prompts') }}
                </p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startKugouAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                    <button
                      v-if="kugouAdminStatus"
                      @click="clearKugouAdminCookie"
                      class="btn-secondary text-red-600 hover:text-red-700 hover:bg-red-50 hover:border-red-200"
                    >
                      <LogOut :size="18" />
                      {{ bi('清除授权', 'Clear Auth') }}
                    </button>
                  </div>

                  <div v-if="kugouAdminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    <span>
                      {{
                        kugouNickname
                          ? bi(`服务器已授权酷狗账号：${kugouNickname}`, `Kugou authorized on server: ${kugouNickname}`)
                          : bi('服务器已配置酷狗 Cookie', 'Kugou cookie configured on server')
                      }}
                    </span>
                  </div>
                </div>

                <div
                  v-if="kugouQrImg || kugouQrUrl"
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img v-if="kugouQrImg" :src="kugouQrImg" alt="kugou admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <a
                    v-else
                    :href="kugouQrUrl"
                    target="_blank"
                    rel="noreferrer"
                    class="text-xs text-blue-600 underline break-all max-w-[12rem]"
                  >
                    {{ kugouQrUrl }}
                  </a>
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用酷狗音乐 App 扫码', 'Scan with the Kugou Music app') }}
                  </span>
                </div>
              </div>

              <div class="pt-8 border-t border-gray-100">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input
                    v-model="kugouManualCookie"
                    type="text"
                    :placeholder="bi('输入酷狗 Cookie (token=...; userid=...)', 'Paste Kugou Cookie (token=...; userid=...)')"
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setKugouAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { apiDelete, apiGet, apiPost } from '../api'
import { readServerStorage, removeServerStorage, writeServerStorage } from '../servers'
import { clearLegacyLocalStorageLikesCache, clearLikesCache } from '../utils/likesCache'
import { useI18n } from '../i18n'
import { 
  Settings, 
  Info, 
  User, 
  QrCode, 
  RefreshCw, 
  LogOut, 
  CheckCircle2, 
  Smartphone, 
  Shield, 
  Terminal, 
  AlertCircle,
  Clock,
  Download,
  Puzzle
} from 'lucide-vue-next'

withDefaults(defineProps<{ embedded?: boolean }>(), {
  embedded: false,
})

const { bi } = useI18n()
const USER_COOKIE_KEY = 'tsbot_user_netease_cookie'

const userCookie = ref(readServerStorage(USER_COOKIE_KEY))
const userQrKey = ref('')
const userQrImg = ref('')

const adminStatus = ref<boolean>(false)
const adminQrKey = ref('')
const adminQrImg = ref('')

const qqAdminStatus = ref<boolean>(false)
const qqSession = ref<any>(null)
const qqRefreshing = ref<boolean>(false)
const qqAdminQrKey = ref('')
const qqAdminQrImg = ref('')
const qqAdminPtqrtoken = ref('')
const qqAdminPtLoginSig = ref('')
const qqAdminAuthUrl = ref('')
const kugouAdminStatus = ref<boolean>(false)
const kugouNickname = ref('')
const kugouQrKey = ref('')
const kugouQrImg = ref('')
const kugouQrUrl = ref('')
const kugouManualCookie = ref('')
const bilibiliAdminStatus = ref<boolean>(false)
const bilibiliAdminQrSessionId = ref('')
const bilibiliAdminQrImg = ref('')
const bilibiliPlaywrightDependencyInstalled = ref(false)
const bilibiliPlaywrightBrowserInstalled = ref(false)
const bilibiliPlaywrightEnabled = ref(false)
const bilibiliPlaywrightInstalling = ref(false)
const bilibiliPlaywrightInstallMessage = ref('')
const bilibiliPlaywrightLog = ref('')
let bilibiliPlaywrightTimer: number | null = null

const adminManualCookie = ref('')
const qqAdminManualCookie = ref('')
const bilibiliAdminManualCookie = ref('')

const status = ref('')

let isUnmounted = false

let userTimer: number | null = null
let adminTimer: number | null = null
let qqAdminTimer: number | null = null
let kugouAdminTimer: number | null = null
let bilibiliAdminTimer: number | null = null

let userQrGen = 0
let adminQrGen = 0
let qqQrGen = 0
let kugouQrGen = 0
let biliQrGen = 0

let userCheckingGen = 0
let adminCheckingGen = 0
let qqAdminCheckingGen = 0
let kugouAdminCheckingGen = 0
let bilibiliAdminCheckingGen = 0

function getAdminHeaders(): Record<string, string> {
  return {}
}

async function load() {
  status.value = ''
  userCookie.value = readServerStorage(USER_COOKIE_KEY)

  const [neteaseRes, qqRes, kugouRes, biliRes] = await Promise.allSettled([
    apiGet<{ admin_cookie_set: boolean }>('/admin/status'),
    apiGet<{ admin_cookie_set: boolean; session?: any }>('/admin/qqmusic/status', getAdminHeaders()),
    apiGet<any>('/admin/kugou/status', getAdminHeaders()),
    apiGet<any>('/admin/bilibili/status', getAdminHeaders()),
  ])
  if (isUnmounted) return

  adminStatus.value = neteaseRes.status === 'fulfilled' && !!neteaseRes.value?.admin_cookie_set

  if (qqRes.status === 'fulfilled') {
    qqAdminStatus.value = !!qqRes.value?.admin_cookie_set
    qqSession.value = qqRes.value?.session || null
  } else {
    qqAdminStatus.value = false
    qqSession.value = null
  }

  if (kugouRes.status === 'fulfilled') {
    kugouAdminStatus.value = !!kugouRes.value?.admin_cookie_set || !!kugouRes.value?.logged_in
    kugouNickname.value = String(kugouRes.value?.nickname || '')
  } else {
    kugouAdminStatus.value = false
    kugouNickname.value = ''
  }

  if (biliRes.status === 'fulfilled') {
    const bst = biliRes.value
    bilibiliAdminStatus.value = !!bst?.admin_cookie_set
    bilibiliPlaywrightDependencyInstalled.value = !!bst?.playwright_dependency_installed
    bilibiliPlaywrightBrowserInstalled.value = !!bst?.playwright_browser_installed
    bilibiliPlaywrightEnabled.value = !!bst?.playwright_fallback_enabled
    bilibiliPlaywrightInstalling.value = !!bst?.playwright_install_running
    bilibiliPlaywrightInstallMessage.value = String(bst?.playwright_install_message || '')
    bilibiliPlaywrightLog.value = String(bst?.playwright_install_log_tail || '')
    if (bilibiliPlaywrightInstalling.value) startPlaywrightInstallPoll()
  } else {
    bilibiliAdminStatus.value = false
    bilibiliPlaywrightDependencyInstalled.value = false
    bilibiliPlaywrightBrowserInstalled.value = false
    bilibiliPlaywrightEnabled.value = false
    bilibiliPlaywrightInstalling.value = false
    bilibiliPlaywrightInstallMessage.value = ''
    bilibiliPlaywrightLog.value = ''
  }
}

function applyPlaywrightInstallState(state: any) {
  if (!state) return
  const running = !!state.running || state.state === 'running'
  bilibiliPlaywrightInstalling.value = running
  bilibiliPlaywrightInstallMessage.value = String(state.message || '')
  bilibiliPlaywrightLog.value = String(state.log_tail || '')
  if (state.state === 'success') {
    bilibiliPlaywrightBrowserInstalled.value = true
  }
}

function stopPlaywrightInstallPoll() {
  if (bilibiliPlaywrightTimer !== null) {
    window.clearInterval(bilibiliPlaywrightTimer)
    bilibiliPlaywrightTimer = null
  }
}

async function pollPlaywrightInstall() {
  if (isUnmounted) {
    stopPlaywrightInstallPoll()
    return
  }
  try {
    const state = await apiGet<any>('/admin/bilibili/playwright/install', getAdminHeaders())
    if (isUnmounted) {
      stopPlaywrightInstallPoll()
      return
    }
    applyPlaywrightInstallState(state)
    if (!bilibiliPlaywrightInstalling.value) {
      stopPlaywrightInstallPoll()
      if (state?.state === 'success') await load()
    }
  } catch {
    stopPlaywrightInstallPoll()
  }
}

function startPlaywrightInstallPoll() {
  stopPlaywrightInstallPoll()
  if (isUnmounted) return
  bilibiliPlaywrightTimer = window.setInterval(pollPlaywrightInstall, 2000)
}

async function installBilibiliChromium() {
  status.value = ''
  try {
    const state = await apiPost<any>('/admin/bilibili/playwright/install', {}, getAdminHeaders())
    if (isUnmounted) return
    applyPlaywrightInstallState(state)
    startPlaywrightInstallPoll()
  } catch (e: any) {
    if (isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function toggleBilibiliPlaywright() {
  const next = !bilibiliPlaywrightEnabled.value
  bilibiliPlaywrightEnabled.value = next
  try {
    await apiPost<any>('/admin/bilibili/playwright/toggle', { enabled: next }, getAdminHeaders())
  } catch (e: any) {
    bilibiliPlaywrightEnabled.value = !next
    status.value = String(e?.message ?? e)
  }
}

async function setAdminCookie() {
  status.value = ''
  try {
    const cookie = adminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/cookie', { cookie }, getAdminHeaders())
    adminManualCookie.value = ''
    status.value = 'admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function startQQAdminQr() {
  const gen = ++qqQrGen
  status.value = ''
  try {
    stopQQAdminPoll()
    qqAdminCheckingGen = 0
    qqAdminQrImg.value = ''
    qqAdminAuthUrl.value = ''
    qqAdminQrKey.value = ''
    qqAdminPtqrtoken.value = ''
    qqAdminPtLoginSig.value = ''

    const keyRes = await apiGet<any>('/qqmusic/login/qr/key')
    if (gen !== qqQrGen || isUnmounted) return

    const imgBase64 = String(keyRes?.qr_image_base64 || '')
    qqAdminQrImg.value = imgBase64 ? `data:image/png;base64,${imgBase64}` : String(keyRes?.qr_url || '')
    qqAdminQrKey.value = String(keyRes?.qr_key || '')
    qqAdminPtqrtoken.value = String(keyRes?.ptqrtoken || '')
    qqAdminPtLoginSig.value = String(keyRes?.pt_login_sig || '')

    if (!qqAdminQrKey.value || !qqAdminPtqrtoken.value) throw new Error('failed to get qqmusic qr key')

    status.value = 'qqmusic admin qr created'
    stopQQAdminPoll()
    qqAdminTimer = window.setInterval(() => {
      void checkQQAdminQr(gen)
    }, 1500)
  } catch (e: any) {
    if (gen !== qqQrGen || isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function checkQQAdminQr(gen: number) {
  if (isUnmounted || gen !== qqQrGen || qqAdminCheckingGen === gen || !qqAdminQrKey.value || !qqAdminPtqrtoken.value) {
    return
  }
  qqAdminCheckingGen = gen
  try {
    const r = await apiGet<any>(
      `/qqmusic/login/qr/check?qr_key=${encodeURIComponent(qqAdminQrKey.value)}` +
        `&ptqrtoken=${encodeURIComponent(qqAdminPtqrtoken.value)}` +
        `&pt_login_sig=${encodeURIComponent(qqAdminPtLoginSig.value)}`
    )
    if (gen !== qqQrGen || isUnmounted) return
    const st = String(r?.status || '')

    if (st === 'waiting') {
      status.value = 'qqmusic qr waiting'
      return
    }
    if (st === 'scanning') {
      status.value = 'qqmusic qr scanned (confirm on phone)'
      return
    }
    if (st === 'expired') {
      stopQQAdminPoll()
      qqAdminQrImg.value = ''
      qqAdminQrKey.value = ''
      status.value = 'qqmusic qr expired'
      return
    }
    if (st === 'success') {
      stopQQAdminPoll()
      qqAdminQrImg.value = ''
      qqAdminQrKey.value = ''
      const authUrl = String(r?.auth_url || '')
      if (!authUrl) throw new Error('authorized but auth_url is empty')

      qqAdminAuthUrl.value = authUrl
      await apiPost<any>('/admin/qqmusic/qr/confirm', { auth_url: authUrl }, getAdminHeaders())
      if (gen !== qqQrGen || isUnmounted) return
      await load()
      if (gen !== qqQrGen || isUnmounted) return
      status.value = 'qqmusic admin authorized (cookie saved server-side)'
      return
    }

    status.value = `qqmusic qr unknown: status=${st}`
  } catch (e: any) {
    if (gen !== qqQrGen || isUnmounted) return
    stopQQAdminPoll()
    qqAdminQrImg.value = ''
    status.value = String(e?.message ?? e)
  } finally {
    if (qqAdminCheckingGen === gen) {
      qqAdminCheckingGen = 0
    }
  }
}

function qqRenewalLabel(state?: string): string {
  switch (state) {
    case 'scheduled':
      return bi('自动续期运行中', 'Auto-Renewal Active')
    case 'retrying':
      return bi('重试中', 'Retrying')
    case 'reauth_required':
      return bi('需重新扫码', 'Re-Auth Required')
    case 'cookie_only':
      return bi('仅手动 Cookie', 'Manual Cookie Only')
    case 'disabled':
      return bi('已关闭自动续期', 'Auto-Renewal Disabled')
    default:
      return bi('未授权', 'Not Authorized')
  }
}

function qqRenewalBadgeClass(state?: string): string {
  switch (state) {
    case 'scheduled':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200'
    case 'retrying':
      return 'bg-amber-50 text-amber-700 border-amber-200'
    case 'reauth_required':
      return 'bg-red-50 text-red-700 border-red-200'
    case 'cookie_only':
      return 'bg-blue-50 text-blue-700 border-blue-200'
    default:
      return 'bg-gray-100 text-gray-600 border-gray-200'
  }
}

function formatSessionTime(iso?: string | null): string {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return String(iso)
  }
}

async function refreshQQAdminSession() {
  qqRefreshing.value = true
  status.value = ''
  try {
    const res = await apiPost<any>('/admin/qqmusic/refresh', {}, getAdminHeaders())
    if (res?.session) qqSession.value = res.session
    status.value = String(
      res?.message || (res?.ok ? bi('QQ 音乐登录凭据已续期', 'QQ Music session refreshed') : bi('续期未成功', 'Refresh did not succeed')),
    )
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  } finally {
    qqRefreshing.value = false
  }
}

async function startKugouAdminQr() {
  const gen = ++kugouQrGen
  status.value = ''
  try {
    stopKugouAdminPoll()
    kugouAdminCheckingGen = 0
    kugouQrImg.value = ''
    kugouQrUrl.value = ''
    kugouQrKey.value = ''

    const res = await apiGet<any>('/admin/kugou/qr/key', getAdminHeaders())
    if (gen !== kugouQrGen || isUnmounted) return

    kugouQrKey.value = String(res?.key || '')
    kugouQrUrl.value = String(res?.qr_url || '')
    const b64 = String(res?.qr_image_base64 || '')
    kugouQrImg.value = b64 ? `data:image/png;base64,${b64}` : ''
    if (!kugouQrKey.value) throw new Error('failed to get kugou qr key')

    status.value = bi('酷狗登录二维码已生成，请使用酷狗 App 扫码', 'Kugou QR created. Scan with Kugou Music app.')
    stopKugouAdminPoll()
    kugouAdminTimer = window.setInterval(() => {
      void checkKugouAdminQr(gen)
    }, 2000)
  } catch (e: any) {
    if (gen !== kugouQrGen || isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function checkKugouAdminQr(gen: number) {
  if (isUnmounted || gen !== kugouQrGen || kugouAdminCheckingGen === gen || !kugouQrKey.value) return
  kugouAdminCheckingGen = gen
  try {
    const res = await apiPost<any>('/admin/kugou/qr/check', { key: kugouQrKey.value }, getAdminHeaders())
    if (gen !== kugouQrGen || isUnmounted) return
    const st = String(res?.status || '')
    if (st === 'waiting') {
      status.value = bi('酷狗二维码等待扫码…', 'Kugou QR waiting...')
      return
    }
    if (st === 'scanned') {
      status.value = bi('酷狗已扫码，请在手机端确认', 'Kugou QR scanned — confirm on phone')
      return
    }
    if (st === 'confirmed') {
      stopKugouAdminPoll()
      kugouQrImg.value = ''
      kugouQrUrl.value = ''
      kugouQrKey.value = ''
      await load()
      if (gen !== kugouQrGen || isUnmounted) return
      status.value = bi('酷狗后台授权成功', 'Kugou admin authorized')
      return
    }
    stopKugouAdminPoll()
    kugouQrImg.value = ''
    kugouQrUrl.value = ''
    kugouQrKey.value = ''
    status.value = bi('酷狗二维码已过期', 'Kugou QR expired')
  } catch (e: any) {
    if (gen !== kugouQrGen || isUnmounted) return
    stopKugouAdminPoll()
    kugouQrImg.value = ''
    kugouQrUrl.value = ''
    status.value = String(e?.message ?? e)
  } finally {
    if (kugouAdminCheckingGen === gen) {
      kugouAdminCheckingGen = 0
    }
  }
}

async function setKugouAdminCookie() {
  status.value = ''
  try {
    const cookie = kugouManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/kugou/cookie', { cookie }, getAdminHeaders())
    kugouManualCookie.value = ''
    status.value = bi('酷狗后台 Cookie 已保存', 'Kugou admin cookie saved')
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function clearKugouAdminCookie() {
  status.value = ''
  try {
    await apiDelete<any>('/admin/kugou/cookie', getAdminHeaders())
    status.value = bi('已清除酷狗后台授权', 'Kugou admin cookie cleared')
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function setQQAdminCookie() {
  status.value = ''
  try {
    const cookie = qqAdminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/qqmusic/cookie', { cookie }, getAdminHeaders())
    qqAdminManualCookie.value = ''
    status.value = 'qqmusic admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function startBilibiliAdminQr() {
  const gen = ++biliQrGen
  status.value = ''
  try {
    stopBilibiliAdminPoll()
    bilibiliAdminCheckingGen = 0
    bilibiliAdminQrImg.value = ''
    bilibiliAdminQrSessionId.value = ''

    const result = await apiPost<any>('/admin/bilibili/qr/start', {}, getAdminHeaders())
    if (gen !== biliQrGen || isUnmounted) return

    const imgBase64 = String(result?.qr_image_base64 || '')
    bilibiliAdminQrImg.value = imgBase64 ? `data:image/png;base64,${imgBase64}` : ''
    bilibiliAdminQrSessionId.value = String(result?.session_id || '')
    if (!bilibiliAdminQrSessionId.value || !bilibiliAdminQrImg.value) throw new Error('failed to create bilibili qr')

    status.value = 'bilibili admin qr created'
    stopBilibiliAdminPoll()
    bilibiliAdminTimer = window.setInterval(() => {
      void checkBilibiliAdminQr(gen)
    }, 1500)
  } catch (e: any) {
    if (gen !== biliQrGen || isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function checkBilibiliAdminQr(gen: number) {
  if (isUnmounted || gen !== biliQrGen || bilibiliAdminCheckingGen === gen || !bilibiliAdminQrSessionId.value) return
  bilibiliAdminCheckingGen = gen
  try {
    const result = await apiGet<any>(
      `/admin/bilibili/qr/check?session_id=${encodeURIComponent(bilibiliAdminQrSessionId.value)}`,
      getAdminHeaders(),
    )
    if (gen !== biliQrGen || isUnmounted) return
    const qrStatus = String(result?.status || '')

    if (qrStatus === 'waiting') {
      status.value = 'bilibili qr waiting'
      return
    }
    if (qrStatus === 'scanned') {
      status.value = 'bilibili qr scanned (confirm on phone)'
      return
    }
    if (qrStatus === 'expired') {
      stopBilibiliAdminPoll()
      bilibiliAdminQrImg.value = ''
      bilibiliAdminQrSessionId.value = ''
      status.value = 'bilibili qr expired'
      return
    }
    if (qrStatus === 'authorized') {
      stopBilibiliAdminPoll()
      bilibiliAdminQrImg.value = ''
      bilibiliAdminQrSessionId.value = ''
      const nextStatus = result?.admin_cookie_set
        ? 'bilibili admin authorized (cookie saved server-side)'
        : String(result?.message || bi('扫码已确认，但服务器还没拿到完整登录 Cookie，请重试一次', 'QR scan confirmed, but the server did not receive a complete login cookie. Please try again.'))
      await load()
      if (gen !== biliQrGen || isUnmounted) return
      status.value = nextStatus
      return
    }

    status.value = `bilibili qr unknown: status=${qrStatus}${result?.message ? ` (${String(result.message)})` : ''}`
  } catch (e: any) {
    if (gen !== biliQrGen || isUnmounted) return
    stopBilibiliAdminPoll()
    bilibiliAdminQrImg.value = ''
    status.value = String(e?.message ?? e)
  } finally {
    if (bilibiliAdminCheckingGen === gen) {
      bilibiliAdminCheckingGen = 0
    }
  }
}

async function setBilibiliAdminCookie() {
  status.value = ''
  try {
    const cookie = bilibiliAdminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/bilibili/cookie', { cookie }, getAdminHeaders())
    bilibiliAdminManualCookie.value = ''
    status.value = 'bilibili admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

function clearUserCookie() {
  removeServerStorage(USER_COOKIE_KEY)
  void clearLikesCache()
  userCookie.value = ''
  status.value = 'cleared user cookie (localStorage)'
}

function stopUserPoll() {
  if (userTimer !== null) {
    clearInterval(userTimer)
    userTimer = null
  }
}

function stopAdminPoll() {
  if (adminTimer !== null) {
    clearInterval(adminTimer)
    adminTimer = null
  }
}

function stopQQAdminPoll() {
  if (qqAdminTimer !== null) {
    clearInterval(qqAdminTimer)
    qqAdminTimer = null
  }
}

function stopKugouAdminPoll() {
  if (kugouAdminTimer !== null) {
    clearInterval(kugouAdminTimer)
    kugouAdminTimer = null
  }
}

function stopBilibiliAdminPoll() {
  if (bilibiliAdminTimer !== null) {
    clearInterval(bilibiliAdminTimer)
    bilibiliAdminTimer = null
  }
}

async function startUserQr() {
  const gen = ++userQrGen
  status.value = ''
  try {
    stopUserPoll()
    userCheckingGen = 0
    userQrImg.value = ''
    userQrKey.value = ''
    const keyRes = await apiGet<any>('/netease/qr/key')
    if (gen !== userQrGen || isUnmounted) return

    const key = keyRes?.data?.unikey || keyRes?.data?.key || keyRes?.unikey
    userQrKey.value = String(key || '')
    if (!userQrKey.value) throw new Error('failed to get qr key')

    const createRes = await apiGet<any>(`/netease/qr/create?key=${encodeURIComponent(userQrKey.value)}`)
    if (gen !== userQrGen || isUnmounted) return

    userQrImg.value = String(createRes?.data?.qrimg || '')

    status.value = 'user qr created'
    stopUserPoll()
    userTimer = window.setInterval(() => {
      void checkUserQr(gen)
    }, 1500)
  } catch (e: any) {
    if (gen !== userQrGen || isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function checkUserQr(gen: number) {
  if (isUnmounted || gen !== userQrGen || userCheckingGen === gen || !userQrKey.value) return
  userCheckingGen = gen
  try {
    const r = await apiGet<any>(`/netease/qr/check?key=${encodeURIComponent(userQrKey.value)}`)
    if (gen !== userQrGen || isUnmounted) return
    const code = Number(r?.code)
    if (code === 803) {
      stopUserPoll()
      userQrImg.value = ''
      userQrKey.value = ''
      const cookie = String(r?.cookie || '')
      if (!cookie) throw new Error('authorized but cookie is empty')
      clearLegacyLocalStorageLikesCache()
      writeServerStorage(USER_COOKIE_KEY, cookie)
      await clearLikesCache()
      if (gen !== userQrGen || isUnmounted) return
      userCookie.value = cookie
      status.value = 'user authorized'
      return
    }
    if (code === 800) {
      stopUserPoll()
      userQrImg.value = ''
      userQrKey.value = ''
      status.value = 'user qr expired'
      return
    }
    if (code === 802) {
      status.value = 'user qr scanned'
      return
    }
    if (code === 801) {
      status.value = 'user qr waiting'
      return
    }
    status.value = `user qr unknown: code=${code}`
  } catch (e: any) {
    if (gen !== userQrGen || isUnmounted) return
    stopUserPoll()
    userQrImg.value = ''
    status.value = String(e?.message ?? e)
  } finally {
    if (userCheckingGen === gen) {
      userCheckingGen = 0
    }
  }
}

async function startAdminQr() {
  const gen = ++adminQrGen
  status.value = ''
  try {
    stopAdminPoll()
    adminCheckingGen = 0
    adminQrImg.value = ''
    adminQrKey.value = ''
    const headers = getAdminHeaders()
    const keyRes = await apiGet<any>('/admin/qr/key', headers)
    if (gen !== adminQrGen || isUnmounted) return

    const key = keyRes?.data?.unikey || keyRes?.data?.key || keyRes?.unikey
    adminQrKey.value = String(key || '')
    if (!adminQrKey.value) throw new Error('failed to get admin qr key')

    const createRes = await apiGet<any>(`/admin/qr/create?key=${encodeURIComponent(adminQrKey.value)}`, headers)
    if (gen !== adminQrGen || isUnmounted) return

    adminQrImg.value = String(createRes?.data?.qrimg || '')

    status.value = 'admin qr created'
    stopAdminPoll()
    adminTimer = window.setInterval(() => {
      void checkAdminQr(gen)
    }, 1500)
  } catch (e: any) {
    if (gen !== adminQrGen || isUnmounted) return
    status.value = String(e?.message ?? e)
  }
}

async function checkAdminQr(gen: number) {
  if (isUnmounted || gen !== adminQrGen || adminCheckingGen === gen || !adminQrKey.value) return
  adminCheckingGen = gen
  try {
    const r = await apiGet<any>(`/admin/qr/check?key=${encodeURIComponent(adminQrKey.value)}`, getAdminHeaders())
    if (gen !== adminQrGen || isUnmounted) return
    const code = Number(r?.code)
    if (code === 803) {
      stopAdminPoll()
      adminQrImg.value = ''
      adminQrKey.value = ''
      if (r?.admin_cookie_set) {
        await load()
        if (gen !== adminQrGen || isUnmounted) return
        status.value = 'admin authorized (cookie saved server-side)'
      } else {
        status.value = String(r?.message || 'admin authorized, but no usable cookie was returned')
      }
      return
    }
    if (code === 800) {
      stopAdminPoll()
      adminQrImg.value = ''
      adminQrKey.value = ''
      status.value = 'admin qr expired'
      return
    }
    if (code === 802) {
      status.value = 'admin qr scanned'
      return
    }
    if (code === 801) {
      status.value = 'admin qr waiting'
      return
    }
    status.value = `admin qr unknown: code=${code}`
  } catch (e: any) {
    if (gen !== adminQrGen || isUnmounted) return
    stopAdminPoll()
    adminQrImg.value = ''
    status.value = String(e?.message ?? e)
  } finally {
    if (adminCheckingGen === gen) {
      adminCheckingGen = 0
    }
  }
}

onMounted(load)
onUnmounted(() => {
  isUnmounted = true
  userQrGen++
  adminQrGen++
  qqQrGen++
  kugouQrGen++
  biliQrGen++
  stopUserPoll()
  stopAdminPoll()
  stopQQAdminPoll()
  stopKugouAdminPoll()
  stopBilibiliAdminPoll()
  stopPlaywrightInstallPoll()
})
</script>
