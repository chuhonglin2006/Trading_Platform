import request from './request.js'

export const studentVerificationsApi = {
  getMine() {
    return request.get('/student-verifications/me')
  },

  submit(formData) {
    return request.post('/student-verifications', formData, {
      timeout: 60000,
    })
  },
}
