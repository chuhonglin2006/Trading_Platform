import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
    ws: true
  },

  '/images': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true
  },

  '/downloads': {
  target: 'http://127.0.0.1:8000',
  changeOrigin: true
  }
}

export default defineConfig({
  // 必须是绝对路径：项目用 history 路由，base 为 './' 时刷新 /product/12 这类多级地址，
  // 资源会被解析成 /product/assets/...，返回 404 导致白屏。
  base: '/',
  plugins: [vue()],

  esbuild: {
    pure: ['console.log', 'console.debug']
  },

  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy
  },

  preview: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    proxy
  }
})
