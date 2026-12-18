// 头像相关的小工具

export const AVATAR_MAX_INPUT_BYTES = 8 * 1024 * 1024 // 选择的原图上限
export const AVATAR_OUTPUT_SIZE = 512 // 裁剪后的边长
const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']

// 兼容后端不同的字段命名，统一取出头像地址
export function pickAvatar(source) {
  if (!source || typeof source !== 'object') return ''
  return (
    source.avatar_url ??
    source.avatarUrl ??
    source.avatar ??
    source.sender_avatar ??
    ''
  ) || ''
}

// 相对路径补成以 / 开头，交给 vite 代理（/images）或同域后端
export function resolveAvatarUrl(value) {
  if (!value || typeof value !== 'string') return ''
  if (/^(https?:)?\/\//.test(value) || value.startsWith('data:') || value.startsWith('blob:')) {
    return value
  }
  return value.startsWith('/') ? value : `/${value}`
}

export function validateAvatarFile(file) {
  if (!file) return '请选择图片'
  if (!ACCEPTED_TYPES.includes(file.type)) return '头像只支持 JPG、PNG、WebP、GIF 图片'
  if (file.size > AVATAR_MAX_INPUT_BYTES) return '图片不能超过 8MB'
  return ''
}

// 居中裁成正方形并缩放到 512px，导出为 JPEG（体积小，后端好处理）
export function cropToSquareBlob(file, size = AVATAR_OUTPUT_SIZE) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()

    img.onload = () => {
      try {
        const side = Math.min(img.naturalWidth, img.naturalHeight)
        const sx = (img.naturalWidth - side) / 2
        const sy = (img.naturalHeight - side) / 2

        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        // 透明 PNG 转 JPEG 会变黑，先铺一层白底
        ctx.fillStyle = '#ffffff'
        ctx.fillRect(0, 0, size, size)
        ctx.drawImage(img, sx, sy, side, side, 0, 0, size, size)

        canvas.toBlob(
          (blob) => (blob ? resolve(blob) : reject(new Error('图片处理失败'))),
          'image/jpeg',
          0.9,
        )
      } catch (error) {
        reject(error)
      } finally {
        URL.revokeObjectURL(url)
      }
    }

    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('无法读取这张图片'))
    }

    img.src = url
  })
}
