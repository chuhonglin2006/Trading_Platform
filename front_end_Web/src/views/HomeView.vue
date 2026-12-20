<script setup>
import { onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useMarketStore } from '../stores/market'
import { useUserStore } from '../stores/user'
import { ICON_SEARCH } from '../utils/icons'
import ProductCard from '../components/ProductCard.vue'
import { getApiErrorMessage } from '../utils/apiError'
import { useToast } from '../composables/useToast'

const router = useRouter()
const marketStore = useMarketStore()
const userStore = useUserStore()
const { show: showToast } = useToast()

const searchIconMarkup = `<svg viewBox="0 0 24 24" fill="none">${ICON_SEARCH}</svg>`

let searchTimer = null

// 页面打开时加载数据；如果已有搜索词，优先加载服务端搜索结果。
onMounted(async () => {
  try {
    await Promise.all([
      marketStore.searchText.trim()
        ? marketStore.searchProducts(marketStore.searchText)
        : marketStore.fetchProducts(),
      marketStore.fetchCategories(),
    ])
  } catch (error) {
    console.error('加载首页数据失败:', error)
  }

  // 登录用户加载收藏
  if (userStore.currentUser) {
    try {
      await marketStore.fetchFavorites()
    } catch (error) {
      console.error('加载收藏状态失败:', error)
    }

    await loadRecommendations()
  }

  window.addEventListener('scroll', handleScroll)
})

// 搜索框输入后防抖：停止输入 400ms 后再请求服务端。
watch(
  () => marketStore.searchText,
  (value) => {
    clearTimeout(searchTimer)
    searchTimer = setTimeout(async () => {
      try {
        await marketStore.searchProducts(value)
      } catch (error) {
        console.error('搜索失败:', error)
      }

      // 新搜索会写入搜索记录并使旧推荐缓存失效，这里同步刷新“猜你喜欢”。
      if (String(value || '').trim()) {
        await loadRecommendations()
      }
    }, 400)
  }
)

// 登录 / 退出 / 切换账号时，同步刷新或清空推荐。
watch(
  () => userStore.currentUser?.id ?? null,
  (userId) => {
    if (userId) {
      loadRecommendations()
    } else {
      marketStore.clearRecommendations()
    }
  }
)

// 页面销毁时移除监听并清理尚未执行的搜索。
onUnmounted(() => {
  clearTimeout(searchTimer)
  window.removeEventListener('scroll', handleScroll)
})

// 监听滚动
async function handleScroll() {
  // 正在加载时不重复请求
  if (marketStore.loadingMore) {
    return
  }

  // 没有更多商品时不再请求
  if (!marketStore.hasMore) {
    return
  }

  const scrollTop = window.scrollY
  const windowHeight = window.innerHeight
  const documentHeight = document.documentElement.scrollHeight

  // 距离页面底部 300px 时加载更多
  if (scrollTop + windowHeight >= documentHeight - 300) {
    try {
      await marketStore.loadMoreProducts()
    } catch (error) {
      console.error('加载更多商品失败:', error)
    }
  }
}

// 打开商品详情
function openDetail(id) {
  router.push({
    name: 'detail',
    params: { id },
  })
}

// 收藏 / 取消收藏
async function toggleFav(id) {
  if (!userStore.currentUser) {
    router.push({
      name: 'auth',
    })
    return
  }

  try {
    await marketStore.toggleFavorite(id)
  } catch (error) {
    console.error('收藏操作失败:', error)
  }
}

// 加载“猜你喜欢”；失败时静默隐藏该区块，不影响首页主列表。
async function loadRecommendations() {
  if (!userStore.currentUser) return

  try {
    await marketStore.fetchRecommendations()
  } catch (error) {
    console.error('加载推荐商品失败:', error)
  }
}

// 清除搜索记录（同时清除后端的推荐缓存）。
async function handleClearSearchHistory() {
  if (marketStore.clearingSearchHistory) return

  try {
    await marketStore.clearSearchHistory()
    showToast('搜索记录已清除')
  } catch (error) {
    showToast(
      getApiErrorMessage(error, '清除搜索记录失败，请稍后重试')
    )
  }
}
</script>

