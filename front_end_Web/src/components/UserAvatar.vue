<!--
  用户头像：有图显示图片，没有图或加载失败时显示用户名首字。

  用法：
    <UserAvatar :src="user.avatar" :name="user.username" :size="40" />
    <UserAvatar :user="currentUser" :size="96" />
-->
<script setup>
import { computed, ref, watch } from 'vue'
import { pickAvatar, resolveAvatarUrl } from '../utils/avatar.js'

const props = defineProps({
  user: { type: Object, default: null },
  src: { type: String, default: '' },
  name: { type: String, default: '' },
  size: { type: Number, default: 40 },
})

const failed = ref(false)

const url = computed(() => resolveAvatarUrl(props.src || pickAvatar(props.user)))
const label = computed(() => {
  const text = props.name || props.user?.username || props.user?.name || ''
  return text ? Array.from(text)[0].toUpperCase() : '?'
})

watch(url, () => { failed.value = false })
</script>

<template>
  <span
    class="user-avatar"
    :style="{ width: size + 'px', height: size + 'px', fontSize: Math.round(size * 0.42) + 'px' }"
  >
    <img
      v-if="url && !failed"
      :src="url"
      :alt="name || user?.username || '头像'"
      loading="lazy"
      @error="failed = true"
    />
    <span v-else aria-hidden="true">{{ label }}</span>
  </span>
</template>

<style scoped>
.user-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  overflow: hidden;
  border-radius: 999px;
  background: var(--primary-soft);
  color: var(--primary);
  font-weight: 700;
  line-height: 1;
  user-select: none;
}

.user-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
</style>
