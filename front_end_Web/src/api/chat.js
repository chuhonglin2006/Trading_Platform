import request from './request.js'

const enc = encodeURIComponent

export const chatApi = {
  // POST /api/chat/conversations?order_id=
  getOrCreate(orderId) {
    return request.post('/chat/conversations', null, {
      params: {
        order_id: orderId,
      },
    })
  },

  // GET /api/chat/conversations/{id}/messages?before_id=&limit=
  getMessages(conversationId, params = {}) {
    return request.get(`/chat/conversations/${enc(conversationId)}/messages`, { params })
  },

  // 聊天页实际通过 WebSocket 发送；这个 HTTP 接口留作 WebSocket 不可用时的兜底
  sendMessage(conversationId, content) {
    return request.post(`/chat/conversations/${enc(conversationId)}/messages`, { content })
  },

  // POST /api/chat/messages/{id}/read
  readMessage(messageId) {
    return request.post(`/chat/messages/${enc(messageId)}/read`)
  },
}
