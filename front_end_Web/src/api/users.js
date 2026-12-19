import request from './request.js'

export const usersApi = {
  detail(userId) {
    return request.get(`/users/${encodeURIComponent(userId)}`)
  },

  /**
   * 上传当前用户头像。
   * 接口约定：POST /api/users/me/avatar（multipart/form-data，字段名 file）。
   * 兼容 { data: { avatar_url } }、{ avatar_url }、{ avatar } 等返回包装。
   */
  uploadAvatar(file) {
    const formData = new FormData()
    formData.append('file', file)
    return request.post('/users/me/avatar', formData, { timeout: 30000 })
  },

  /** 移除当前用户头像（接口约定：DELETE /api/users/me/avatar）。 */
  removeAvatar() {
    return request.delete('/users/me/avatar')
  },

  /** 获取当前用户已信任的登录设备列表。 */
  devices() {
    return request.get('/users/me/devices')
  },

  /** 移除一个已信任设备，之后该设备再次登录需要邮箱验证。 */
  removeDevice(deviceId) {
    return request.delete(`/users/me/devices/${encodeURIComponent(deviceId)}`)
  },
}

/** 从上传头像接口的返回中取出头像地址，兼容多种字段命名与包装。 */
export function extractAvatarUrl(result) {
  if (!result || typeof result !== 'object') return ''

  const candidates = [
    result.avatar_url,
    result.avatarUrl,
    result.avatar,
    result.data?.avatar_url,
    result.data?.avatarUrl,
    result.data?.avatar,
    result.user?.avatar_url,
    result.user?.avatarUrl,
    result.user?.avatar,
    result.data?.user?.avatar_url,
    result.data?.user?.avatarUrl,
    result.data?.user?.avatar,
  ]

  return candidates.find((value) => typeof value === 'string' && value) || ''
}
