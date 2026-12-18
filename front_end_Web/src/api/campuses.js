import request from './request.js'

// 校区由后端 admin 界面维护，前端只负责读取。
// GET /products/campuses  ->  [{ id, name }] 或 ["校区A", "校区B"]
export const campusesApi = {
  list() {
    return request.get('/products/campuses')
  },
}
