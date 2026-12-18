/**
 * 把接口错误统一转成可以直接展示给用户的文字
 * 处理：字符串 detail / FastAPI 422 数组 / message 字段 / 超时 / 断网
 */
const FIELD_NAMES = {
  user_email: '邮箱',
  email: '邮箱',
  password: '密码',
  new_password: '新密码',
  username: '用户名',
  student_id: '学号',
  code: '邮箱验证码',
  captcha_code: '图片验证码',
  reason: '举报原因',
  content: '内容',
  meeting_location: '交易地点',
  rating: '星级',
  comment: '评价留言',
}

export function getApiErrorMessage(error, fallback = '请求失败，请稍后重试') {
  // 没有响应：超时或断网
  if (!error?.response) {
    if (error?.code === 'ECONNABORTED') return '请求超时，请稍后重试'
    return '网络异常，请检查网络后重试'
  }

  const status = error.response.status
  const data = error.response.data
  const detail = data?.detail ?? data?.message

  if (typeof detail === 'string' && detail.trim()) {
    return detail
  }

  // FastAPI 422：[{ loc: ['body','password'], msg: '...', type: 'string_too_short' }]
  // 以前不管什么错误都显示“xx格式不正确”，漏填、过长、过短也被说成格式问题。
  if (Array.isArray(detail) && detail.length) {
    const messages = detail.map((item) => {
      const key = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : ''
      const name = FIELD_NAMES[key] || (typeof key === 'string' ? key : '')
      const type = String(item?.type || '')

      if (!name) return item?.msg || '输入内容不正确'
      if (type === 'missing' || type.endsWith('.missing')) return `请填写${name}`
      if (type.includes('too_short') || type.includes('min_length')) {
        const min = item?.ctx?.min_length
        return min ? `${name}至少需要 ${min} 个字符` : `${name}太短`
      }
      if (type.includes('too_long') || type.includes('max_length')) {
        const max = item?.ctx?.max_length
        return max ? `${name}最多 ${max} 个字符` : `${name}太长`
      }
      return `${name}格式不正确`
    })
    return [...new Set(messages)].join('；')
  }

  // 没有 detail 时按状态码给出明确提示，而不是统一的“请求失败”
  if (status === 413) return '文件太大，超过了服务器允许的大小'
  if (status === 429) return '操作太频繁，请稍后再试'
  if (status === 502 || status === 503 || status === 504) return '服务暂时不可用，请稍后重试'
  if (status >= 500) return '服务器出错了，请稍后重试'

  return fallback
}