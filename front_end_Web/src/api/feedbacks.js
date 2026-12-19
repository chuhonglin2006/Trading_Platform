import request from './request.js'

export const feedbacksApi = {
  create(data) {
    return request.post('/feedbacks', data)
  },
}
