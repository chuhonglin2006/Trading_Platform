<script setup>
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { feedbacksApi } from '../api/feedbacks'
import { useToast } from '../composables/useToast'
import { getApiErrorMessage } from '../utils/apiError'

const MAX_LENGTH = 1000

const emit = defineEmits(['submitted'])
const { show } = useToast()

const visible = ref(false)
const content = ref('')
const error = ref('')
const submitting = ref(false)
const textareaRef = ref(null)

let lastFocusedElement = null
let previousBodyOverflow = ''

const trimmedContent = computed(() => content.value.trim())
const canSubmit = computed(() => trimmedContent.value.length > 0 && !submitting.value)
const isAtLimit = computed(() => content.value.length >= MAX_LENGTH)

async function open() {
  if (visible.value) return
  lastFocusedElement = document.activeElement
  error.value = ''
  visible.value = true
  previousBodyOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  await nextTick()
  textareaRef.value?.focus()
}

function restorePage() {
  if (!visible.value) return
  visible.value = false
  document.body.style.overflow = previousBodyOverflow
  const target = lastFocusedElement
  lastFocusedElement = null
  if (target && typeof target.focus === 'function') {
    nextTick(() => target.focus())
  }
}

function close() {
  if (submitting.value) return
  error.value = ''
  restorePage()
}

function handleEscape() {
  if (!submitting.value) close()
}

async function submit() {
  if (submitting.value) return
  const text = trimmedContent.value
  if (!text) {
    error.value = '请填写反馈内容'
    textareaRef.value?.focus()
    return
  }

  error.value = ''
  submitting.value = true
  try {
    const result = await feedbacksApi.create({ content: text })
    if (!result || result.code !== 200) {
      error.value = result?.message || '反馈提交失败，请稍后重试'
      return
    }
    content.value = ''
    submitting.value = false
    restorePage()
    show('反馈已提交，感谢你的反馈')
    emit('submitted', result.data)
  } catch (err) {
    error.value = getApiErrorMessage(err, '反馈提交失败，请稍后重试')
    await nextTick()
    textareaRef.value?.focus()
  } finally {
    submitting.value = false
  }
}

onBeforeUnmount(() => {
  if (visible.value) restorePage()
})

defineExpose({ open, close })
</script>

<template>
  <Teleport to="body">
    <Transition name="feedback-fade">
      <div
        v-if="visible"
        class="feedback-mask"
        @click.self="close"
        @keydown.esc.stop.prevent="handleEscape"
      >
        <div
          class="feedback-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="feedback-dialog-title"
        >
          <div class="feedback-header">
            <div class="feedback-heading">
              <span class="feedback-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5Z" />
                </svg>
              </span>
              <div>
                <h2 id="feedback-dialog-title">意见反馈</h2>
                <p class="feedback-subtitle">遇到问题或有好的建议？欢迎告诉我们。</p>
              </div>
            </div>
            <button
              type="button"
              class="feedback-close"
              aria-label="关闭反馈窗口"
              :disabled="submitting"
              @click="close"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>

          <form class="feedback-form" novalidate @submit.prevent="submit">
            <label class="feedback-label" for="feedback-content">反馈内容</label>
            <textarea
              id="feedback-content"
              ref="textareaRef"
              v-model="content"
              class="feedback-textarea"
              :class="{ 'has-error': error }"
              rows="6"
              :maxlength="MAX_LENGTH"
              :disabled="submitting"
              placeholder="请描述你遇到的问题、使用体验或改进建议…"
              aria-describedby="feedback-meta"
              :aria-invalid="error ? 'true' : 'false'"
              @input="error = ''"
              @keydown.ctrl.enter.prevent="submit"
              @keydown.meta.enter.prevent="submit"
            ></textarea>

            <div id="feedback-meta" class="feedback-meta">
              <p v-if="error" class="feedback-error" role="alert">{{ error }}</p>
              <p v-else class="feedback-hint">请勿填写密码、验证码等敏感信息。</p>
              <span class="feedback-count" :class="{ 'is-limit': isAtLimit }">
                {{ content.length }}/{{ MAX_LENGTH }}
              </span>
            </div>

            <div class="feedback-actions">
              <button
                type="button"
                class="feedback-btn feedback-btn-cancel"
                :disabled="submitting"
                @click="close"
              >
                取消
              </button>
              <button
                type="submit"
                class="feedback-btn feedback-btn-submit"
                :disabled="!canSubmit"
              >
                {{ submitting ? '提交中…' : '提交反馈' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.feedback-mask {
  position: fixed;
  inset: 0;
  z-index: 11000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  box-sizing: border-box;
  overflow-y: auto;
  background: rgba(15, 23, 42, 0.5);
  -webkit-backdrop-filter: blur(4px);
  backdrop-filter: blur(4px);
}

.feedback-dialog {
  width: min(520px, 100%);
  padding: 28px;
  box-sizing: border-box;
  border-radius: 24px;
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.22), var(--shadow-card);
}

.feedback-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.feedback-heading {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.feedback-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 44px;
  height: 44px;
  border-radius: 14px;
  background: var(--primary-soft);
  color: var(--primary);
}

.feedback-icon svg {
  width: 22px;
  height: 22px;
}

.feedback-heading h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--ink);
}

