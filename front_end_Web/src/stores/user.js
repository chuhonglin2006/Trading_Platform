import { defineStore } from 'pinia'
import { ref } from 'vue'
import { authApi } from '../api/auth.js'
import { clearUserStorage } from '../utils/session.js'
import { pickAvatar } from '../utils/avatar.js'

// 后端可能用 avatar / avatar_url / avatarUrl 等不同字段返回头像，
// 统一补齐到 avatar_url，保证全站头像读取一致。
function normalizeUser(user) {
  if (!user || typeof user !== 'object') return user
  const avatar = pickAvatar(user)
  return avatar ? { ...user, avatar_url: avatar } : { ...user }
}

function readUser() {
  try {
    const value = localStorage.getItem('cm_user')
    return value ? JSON.parse(value) : null
  } catch {
    localStorage.removeItem('cm_user')
    return null
  }
}

export const useUserStore = defineStore('user', () => {
  const currentUser = ref(readUser())
  const restoring = ref(false)

  function persist() {
    if (currentUser.value) {
      localStorage.setItem('cm_user', JSON.stringify(currentUser.value))
    } else {
      localStorage.removeItem('cm_user')
    }
  }

  function setSession(token, user = null, refreshToken = null) {
    if (token) {
      localStorage.setItem('cm_token', token)
    }

    if (refreshToken) {
      localStorage.setItem('cm_refresh', refreshToken)
    }

    if (user) {
      currentUser.value = normalizeUser(user)
      persist()
    }
  }

  /**
   * 局部更新当前用户资料并同步到本地缓存。
   * 头像字段同时清理旧别名，避免移除头像后仍读到旧值。
   */
  function updateProfile(patch = {}) {
    if (!currentUser.value || !patch || typeof patch !== 'object') {
      return currentUser.value
    }

    const next = normalizeUser({ ...currentUser.value, ...patch })

    if (Object.prototype.hasOwnProperty.call(patch, 'avatar_url')) {
      const url = patch.avatar_url || ''
      next.avatar_url = url
      next.avatarUrl = url
      next.avatar = url
    }

    currentUser.value = next
    persist()
    return currentUser.value
  }

  async function login(result) {
    setSession(result?.access_token, result?.user, result?.refresh_token)
    return currentUser.value
  }

  async function register(result) {
    setSession(result?.access_token, result?.user, result?.refresh_token)
    return currentUser.value
  }

  async function restoreSession() {
    if (restoring.value) {
      return currentUser.value
    }

    const token = localStorage.getItem('cm_token')
    if (!token) {
      currentUser.value = null
      return null
    }

    restoring.value = true

    try {
      const result = await authApi.me()

      if (result && typeof result === 'object') {
        currentUser.value = normalizeUser(result.user || result.data || result)
        persist()
      }

      return currentUser.value
    } catch (error) {
      // 只有令牌确实失效（401）才清除登录状态；网络错误、500、502 不代表令牌失效。
      // 401 时 request.js 的拦截器已经清过缓存并通知 App，这里不用重复处理
      if (error?.response?.status === 401) {
        currentUser.value = null
      }
      return currentUser.value
    } finally {
      restoring.value = false
    }
  }

  function logout() {
    // 通知服务端让 refresh token 失效(失败也不影响本地退出)
    const refreshToken = localStorage.getItem('cm_refresh')
    if (refreshToken) {
      authApi.logout(refreshToken).catch(() => {})
    }
    currentUser.value = null
    // 令牌、用户信息，以及订单 / 销售记录 / 举报 / 收藏等缓存一起清掉
    clearUserStorage()
  }

  return {
    currentUser,
    restoring,
    login,
    register,
    restoreSession,
    setSession,
    updateProfile,
    logout,
  }
})