<template>
  <div class="container">

    <!-- 页面标题 -->
    <div class="page-head">
      <div>
        <h1 class="page-title">二手商品</h1>

        <p class="page-sub">
          同学转手的好物，离你只有几步路
        </p>
      </div>

      <button
        v-if="userStore.currentUser"
        type="button"
        class="clear-history-btn"
        :disabled="marketStore.clearingSearchHistory"
        @click="handleClearSearchHistory"
      >
        <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path
            d="M4 7h16M9 7V4.8A1.8 1.8 0 0 1 10.8 3h2.4A1.8 1.8 0 0 1 15 4.8V7M6.5 7l.8 11.2A2 2 0 0 0 9.3 20h5.4a2 2 0 0 0 2-1.8L17.5 7M10 11v5M14 11v5"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        {{
          marketStore.clearingSearchHistory
            ? '清除中…'
            : '清除搜索记录'
        }}
      </button>
    </div>

    <!-- 猜你喜欢：根据登录用户最近的搜索记录推荐；无结果时整块隐藏 -->
    <section
      v-if="marketStore.recommendations.length"
      class="recommend-section"
      aria-labelledby="recommend-title"
    >
      <div class="recommend-head">
        <div>
          <h2
            id="recommend-title"
            class="recommend-title"
          >
            猜你喜欢
          </h2>

          <p class="recommend-sub">
            根据你最近的搜索，为你挑选了一些好物
          </p>
        </div>
      </div>

      <div class="grid">
        <ProductCard
          v-for="p in marketStore.recommendations"
          :key="p.id"
          :product="p"
          :is-favorite="marketStore.favorites.has(p.id)"
          @open="openDetail"
          @toggle-fav="toggleFav"
        />
      </div>
    </section>

    <!-- 商品分类 -->
    <div class="chip-row">

      <!-- 全部 -->
      <button
        type="button"
        class="chip"
        :class="{
          active: marketStore.activeCategory === 'all'
        }"
        @click="marketStore.activeCategory = 'all'"
      >
        全部
      </button>

      <!-- 数据库动态分类 -->
      <button
        v-for="category in marketStore.categories"
        :key="category.key"
        type="button"
        class="chip"
        :class="{
          active: marketStore.activeCategory === category.key
        }"
        @click="marketStore.activeCategory = category.key"
      >
        {{ category.name }}
      </button>

    </div>

    <!-- 商品列表 -->
    <div
      v-if="marketStore.filteredProducts.length"
      class="grid"
    >
      <ProductCard
        v-for="p in marketStore.filteredProducts"
        :key="p.id"
        :product="p"
        :is-favorite="marketStore.favorites.has(p.id)"
        @open="openDetail"
        @toggle-fav="toggleFav"
      />
    </div>

    <!-- 没有商品 -->
    <div
      v-else
      class="empty-state"
    >
      <div
        class="icon"
        v-html="searchIconMarkup"
      ></div>

      <p>
        没有找到相关闲置，换个关键词试试
      </p>
    </div>

    <!-- 加载提示 -->
    <div
      v-if="marketStore.loadingMore"
      class="loading-more"
    >
      正在加载更多商品...
    </div>

    <!-- 全部加载完成 -->
    <div
      v-if="
        !marketStore.hasMore &&
        marketStore.filteredProducts.length
      "
      class="no-more"
    >
      没有更多商品了
    </div>

  </div>
</template>

<style scoped>
.clear-history-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 16px;
  border: 1px solid var(--border);
  border-radius: var(--radius-pill);
  background: var(--surface);
  color: var(--muted);
  font-size: 13px;
  font-weight: 500;
  line-height: 1.4;
  box-shadow: var(--shadow-soft);
  transition: color var(--t-base) var(--ease), border-color var(--t-base) var(--ease),
    background var(--t-base) var(--ease), transform var(--t-base) var(--ease),
    box-shadow var(--t-base) var(--ease), opacity var(--t-base) var(--ease);
}

.clear-history-btn svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
}

.clear-history-btn:hover:not(:disabled) {
  color: var(--primary);
  border-color: var(--primary);
  background: var(--primary-soft);
  transform: translateY(-2px);
  box-shadow: var(--shadow-card-hover);
}

.clear-history-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
  box-shadow: none;
}

.recommend-section {
  margin-bottom: 32px;
  padding: 24px;
  border: 1px solid var(--border);
  border-radius: 24px;
  background:
    radial-gradient(circle at 100% 0%, var(--primary-soft), transparent 58%),
    var(--surface);
  box-shadow: var(--shadow-soft);
}

.recommend-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.recommend-title {
  margin: 0;
  font-family: var(--font-display);
  font-size: 24px;
  font-weight: 700;
  line-height: 1.25;
  letter-spacing: -0.01em;
}

.recommend-sub {
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 13px;
}

@media (max-width: 760px) {
  .recommend-section {
    margin-bottom: 24px;
    padding: 18px 14px;
    border-radius: 20px;
  }

  .recommend-title {
    font-size: 21px;
  }

  .clear-history-btn {
    padding: 8px 13px;
    font-size: 12px;
  }
}
</style>
