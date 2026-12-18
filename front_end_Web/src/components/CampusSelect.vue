<script setup>
import { computed, onMounted } from 'vue'
import { useMarketStore } from '../stores/market'

/**
 * 校区选择器。
 * 校区列表只来自后端接口（marketStore.fetchCampuses），前端不内置任何校区名。
 * 列表接口暂不可用或管理员尚未配置时，回退为手输，避免阻断发布/编辑；
 * 一旦后端返回列表，自动切回管理员维护的选项。
 */
const props = defineProps({
  modelValue: { type: String, default: '' },
  id: { type: String, default: 'campus' },
  required: { type: Boolean, default: false },
  allowCustom: { type: Boolean, default: true },
})

const emit = defineEmits(['update:modelValue', 'retry'])

const marketStore = useMarketStore()

const options = computed(() => {
  const list = [...(marketStore.campuses || [])]
  const current = (props.modelValue || '').trim()
  // 编辑旧商品时，如果原校区已从管理员列表移除，仍保留当前值，避免静默丢数据。
  // 注意：只有后端确实返回了校区列表时才合并当前值；否则用户在手输回退态
  // 每输入一个字都会把选项变成非空，导致输入框被误切换成下拉框。
  if (current && list.length && !list.includes(current)) list.push(current)
  return list
})

const failed = computed(() => !marketStore.campusesLoading && Boolean(marketStore.campusesError))
// 是否回退到手输：只看后端列表本身是否可用，不能把“当前输入值”算成可用列表。
const unavailable = computed(
  () => !marketStore.campusesLoading && !(marketStore.campuses || []).length,
)
const showFallback = computed(() => unavailable.value && props.allowCustom)

let initialRequest = null

function ensureLoaded(force = false) {
  if (force) {
    return marketStore.fetchCampuses(true)
  }
  if (marketStore.campusesLoaded || marketStore.campusesLoading) {
    return Promise.resolve(marketStore.campuses)
  }
  if (!initialRequest) {
    initialRequest = marketStore.fetchCampuses().finally(() => {
      initialRequest = null
    })
  }
  return initialRequest
}

function onSelect(event) {
  emit('update:modelValue', event.target.value)
}

function onInput(event) {
  emit('update:modelValue', event.target.value)
}

async function retry() {
  emit('retry')
  await ensureLoaded(true)
}

onMounted(() => {
  ensureLoaded()
})
</script>

<template>
  <div class="campus-select">
    <!-- 正常：由后端 admin 维护的校区列表 -->
    <template v-if="!showFallback && (options.length || marketStore.campusesLoading || !allowCustom)">
      <select
        :id="id"
        class="campus-control"
        :value="modelValue"
        :required="required"
        :disabled="marketStore.campusesLoading"
        :aria-busy="marketStore.campusesLoading ? 'true' : undefined"
        @change="onSelect"
      >
        <option value="" disabled>
          {{ marketStore.campusesLoading ? '正在加载校区...' : '请选择校区' }}
        </option>
        <option
          v-for="name in options"
          :key="name"
          :value="name"
        >
          {{ name }}
        </option>
      </select>

      <div
        v-if="!marketStore.campusesLoading && !options.length && !allowCustom"
        class="campus-state campus-state-error"
        role="alert"
      >
        <span>{{ marketStore.campusesError || '管理员尚未配置可用校区' }}</span>
        <button type="button" class="btn btn-ghost campus-retry-btn" @click="retry">
          重新加载
        </button>
      </div>
    </template>

    <!-- 列表暂不可用且允许手输：不阻断发布/编辑 -->
    <template v-else>
      <input
        :id="id"
        class="campus-control"
        type="text"
        :value="modelValue"
        :required="required"
        maxlength="50"
        autocomplete="off"
        placeholder="请输入校区名称"
        aria-describedby="campus-fallback-hint"
        @input="onInput"
      />
      <div id="campus-fallback-hint" class="campus-state" role="status">
        <span>
          {{
            failed
              ? '校区列表暂时无法加载，可先手动填写；管理员配置后可重新选择。'
              : '管理员尚未配置校区，可先手动填写；配置完成后这里会自动切换为校区选项。'
          }}
        </span>
        <button type="button" class="btn btn-ghost campus-retry-btn" @click="retry">
          重新加载
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.campus-select {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
  min-width: 0;
}

.campus-control {
  width: 100%;
  box-sizing: border-box;
  padding: 11px 12px;
  border: 1px solid var(--border);
  border-radius: 16px;
  outline: none;
  background: var(--bg, var(--surface));
  color: var(--ink, var(--ink));
  font-family: inherit;
  font-size: 14px;
  line-height: 1.4;
}

.campus-control:focus {
  border-color: var(--primary);
}

.campus-control:disabled {
  opacity: 0.65;
  cursor: wait;
}

.campus-state {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 12px;
  color: var(--muted, var(--muted));
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.campus-state > span {
  flex: 1 1 180px;
  min-width: 0;
}

.campus-state-error {
  color: var(--danger-deep);
}

.campus-retry-btn {
  flex-shrink: 0;
  padding: 5px 10px;
  font-size: 12px;
}
</style>
