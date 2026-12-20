<script setup>
import { ref, watch } from 'vue'
import { ICON_HEART } from '../utils/icons'
import { formatDateTime, formatPrice } from '../utils/format'
import CategoryIcon from './CategoryIcon.vue'

const props = defineProps({
  product: {
    type: Object,
    required: true,
  },

  // 是否已经收藏
  isFavorite: {
    type: Boolean,
    default: false,
  },
})

const emit = defineEmits(['open', 'toggle-fav'])

const heartMarkup = `<svg viewBox="0 0 24 24" fill="none">${ICON_HEART}</svg>`
const imageError = ref(false)

watch(
  () => props.product.thumbnail || props.product.images?.[0],
  () => { imageError.value = false }
)

// 点击收藏
function onToggleFav(evt) {
  // 防止点击爱心时触发商品卡片的点击事件
  evt.stopPropagation()

  emit('toggle-fav', props.product.id)
}

// 点击商品
function onOpen() {
  emit('open', props.product.id)
}
</script>

<template>
  <div
    class="card"
    role="link"
    tabindex="0"
    :aria-label="product.name"
    @click="onOpen"
    @keydown.enter.self="onOpen"
    @keydown.space.self.prevent="onOpen"
  >
    <!-- 商品图片 -->
    <div class="card-media">
      <img
        v-if="(product.thumbnail || (product.images && product.images.length > 0)) && !imageError"
        :src="product.thumbnail || product.images[0]"
        :alt="product.name"
        class="product-image"
        loading="lazy"
        @error="imageError = true"
      />

      <!-- 没有图片或图片加载失败时显示分类图标 -->
      <CategoryIcon
        v-else
        :category="product.category"
      />

      <!-- 已售出 -->
      <span
        v-if="product.status === 'sold'"
        class="card-status"
      >
        已售出
      </span>

      <!-- 收藏按钮 -->
      <button
        class="fav-btn"
        :class="{ active: isFavorite }"
        type="button"
        :aria-pressed="isFavorite"
        :aria-label="isFavorite ? '取消收藏' : '收藏商品'"
        @click="onToggleFav"
        v-html="heartMarkup"
      ></button>
    </div>

    <!-- 商品信息 -->
    <div class="card-body">
      <p class="card-title">
        {{ product.name }}
      </p>

      <div class="card-price-row">
        <span class="card-price">
          ¥{{ formatPrice(product.price) }}
        </span>

        <span
          v-if="
            Number(product.originalPrice) >
            Number(product.price)
          "
          class="card-original"
        >
          ¥{{ formatPrice(product.originalPrice) }}
        </span>
      </div>

      <div class="card-meta">
        <span>
          {{ product.campus || '未知校区' }}
        </span>

        <span>
          {{ formatDateTime(product.createdAt) }}
        </span>
      </div>

      <p class="card-publish">
        发布于：{{ product.publishProvince || '未知' }}
      </p>
    </div>
  </div>
</template>

<style scoped>
/* 外层卡片的圆角、阴影、上浮动效来自全局 .card，这里只补商品卡自己的部分 */
.card {
  position: relative;
}

.card:focus-visible {
  box-shadow: var(--shadow-card), 0 0 0 4px var(--primary-ring);
}

.card-media {
  width: 100%;
  aspect-ratio: 4 / 3;
  height: auto;
  border-radius: 0; /* 圆角由整张卡片裁切，避免内外圆角叠出缺口 */
}

.product-image {
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  transition: transform var(--t-card) var(--ease);
}

.card:hover .product-image {
  transform: scale(1.04);
}

.product-image:not([src]) {
  display: none;
}

.card-body {
  padding: 20px 24px 24px;
}

.card-title {
  margin: 0 0 12px;
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-meta {
  margin-top: 12px;
  gap: 8px;
}

.card-meta span:first-child {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-publish {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--muted-2);
}

@media (max-width: 520px) {
  .card-body { padding: 16px; }
  .card-title { font-size: 14px; }
  .card-price { font-size: 18px; }
  .card-meta { flex-direction: column; gap: 2px; }
}

@media (prefers-reduced-motion: reduce) {
  .card:hover .product-image { transform: none; }
}
</style>
