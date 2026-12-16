import { bi } from '../i18n'

function looksLikeHtml(text: string): boolean {
  if (!text) return false
  return text.startsWith('<') || /<(?:!doctype\s+)?html[\s>]/i.test(text)
}

function humanizeHtmlHttpError(status: number): string {
  if (status === 413) {
    return bi('上传文件过大，超出服务器限制 (HTTP 413)', 'File is too large for the server limit (HTTP 413)')
  }
  if (status === 502 || status === 503) {
    return bi(
      `后端服务暂时不可用，请稍后重试 (HTTP ${status})`,
      `Backend service unavailable, please retry later (HTTP ${status})`,
    )
  }
  if (status === 504) {
    return bi('请求超时，请稍后重试 (HTTP 504)', 'Request timed out, please retry later (HTTP 504)')
  }
  return bi(`服务器返回了异常页面 (HTTP ${status})`, `Server returned an error page (HTTP ${status})`)
}

export function parseApiErrorMessage(status: number, rawText: string): string {
  const text = (rawText || '').trim()
  let msg = ''
  let parsedJson = false
  if (text) {
    try {
      const obj = JSON.parse(text)
      parsedJson = true
      if (obj && typeof obj === 'object') {
        const anyObj = obj as any
        const detail = anyObj?.detail
        const message = anyObj?.message
        const nestedMessage = anyObj?.error?.message
        if (typeof detail === 'string' && detail.trim()) {
          msg = detail.trim()
        } else if (detail?.fields && typeof detail.fields === 'object') {
          msg = Object.entries(detail.fields)
            .map(([field, error]) => `${field}: ${String(error)}`)
            .join('；')
        } else if (typeof nestedMessage === 'string' && nestedMessage.trim()) {
          msg = nestedMessage.trim()
        } else if (typeof message === 'string' && message.trim()) {
          msg = message.trim()
        }
      }
    } catch {
      // Non-JSON body handled below.
    }
  }
  if (!msg) {
    if (!parsedJson && looksLikeHtml(text)) {
      return humanizeHtmlHttpError(status)
    }
    msg = text || `HTTP ${status}`
  }
  return msg.replace(/^\s*\d{3}:\s*/g, '')
}
