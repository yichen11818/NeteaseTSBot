import { computed, type ComputedRef } from 'vue'

/**
 * Host runtime extension seam for embedded builds (e.g. WebSpeak API v2 plugin).
 *
 * Standalone TSBot keeps these functions as lightweight no-op defaults.
 * Embedded host builds can replace this single module via file overlay instead
 * of patching upstream views/utilities with brittle string anchors.
 */

export interface HostStatusBanner {
  text: string
  actionLabel?: string
  actionTo?: string
}

export interface HostRouteOverride {
  to: string
  label?: string
}

export type HostThemeTone = 'light' | 'dark'
export type BiTextFn = (zh: string, en: string) => string

export function hostStorageKey(key: string): string {
  return key
}

export function hostDatabaseName(name: string): string {
  return name
}

export function getHostPreferredTheme(): HostThemeTone | null {
  return null
}

export function onHostThemeChange(_listener: (theme: HostThemeTone) => void): void {
  // No-op in standalone WebUI.
}

export function getHostPreferredLanguage(): string | null {
  return null
}

export function onHostLanguageChange(_listener: (lang: string) => void): void {
  // No-op in standalone WebUI.
}

export function hostSupportsRealtimeEvents(): boolean {
  return true
}

export function hostCookieConfigRoute(_bi: BiTextFn): HostRouteOverride | null {
  return null
}

export function useHostStatusBanner(_bi: BiTextFn): ComputedRef<HostStatusBanner | null> {
  return computed(() => null)
}
