<template>
  <div v-if="update" class="upd-mask" @click.self="dismiss">
    <div class="upd-card">
      <div class="upd-head">
        <h3>发现新版本 <span class="ver">v{{ update.version }}</span></h3>
        <button v-if="phase === 'confirm'" class="upd-x" aria-label="关闭" @click="dismiss">×</button>
      </div>

      <p class="upd-note">
        更新完成后应用将重启。由于应用尚未使用开发者证书签名，macOS
        会要求重新授权屏幕录制等系统权限，届时按提示重新允许即可。
      </p>

      <!-- 确认 -->
      <div v-if="phase === 'confirm'" class="upd-actions">
        <button class="btn ghost" @click="dismiss">暂不</button>
        <button class="btn primary" @click="startUpdate">立即更新</button>
      </div>

      <!-- 下载中 -->
      <div v-else-if="phase === 'downloading'" class="upd-progress">
        <div class="bar"><div class="fill" :style="{ width: percent + '%' }"></div></div>
        <small>{{ progressLabel(progress) }}</small>
      </div>

      <!-- 完成 -->
      <div v-else class="upd-actions">
        <button class="btn primary" @click="restart">重启以完成更新</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { downloadAndInstall, getRawUpdate, progressLabel, relaunchApp } from '../utils/updater'
import { toast } from '../utils'

const props = defineProps({ update: { type: Object, default: null } })
const emit = defineEmits(['dismissed'])

const phase = ref('confirm') // confirm → downloading → done
const progress = ref({ received: 0, total: null })
const percent = ref(0)

// 新更新对象进来时重置弹窗状态（连续多个版本 / 再次检查）
watch(
  () => props.update,
  (u) => {
    if (!u) return
    phase.value = 'confirm'
    progress.value = { received: 0, total: null }
    percent.value = 0
  },
)

// 只允许在「确认」阶段关闭；下载中不让关（安装包落盘中，中断需重试）
function dismiss() {
  if (phase.value === 'confirm') emit('dismissed')
}

async function startUpdate() {
  // props.update 只是纯数据快照（版本号展示用）；SDK 类实例必须取模块级原件，
  // 否则被 Vue Proxy 包裹后调用其方法会报私有字段错误
  const raw = getRawUpdate()
  if (!raw) {
    toast('更新状态已失效，请重新检查更新', 'error')
    emit('dismissed')
    return
  }
  phase.value = 'downloading'
  try {
    await downloadAndInstall(raw, (p) => {
      progress.value = p
      percent.value = p.total ? Math.min(100, Math.round((p.received / p.total) * 100)) : 0
    })
    phase.value = 'done'
  } catch (e) {
    // 失败回到确认态：可重试，也可「暂不」；手动下载 DMG 的兜底路径始终存在
    toast('下载更新失败：' + (e?.message || '网络异常'), 'error')
    phase.value = 'confirm'
    progress.value = { received: 0, total: null }
    percent.value = 0
  }
}

async function restart() {
  try {
    await relaunchApp()
  } catch (e) {
    toast('重启失败，请手动退出词札后重新打开', 'error')
  }
}
</script>

<style scoped>
.upd-mask {
  position: fixed;
  inset: 0;
  background: rgba(30, 42, 35, .35);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 60;
}
.upd-card {
  width: 340px;
  background: var(--card-bg);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: var(--shadow-lg, 0 12px 40px rgba(0, 0, 0, .18));
  padding: 20px 22px 18px;
}
.upd-head { display: flex; align-items: center; justify-content: space-between; }
.upd-head h3 { font-size: 15px; font-weight: 600; color: var(--text); }
.ver { color: var(--primary); }
.upd-x {
  border: 0; background: none; font-size: 16px; color: var(--muted);
  cursor: pointer; line-height: 1; padding: 2px 6px; border-radius: 6px;
}
.upd-x:hover { background: var(--bg-soft); color: var(--text); }

.upd-note {
  font-size: 12px; line-height: 1.7; color: var(--muted);
  margin: 10px 0 16px;
}

.upd-actions { display: flex; justify-content: flex-end; gap: 10px; }
.btn {
  font-family: inherit; font-size: 12px; border-radius: 8px;
  padding: 8px 16px; cursor: pointer; border: 1px solid transparent;
  transition: background .2s, color .2s, border-color .2s;
}
.btn.ghost { background: none; border-color: var(--border); color: var(--muted); }
.btn.ghost:hover { color: var(--text); }
.btn.primary { background: var(--primary); color: #fff; }
.btn.primary:hover { filter: brightness(1.08); }

.upd-progress { display: flex; flex-direction: column; gap: 8px; }
.bar {
  height: 8px; border-radius: 6px; background: var(--bg-soft);
  border: 1px solid var(--border); overflow: hidden;
}
.fill {
  height: 100%; background: var(--primary);
  transition: width .25s ease;
}
.upd-progress small { font-size: 11px; color: var(--muted); text-align: right; }
</style>