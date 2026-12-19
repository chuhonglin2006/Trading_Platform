<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '../stores/user'
import { useMarketStore } from '../stores/market'
import { useTheme } from '../composables/useTheme'
import { ICON_SEARCH, ICON_SUN, ICON_MOON } from '../utils/icons'
import FeedbackDialog from './FeedbackDialog.vue'
import UserAvatar from './UserAvatar.vue'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const marketStore = useMarketStore()
const { isNight, toggle } = useTheme()
const feedbackDialog = ref(null)

function goPublish() {
  if (!userStore.currentUser) {
    router.push({
      name: 'auth',
      query: { redirect: '/publish' }
    })
    return
  }
  router.push({ name: 'publish' })
}

function goProfile() {
  if (!userStore.currentUser) {
    router.push({
      name: 'auth',
      query: { redirect: '/profile' }
    })
    return
  }
  router.push({ name: 'profile' })
}

function openFeedback() {
  if (!userStore.currentUser) {
    router.push({
      name: 'auth',
      query: { redirect: route.fullPath || '/' }
    })
    return
  }
  feedbackDialog.value?.open()
}

// 页面切换时收起反馈窗口，避免弹窗停留在新页面上
watch(() => route.fullPath, () => {
  feedbackDialog.value?.close()
})
</script>


<template>
  <div class="topbar">
    <div class="topbar-inner">
      <button type="button" class="logo" aria-label="回到首页" @click="router.push({ name: 'home' })">
        <span class="logo-mark" aria-hidden="true">E</span> 个人二手商品展示平台
      </button>

      <div class="search-box">
        <span class="search-icon" v-html="'<svg viewBox=\'0 0 24 24\' fill=\'none\'>' + ICON_SEARCH + '</svg>'"></span>
        <input
          v-model="marketStore.searchText"
          type="search"
          aria-label="搜索商品"
          placeholder="搜索教材、数码、家具…"
          @keyup.enter="router.push({ name: 'home' })"
        />
      </div>

      <div class="nav-actions">
        <button type="button" class="btn btn-ghost" @click="goPublish">发布闲置</button>
        <button type="button" class="btn btn-ghost" @click="openFeedback">反馈</button>

        <button
          type="button"
          class="icon-btn"
          :title="isNight ? '退出护眼模式' : '护眼模式'"
          :aria-label="isNight ? '退出护眼模式' : '开启护眼模式'"
          :aria-pressed="isNight"
          @click="toggle"
          v-html="'<svg viewBox=\'0 0 24 24\' fill=\'none\'>' + (isNight ? ICON_SUN : ICON_MOON) + '</svg>'"
        ></button>

        <button
          v-if="userStore.currentUser"
          type="button"
          class="avatar topbar-avatar"
          :title="userStore.currentUser.username"
          :aria-label="`打开 ${userStore.currentUser.username} 的个人中心`"
          @click="goProfile"
        >
          <UserAvatar :user="userStore.currentUser" :size="36" />
        </button>
        <button v-else type="button" class="btn btn-primary" @click="router.push({ name: 'auth' })">登录 / 注册</button>
      </div>
    </div>
  </div>
  <FeedbackDialog ref="feedbackDialog" />
</template>

<style scoped>
.avatar.topbar-avatar {
  padding: 0;
  overflow: hidden;
  border: none;
  background: transparent;
  box-shadow: var(--shadow-soft);
  transition: transform var(--t-base) var(--ease), box-shadow var(--t-base) var(--ease);
}

.avatar.topbar-avatar:hover {
  transform: translateY(-2px);
  box-shadow: var(--shadow-card-hover);
}
</style>
