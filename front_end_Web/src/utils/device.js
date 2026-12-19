// 浏览器设备标识：
// 1. 优先用 localStorage 里的随机设备 ID 生成哈希。同一个浏览器配置下它不会
//    因为浏览器升级、GPU/音频环境变化、页面缩放等改变，避免同一台设备反复被
//    当成“新设备”；
// 2. 如果 localStorage 不可用（部分隐私模式），再退回采集环境特征做哈希。
// 只上传哈希，不上传原始设备 ID 或原始环境信息。

const DEVICE_ID_STORAGE_KEY = 'cm_device_id_v1'
const DEVICE_ID_PATTERN = /^[0-9a-f]{32}$/
const DEVICE_ID_HASH_PREFIX = 'device-id-v1:'

function readStoredDeviceId() {
  try {
    const value = window.localStorage.getItem(DEVICE_ID_STORAGE_KEY) || ''
    return DEVICE_ID_PATTERN.test(value) ? value : ''
  } catch {
    return ''
  }
}

function createDeviceId() {
  try {
    if (window.crypto?.getRandomValues) {
      const bytes = new Uint8Array(16)
      window.crypto.getRandomValues(bytes)
      return Array.from(bytes)
        .map((byte) => byte.toString(16).padStart(2, '0'))
        .join('')
    }
  } catch {
    // 继续走下面的兜底随机串
  }
  return `${Date.now().toString(16).padStart(12, '0')}${Math.random()
    .toString(16)
    .slice(2)
    .padEnd(20, '0')}`.slice(0, 32)
}

function getOrCreateDeviceId() {
  const existing = readStoredDeviceId()
  if (existing) return existing
  const generated = createDeviceId()
  try {
    window.localStorage.setItem(DEVICE_ID_STORAGE_KEY, generated)
    // 两个标签页同时首次打开时可能各自生成一次，以存储里的最终值为准。
    return readStoredDeviceId() || generated
  } catch {
    // localStorage 完全不可用时返回空串，改走环境指纹。
    return ''
  }
}

function canvasFingerprint() {
  try {
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    if (!ctx) return ''
    ctx.textBaseline = 'top'
    ctx.font = '14px Arial'
    ctx.fillStyle = '#f60'
    ctx.fillRect(125, 1, 62, 20)
    ctx.fillStyle = '#069'
    ctx.fillText('TradingPlatform-FP', 2, 15)
    ctx.fillStyle = 'rgba(102,204,0,0.7)'
    ctx.fillText('TradingPlatform-FP', 4, 17)
    return canvas.toDataURL()
  } catch {
    return ''
  }
}

function webglFingerprint() {
  try {
    const gl = document.createElement('canvas').getContext('webgl')
    if (!gl) return ''
    const ext = gl.getExtension('WEBGL_debug_renderer_info')
    const vendor = ext
      ? gl.getParameter(ext.UNMASKED_VENDOR_WEBGL)
      : gl.getParameter(gl.VENDOR)
    const renderer = ext
      ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL)
      : gl.getParameter(gl.RENDERER)
    return [vendor, renderer, gl.getParameter(gl.MAX_TEXTURE_SIZE)].join('|')
  } catch {
    return ''
  }
}

async function audioFingerprint() {
  try {
    const AudioCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext
    if (!AudioCtx) return ''
    const ctx = new AudioCtx(1, 44100, 44100)
    const osc = ctx.createOscillator()
    osc.type = 'triangle'
    osc.frequency.value = 10000
    const comp = ctx.createDynamicsCompressor()
    osc.connect(comp)
    comp.connect(ctx.destination)
    osc.start(0)
    const buffer = await ctx.startRendering()
    const data = buffer.getChannelData(0)
    let sum = 0
    for (let i = 0; i < data.length; i += 100) sum += Math.abs(data[i])
    return sum.toString()
  } catch {
    return ''
  }
}

async function hashText(text) {
  if (window.crypto?.subtle) {
    const buffer = await crypto.subtle.digest(
      'SHA-256',
      new TextEncoder().encode(text),
    )
    return Array.from(new Uint8Array(buffer))
      .map((byte) => byte.toString(16).padStart(2, '0'))
      .join('')
  }

  // 非 HTTPS 等拿不到 crypto.subtle 时，退化为简单哈希，仍能区分设备
  let h1 = 0x811c9dc5
  let h2 = 0x1000193
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i)
    h1 = Math.imul(h1 ^ code, 0x01000193)
    h2 = Math.imul(h2 ^ code, 0x85ebca6b)
  }
  return (
    (h1 >>> 0).toString(16).padStart(8, '0') +
    (h2 >>> 0).toString(16).padStart(8, '0')
  )
}

let fingerprintPromise = null

export function getDeviceFingerprint() {
  if (!fingerprintPromise) {
    fingerprintPromise = (async () => {
      const deviceId = getOrCreateDeviceId()
      if (deviceId) {
        return hashText(DEVICE_ID_HASH_PREFIX + deviceId)
      }

      // 兜底：与旧版完全相同的环境指纹，localStorage 不可用时尽量保持兼容。
      const nav = navigator
      const parts = [
        nav.userAgent || '',
        nav.language || '',
        (nav.languages || []).join(','),
        `${screen.width}x${screen.height}`,
        screen.colorDepth,
        window.devicePixelRatio || 1,
        Intl.DateTimeFormat().resolvedOptions().timeZone || '',
        nav.hardwareConcurrency || '',
        nav.deviceMemory || '',
        canvasFingerprint(),
        webglFingerprint(),
        await audioFingerprint(),
      ]
      return hashText(parts.join('§'))
    })().catch(() => '')
  }
  return fingerprintPromise
}

export function getDeviceName() {
  const ua = navigator.userAgent || ''
  let browser = '浏览器'
  if (/Edg\//.test(ua)) browser = 'Edge'
  else if (/Chrome\//.test(ua)) browser = 'Chrome'
  else if (/Firefox\//.test(ua)) browser = 'Firefox'
  else if (/Safari\//.test(ua)) browser = 'Safari'

  let os = navigator.userAgentData?.platform || navigator.platform || '未知系统'
  if (/Windows/.test(ua)) os = 'Windows'
  else if (/Mac OS X|Macintosh/.test(ua)) os = 'macOS'
  else if (/Android/.test(ua)) os = 'Android'
  else if (/iPhone|iPad|iPod/.test(ua)) os = 'iOS'
  else if (/Linux/.test(ua)) os = 'Linux'

  return `${browser} on ${os}`.slice(0, 100)
}
