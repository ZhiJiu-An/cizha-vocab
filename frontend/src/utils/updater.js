import { ref } from 'vue'
import { check } from '@tauri-apps/plugin-updater'
import { relaunch } from '@tauri-apps/plugin-process'

/* ========= 桌面自动更新（v0.2.5）=========
 * 仅在 Tauri WebView 内生效；浏览器 dev 模式安全降级为 no-op。
 * 检查 / 下载 / 重启的 ACL 已在 capabilities/default.json 授权
 * （updater:default + process:allow-restart），漏配会报 not allowed by ACL。
 */

/** 是否运行在 Tauri WebView 中（withGlobalTauri: false，用 internals 探测） */
export function isDesktop() {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
}

/** 当前待处理的更新（检查到新版本时设置；用户「暂不」或关闭弹窗时清空） */
export const pendingUpdate = ref(null)

/**
 * 检查更新。端点见 tauri.conf.json 的 plugins.updater.endpoints。
 * @param {{silent?: boolean}} [opts]
 *   silent=true：启动时静默检查，任何失败返回 null（只 console.warn，不打扰用户）；
 *   silent=false：设置页手动检查，失败向上抛错，由调用方 toast 提示。
 * @returns {Promise<object|null>} 有新版本时返回 update 对象（含 version），否则 null
 */
export async function checkForUpdate({ silent = false } = {}) {
  if (!isDesktop()) return null
  try {
    const update = await check()
    if (update) pendingUpdate.value = update
    return update
  } catch (e) {
    if (silent) {
      console.warn('[updater] 静默检查失败，跳过：', e)
      return null
    }
    throw e
  }
}

/**
 * 下载并安装更新包（minisign 验签由壳层完成）。
 * 把插件事件折叠成简单的进度对象，方便设置页画进度条。
 *
 * @param {object} update checkForUpdate 返回的更新对象
 * @param {(p: {received: number, total: number|null}) => void} [onProgress]
 * @returns {Promise<void>} 安装完成（尚未重启）
 */
export async function downloadAndInstall(update, onProgress) {
  let received = 0
  let total = null
  await update.downloadAndInstall((event) => {
    if (event.event === 'Started') {
      total = event.data.contentLength ?? null
      received = 0
    } else if (event.event === 'Progress') {
      received += event.data.chunkLength ?? 0
    } else if (event.event === 'Finished') {
      // total 可能在无 content-length 时未知，收尾时按 received 对齐
      if (total != null && received > total) total = received
    }
    onProgress?.({ received, total })
  })
}

/** 进度的人话展示（total 未知时只显示已下载量） */
export function progressLabel({ received, total }) {
  const mb = (n) => `${(n / 1024 / 1024).toFixed(1)} MB`
  if (total == null) return mb(received)
  return `${mb(received)} / ${mb(total)}`
}

/** 用户点击「重启以完成更新」后调用：进程级 relaunch，复用壳层退出清理链路 */
export async function relaunchApp() {
  if (!isDesktop()) return
  await relaunch()
}