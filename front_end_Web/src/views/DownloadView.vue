<script setup>
import { ref, computed, onMounted } from 'vue'

const data = ref(null)
const error = ref(false)

const ua = navigator.userAgent
const current = /Android/i.test(ua) ? 'android'
  : /iPhone|iPad/i.test(ua) ? 'ios'
  : /Windows/i.test(ua) ? 'windows'
  : /Mac/i.test(ua) ? 'mac' : ''

const items = computed(() => {
  const list = data.value?.items || []
  // 当前系统排在最前面
  return [...list].sort((a, b) => (b.platform === current) - (a.platform === current))
})

onMounted(async () => {
  try {
    const res = await fetch('/downloads/releases.json', { cache: 'no-store' })
    if (!res.ok) throw new Error()
    data.value = await res.json()
  } catch {
    error.value = true
  }
})
</script>

<template>
  <div class="container download-page">
    <h1 class="page-title">下载 App</h1>
    <p v-if="data" class="meta">最新版本 {{ data.version }}，更新于 {{ data.updated }}</p>
    <p v-if="error" class="meta" role="alert">暂时无法获取下载信息，请稍后再试</p>

    <div class="cards">
      <div v-for="it in items" :key="it.platform" class="card download-card">
        <h3>
          {{ it.name }}
          <span v-if="it.platform === current" class="tag">适合你的设备</span>
        </h3>
        <p>{{ it.note }}</p>
        <a class="btn btn-primary" :href="`/downloads/${it.file}`" download>下载</a>
      </div>

      <div v-if="current === 'ios'" class="card download-card">
        <h3>iOS</h3>
        <p>暂未提供安装包。用 Safari 打开本站，点“分享”→“添加到主屏幕”即可。</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.download-page { max-width: 800px; }
.meta { color: var(--muted); font-size: 14px; margin: 8px 0 0; }
.cards { display: grid; gap: 24px; margin-top: 32px; }
/* 下载卡不可点击整张卡，取消全局卡片的手型和上浮 */
.download-card { padding: 32px; cursor: default; }
.download-card:hover { transform: none; box-shadow: var(--shadow-card); }
.download-card h3 { margin: 0 0 8px; font-size: 20px; font-weight: 600; }
.download-card p { margin: 0; color: var(--muted); }
.tag { margin-left: 12px; padding: 4px 12px; font-size: 12px; font-weight: 500; letter-spacing: 0.02em; border-radius: 999px; background: var(--primary-soft); color: var(--primary); vertical-align: middle; }
.download-card .btn { display: inline-block; margin-top: 24px; text-decoration: none; }
</style>