.feedback-subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--muted);
}

.feedback-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: var(--panel);
  color: var(--muted);
  cursor: pointer;
  transition: background var(--t-base) var(--ease), color var(--t-base) var(--ease);
}

.feedback-close svg {
  width: 16px;
  height: 16px;
}

.feedback-close:hover:not(:disabled) {
  background: var(--primary-soft);
  color: var(--primary);
}

.feedback-close:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.feedback-form {
  margin-top: 22px;
}

.feedback-label {
  display: block;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}

.feedback-textarea {
  display: block;
  width: 100%;
  min-height: 150px;
  padding: 14px 16px;
  box-sizing: border-box;
  border: 1.5px solid transparent;
  border-radius: 16px;
  outline: none;
  resize: vertical;
  background: var(--bg);
  color: var(--ink);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.7;
  transition: background var(--t-base) var(--ease), border-color var(--t-base) var(--ease), box-shadow var(--t-base) var(--ease);
}

.feedback-textarea::placeholder {
  color: var(--muted-2);
}

.feedback-textarea:focus {
  border-color: var(--primary);
  background: var(--surface);
  box-shadow: 0 0 0 4px var(--primary-ring);
}

.feedback-textarea.has-error {
  border-color: var(--danger);
}

.feedback-textarea.has-error:focus {
  box-shadow: 0 0 0 4px var(--danger-soft);
}

.feedback-textarea:disabled {
  opacity: 0.7;
  cursor: not-allowed;
}

.feedback-meta {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  min-height: 20px;
  margin-top: 8px;
}

.feedback-hint,
.feedback-error {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
}

.feedback-hint {
  color: var(--muted-2);
}

.feedback-error {
  color: var(--danger-deep);
  font-weight: 500;
}

.feedback-count {
  flex-shrink: 0;
  margin-left: auto;
  font-size: 12px;
  line-height: 1.6;
  font-variant-numeric: tabular-nums;
  color: var(--muted-2);
}

.feedback-count.is-limit {
  color: var(--warn);
  font-weight: 600;
}

.feedback-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 20px;
}

.feedback-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 42px;
  padding: 0 22px;
  border: none;
  border-radius: 14px;
  font-family: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background var(--t-base) var(--ease), color var(--t-base) var(--ease), transform var(--t-base) var(--ease), box-shadow var(--t-base) var(--ease);
}

.feedback-btn-cancel {
  background: var(--panel);
  color: var(--muted);
}

.feedback-btn-cancel:hover:not(:disabled) {
  background: var(--primary-soft);
  color: var(--primary);
}

.feedback-btn-submit {
  min-width: 112px;
  background: var(--primary);
  color: #fff;
  box-shadow: var(--shadow-btn);
}

.feedback-btn-submit:hover:not(:disabled) {
  background: var(--primary-deep);
}

.feedback-btn-submit:active:not(:disabled) {
  transform: translateY(1px);
}

.feedback-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  box-shadow: none;
}

.feedback-btn:focus-visible,
.feedback-close:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px var(--primary-ring);
}

.feedback-fade-enter-active,
.feedback-fade-leave-active {
  transition: opacity 0.18s ease;
}

.feedback-fade-enter-from,
.feedback-fade-leave-to {
  opacity: 0;
}

@media (max-width: 480px) {
  .feedback-mask {
    padding: 14px;
  }

  .feedback-dialog {
    padding: 20px;
    border-radius: 20px;
  }

  .feedback-heading {
    gap: 10px;
  }

  .feedback-icon {
    width: 38px;
    height: 38px;
    border-radius: 12px;
  }

  .feedback-heading h2 {
    font-size: 18px;
  }

  .feedback-subtitle {
    font-size: 12px;
  }

  .feedback-textarea {
    min-height: 132px;
    padding: 12px 14px;
  }

  .feedback-actions {
    gap: 8px;
  }

  .feedback-btn {
    flex: 1;
    padding: 0 12px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .feedback-fade-enter-active,
  .feedback-fade-leave-active {
    transition: none;
  }

  .feedback-btn,
  .feedback-close {
    transition: none;
  }
}
</style>
