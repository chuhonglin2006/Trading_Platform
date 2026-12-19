<script setup>
import { nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import { studentVerificationsApi } from '../api/studentVerifications.js'
import { useToast } from '../composables/useToast'
import { getApiErrorMessage } from '../utils/apiError'

const MAX_IMAGE_SIZE = 5 * 1024 * 1024
const MAX_NAME_LENGTH = 50
const MAX_STUDENT_ID_LENGTH = 30
const ALLOWED_IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const ALLOWED_IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']

const emit = defineEmits(['submitted'])
const { show } = useToast()

const currentYear = new Date().getFullYear()
const yearOptions = Array.from(
  { length: currentYear - 1989 },
  (_, index) => String(currentYear - index),
)
const monthOptions = Array.from(
  { length: 12 },
  (_, index) => String(index + 1).padStart(2, '0'),
)

const visible = ref(false)
const submitting = ref(false)
const submitError = ref('')

const name = ref('')
const studentId = ref('')
const enrollmentYear = ref('')
const enrollmentMonth = ref('')

const files = reactive({
  cover: null,
  firstPage: null,
})

const previews = reactive({
  cover: '',
  firstPage: '',
})

const errors = reactive({
  name: '',
  studentId: '',
  enrollment: '',
  cover: '',
  firstPage: '',
})

const nameInput = ref(null)
const studentIdInput = ref(null)
const yearSelect = ref(null)
const monthSelect = ref(null)
const coverInput = ref(null)
const firstPageInput = ref(null)
const coverPickBtn = ref(null)
const firstPagePickBtn = ref(null)

let lastFocusedElement = null
let previousBodyOverflow = ''

const imageFields = {
  cover: {
    label: '学生证封面',
    file: 'cover',
    preview: 'cover',
    input: coverInput,
    pickButton: coverPickBtn,
  },
  firstPage: {
    label: '学生证第一页内容',
    file: 'firstPage',
    preview: 'firstPage',
    input: firstPageInput,
    pickButton: firstPagePickBtn,
  },
}

function releasePreview(kind) {
  const field = imageFields[kind]
  const url = previews[field.preview]
  if (url) {
    URL.revokeObjectURL(url)
    previews[field.preview] = ''
  }
}

function clearImages() {
  Object.keys(imageFields).forEach((kind) => {
    releasePreview(kind)
    const field = imageFields[kind]
    files[field.file] = null
    if (field.input.value) {
      field.input.value.value = ''
    }
  })
}

function clearErrors() {
  errors.name = ''
  errors.studentId = ''
  errors.enrollment = ''
  errors.cover = ''
  errors.firstPage = ''
  submitError.value = ''
}

function resetForm(application = null) {
  const app = application && typeof application === 'object' ? application : null

  name.value = app?.name || ''
  studentId.value = app?.student_id || ''

  const match = /^((?:19|20)\d{2})-(\d{2})$/.exec(app?.enrollment_month || '')
  enrollmentYear.value = match ? match[1] : ''
  enrollmentMonth.value = match ? match[2] : ''

  clearImages()
  clearErrors()
}

async function open(application = null) {
  if (visible.value) return

  lastFocusedElement = document.activeElement
  resetForm(application)
  visible.value = true

  previousBodyOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'

  await nextTick()
  nameInput.value?.focus()
}

function restorePage() {
  if (!visible.value) return

  visible.value = false
  document.body.style.overflow = previousBodyOverflow

  const target = lastFocusedElement
  lastFocusedElement = null
  if (target && typeof target.focus === 'function') {
    nextTick(() => {
      if (typeof target.focus === 'function') {
        target.focus()
      }
    })
  }
}

function close() {
  if (submitting.value) return

  restorePage()
  resetForm()
}

function handleEscape() {
  if (!submitting.value) {
    close()
  }
}

function clearError(field) {
  if (field in errors) {
    errors[field] = ''
  }
  submitError.value = ''
}

function pickImage(kind) {
  if (submitting.value) return
  imageFields[kind].input.value?.click()
}

function imageErrorMessage(kind, file) {
  const label = imageFields[kind].label
  if (!file) return `请上传${label}`

  const mime = String(file.type || '').toLowerCase()
  const extension = String(file.name || '').split('.').pop().toLowerCase()
  const hasSupportedType = mime
    ? ALLOWED_IMAGE_TYPES.includes(mime)
    : ALLOWED_IMAGE_EXTENSIONS.includes(extension)

  if (!hasSupportedType) {
    return `${label}仅支持 JPG、PNG、WebP 格式`
  }
  if (file.size > MAX_IMAGE_SIZE) {
    return `${label}大小不能超过 5MB`
  }
  return ''
}

function handleFileChange(kind, event) {
  const input = event.target
  const file = input.files && input.files[0]
  input.value = ''

  if (!file || submitting.value) return

  const field = imageFields[kind]
  const message = imageErrorMessage(kind, file)
  if (message) {
    errors[kind] = message
    submitError.value = ''
    return
  }

  releasePreview(kind)
  files[field.file] = file
  try {
    previews[field.preview] = URL.createObjectURL(file)
  } catch {
    previews[field.preview] = ''
  }
  errors[kind] = ''
  submitError.value = ''
}

function removeImage(kind) {
  if (submitting.value) return

  releasePreview(kind)
  const field = imageFields[kind]
  files[field.file] = null
  if (field.input.value) {
    field.input.value.value = ''
  }
}

function validateForm() {
  clearErrors()

  const trimmedName = name.value.trim()
  const trimmedStudentId = studentId.value.trim()

  if (!trimmedName) {
    errors.name = '请填写姓名'
  } else if (trimmedName.length > MAX_NAME_LENGTH) {
    errors.name = `姓名不能超过 ${MAX_NAME_LENGTH} 个字符`
  }

  if (!trimmedStudentId) {
    errors.studentId = '请填写学号'
  } else if (trimmedStudentId.length > MAX_STUDENT_ID_LENGTH) {
    errors.studentId = `学号不能超过 ${MAX_STUDENT_ID_LENGTH} 个字符`
  }

  if (!enrollmentYear.value || !enrollmentMonth.value) {
    errors.enrollment = '请选择入学时间（年月）'
  }

  const coverMessage = imageErrorMessage('cover', files.cover)
  if (coverMessage) errors.cover = coverMessage

  const firstPageMessage = imageErrorMessage('firstPage', files.firstPage)
  if (firstPageMessage) errors.firstPage = firstPageMessage

  return !Object.values(errors).some(Boolean)
}

async function focusFirstInvalid() {
  await nextTick()

  if (errors.name) {
    nameInput.value?.focus()
  } else if (errors.studentId) {
    studentIdInput.value?.focus()
  } else if (errors.enrollment) {
    if (enrollmentYear.value) {
      monthSelect.value?.focus()
    } else {
      yearSelect.value?.focus()
    }
  } else if (errors.cover) {
    coverPickBtn.value?.focus()
  } else if (errors.firstPage) {
    firstPagePickBtn.value?.focus()
  }
}

function buildPayload() {
  const formData = new FormData()
  formData.append('name', name.value.trim())
  formData.append('student_id', studentId.value.trim())
  formData.append(
    'enrollment_month',
    `${enrollmentYear.value}-${enrollmentMonth.value}`,
  )
  formData.append('cover_image', files.cover, files.cover.name)
  formData.append('first_page_image', files.firstPage, files.firstPage.name)
  return formData
}

async function submit() {
  if (submitting.value) return

  if (!validateForm()) {
    await focusFirstInvalid()
    return
  }

  submitting.value = true
  submitError.value = ''

  try {
    const result = await studentVerificationsApi.submit(buildPayload())
    if (!result || result.code !== 200) {
      submitError.value = result?.message || '认证申请提交失败，请稍后重试'
      return
    }

    submitting.value = false
    restorePage()
    resetForm()
    show('认证申请已提交，请等待审核')
    emit('submitted', result.data)
  } catch (err) {
    submitError.value = getApiErrorMessage(err, '认证申请提交失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

onBeforeUnmount(() => {
  if (visible.value) {
    visible.value = false
    document.body.style.overflow = previousBodyOverflow
  }
  clearImages()
})

defineExpose({ open, close })
</script>

<template>
  <Teleport to="body">
    <Transition name="verify-fade">
      <div
        v-if="visible"
        class="verify-mask"
        @click.self="close"
        @keydown.esc.stop.prevent="handleEscape"
      >
        <div
          class="verify-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="student-verify-title"
          aria-describedby="student-verify-desc"
        >
          <div class="verify-header">
            <div class="verify-heading">
              <span class="verify-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 3 4.5 6v5.2c0 4.4 3 8.1 7.5 9.8 4.5-1.7 7.5-5.4 7.5-9.8V6L12 3Z" />
                  <path d="m8.7 12 2.2 2.2 4.4-4.6" />
                </svg>
              </span>
              <div>
                <h2 id="student-verify-title">本校学生认证</h2>
                <p id="student-verify-desc" class="verify-subtitle">
                  请填写真实信息并上传学生证照片，提交后由管理员审核。
                </p>
              </div>
            </div>
            <button
              type="button"
              class="verify-close"
              aria-label="关闭本校学生认证窗口"
              :disabled="submitting"
              @click="close"
            >
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </div>

          <form class="verify-form" novalidate @submit.prevent="submit">
            <div class="verify-grid">
              <div class="field">
                <label class="field-label" for="student-verify-name">
                  姓名 <span class="required-mark" aria-hidden="true">*</span>
                </label>
                <input
                  id="student-verify-name"
                  ref="nameInput"
                  v-model="name"
                  class="text-input"
                  :class="{ 'has-error': errors.name }"
                  type="text"
                  maxlength="50"
                  autocomplete="name"
                  placeholder="请输入真实姓名"
                  :disabled="submitting"
                  :aria-invalid="errors.name ? 'true' : 'false'"
                  :aria-describedby="errors.name ? 'student-verify-name-error' : undefined"
                  @input="clearError('name')"
                />
                <p
                  v-if="errors.name"
                  id="student-verify-name-error"
                  class="field-error"
                  role="alert"
                >
                  {{ errors.name }}
                </p>
              </div>

              <div class="field">
                <label class="field-label" for="student-verify-student-id">
                  学号 <span class="required-mark" aria-hidden="true">*</span>
                </label>
                <input
                  id="student-verify-student-id"
                  ref="studentIdInput"
                  v-model="studentId"
                  class="text-input"
                  :class="{ 'has-error': errors.studentId }"
                  type="text"
                  maxlength="30"
                  autocomplete="off"
                  spellcheck="false"
                  placeholder="请输入学号"
                  :disabled="submitting"
                  :aria-invalid="errors.studentId ? 'true' : 'false'"
                  :aria-describedby="errors.studentId ? 'student-verify-student-id-error' : undefined"
                  @input="clearError('studentId')"
                />
                <p
                  v-if="errors.studentId"
                  id="student-verify-student-id-error"
                  class="field-error"
                  role="alert"
                >
                  {{ errors.studentId }}
                </p>
              </div>
            </div>

            <div class="field">
              <label class="field-label" for="student-verify-year">
                入学时间 <span class="required-mark" aria-hidden="true">*</span>
              </label>
              <div class="enrollment-row">
                <select
                  id="student-verify-year"
                  ref="yearSelect"
                  v-model="enrollmentYear"
                  class="text-input select-input"
                  :class="{ 'has-error': errors.enrollment && !enrollmentYear }"
                  :disabled="submitting"
                  :aria-invalid="errors.enrollment && !enrollmentYear ? 'true' : 'false'"
                  :aria-describedby="errors.enrollment ? 'student-verify-enrollment-error' : undefined"
                  @change="clearError('enrollment')"
                >
                  <option value="" disabled>请选择年份</option>
                  <option v-for="year in yearOptions" :key="year" :value="year">
                    {{ year }} 年
                  </option>
                </select>

                <select
                  ref="monthSelect"
                  v-model="enrollmentMonth"
                  class="text-input select-input"
                  :class="{ 'has-error': errors.enrollment && !enrollmentMonth }"
                  aria-label="入学月份"
                  :disabled="submitting"
                  :aria-invalid="errors.enrollment && !enrollmentMonth ? 'true' : 'false'"
                  :aria-describedby="errors.enrollment ? 'student-verify-enrollment-error' : undefined"
                  @change="clearError('enrollment')"
                >
                  <option value="" disabled>请选择月份</option>
                  <option v-for="month in monthOptions" :key="month" :value="month">
                    {{ Number(month) }} 月
                  </option>
                </select>
              </div>
              <p
                v-if="errors.enrollment"
                id="student-verify-enrollment-error"
                class="field-error"
                role="alert"
              >
                {{ errors.enrollment }}
              </p>
            </div>

            <div class="upload-grid">
              <div class="field upload-field">
                <span class="field-label">
                  学生证封面 <span class="required-mark" aria-hidden="true">*</span>
                </span>
                <input
                  ref="coverInput"
                  class="upload-input"
                  type="file"
                  accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                  tabindex="-1"
                  aria-hidden="true"
                  :disabled="submitting"
                  @change="handleFileChange('cover', $event)"
                />

                <button
                  v-if="!files.cover"
                  ref="coverPickBtn"
                  type="button"
                  class="upload-box"
                  :class="{ 'has-error': errors.cover }"
                  :disabled="submitting"
                  :aria-describedby="errors.cover ? 'student-verify-cover-error' : undefined"
                  @click="pickImage('cover')"
                >
                  <span class="upload-icon" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                      <rect x="3.5" y="4.5" width="17" height="15" rx="3" />
                      <circle cx="9" cy="10" r="1.5" />
                      <path d="m5 17 4.5-4.5 3 3 2.5-2.5L19 17" />
                    </svg>
                  </span>
                  <span class="upload-title">点击上传学生证封面</span>
                  <span class="upload-hint">JPG / PNG / WebP，不超过 5MB</span>
                </button>

                <div
                  v-else
                  class="upload-preview-card"
                  :class="{ 'has-error': errors.cover }"
                >
                  <img
                    :src="previews.cover"
                    alt="学生证封面预览"
                    class="upload-preview"
                  />
                  <div class="upload-file-row">
                    <span class="upload-file-name" :title="files.cover?.name">
                      {{ files.cover?.name }}
                    </span>
                    <div class="upload-file-actions">
                      <button
                        ref="coverPickBtn"
                        type="button"
                        class="mini-btn"
                        :disabled="submitting"
                        @click="pickImage('cover')"
                      >
                        更换
                      </button>
                      <button
                        type="button"
                        class="mini-btn mini-btn-danger"
                        :disabled="submitting"
                        @click="removeImage('cover')"
                      >
                        移除
                      </button>
                    </div>
                  </div>
                </div>
                <p
                  v-if="errors.cover"
                  id="student-verify-cover-error"
                  class="field-error"
                  role="alert"
                >
                  {{ errors.cover }}
                </p>
              </div>

              <div class="field upload-field">
                <span class="field-label">
                  学生证第一页内容 <span class="required-mark" aria-hidden="true">*</span>
                </span>
                <input
                  ref="firstPageInput"
                  class="upload-input"
                  type="file"
                  accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
                  tabindex="-1"
                  aria-hidden="true"
                  :disabled="submitting"
                  @change="handleFileChange('firstPage', $event)"
                />

                <button
                  v-if="!files.firstPage"
                  ref="firstPagePickBtn"
                  type="button"
                  class="upload-box"
                  :class="{ 'has-error': errors.firstPage }"
                  :disabled="submitting"
                  :aria-describedby="errors.firstPage ? 'student-verify-first-page-error' : undefined"
                  @click="pickImage('firstPage')"
                >
                  <span class="upload-icon" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
                      <rect x="4" y="3.5" width="16" height="17" rx="3" />
                      <path d="M8 8h8M8 12h8M8 16h5" />
                    </svg>
                  </span>
                  <span class="upload-title">点击上传学生证第一页内容</span>
                  <span class="upload-hint">需包含完整信息页，JPG / PNG / WebP，不超过 5MB</span>
                </button>

                <div
                  v-else
                  class="upload-preview-card"
                  :class="{ 'has-error': errors.firstPage }"
                >
                  <img
                    :src="previews.firstPage"
                    alt="学生证第一页内容预览"
                    class="upload-preview"
                  />
                  <div class="upload-file-row">
                    <span class="upload-file-name" :title="files.firstPage?.name">
                      {{ files.firstPage?.name }}
                    </span>
                    <div class="upload-file-actions">
                      <button
                        ref="firstPagePickBtn"
                        type="button"
                        class="mini-btn"
                        :disabled="submitting"
                        @click="pickImage('firstPage')"
                      >
                        更换
                      </button>
                      <button
                        type="button"
                        class="mini-btn mini-btn-danger"
                        :disabled="submitting"
                        @click="removeImage('firstPage')"
                      >
                        移除
                      </button>
                    </div>
                  </div>
                </div>
                <p
                  v-if="errors.firstPage"
                  id="student-verify-first-page-error"
                  class="field-error"
                  role="alert"
                >
                  {{ errors.firstPage }}
                </p>
              </div>
            </div>

            <p class="verify-note">
              <span class="verify-note-icon" aria-hidden="true">i</span>
              学生证照片仅用于本校学生身份审核，不会在公开页面展示；姓名、学号及照片请按实际情况填写和上传。
            </p>

            <p v-if="submitError" class="submit-error" role="alert">
              {{ submitError }}
            </p>

            <div class="verify-actions">
              <button
                type="button"
                class="verify-btn verify-btn-cancel"
                :disabled="submitting"
                @click="close"
              >
                取消
              </button>
              <button
                type="submit"
                class="verify-btn verify-btn-submit"
                :disabled="submitting"
              >
                {{ submitting ? '提交中…' : '提交认证' }}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.verify-mask {
  position: fixed;
  inset: 0;
  z-index: 11000;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 20px;
  box-sizing: border-box;
  overflow-y: auto;
  background: rgba(15, 23, 42, 0.5);
  -webkit-backdrop-filter: blur(4px);
  backdrop-filter: blur(4px);
}

.verify-dialog {
  width: min(660px, 100%);
  margin: auto;
  padding: 28px;
  box-sizing: border-box;
  border-radius: 24px;
  background: var(--surface);
  color: var(--ink);
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.22), var(--shadow-card);
}

.verify-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.verify-heading {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.verify-icon {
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

.verify-icon svg {
  width: 22px;
  height: 22px;
}

.verify-heading h2 {
  margin: 0;
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--ink);
}

.verify-subtitle {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--muted);
}

.verify-close {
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

.verify-close svg {
  width: 16px;
  height: 16px;
}

.verify-close:hover:not(:disabled) {
  background: var(--primary-soft);
  color: var(--primary);
}

.verify-close:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.verify-form {
  margin-top: 22px;
}

.verify-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.field {
  min-width: 0;
  margin-bottom: 14px;
}

.verify-grid .field {
  margin-bottom: 0;
}

.field-label {
  display: block;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink);
}

.required-mark {
  color: var(--danger-deep);
}

.text-input {
  display: block;
  width: 100%;
  height: 44px;
  padding: 0 14px;
  box-sizing: border-box;
  border: 1.5px solid transparent;
  border-radius: 14px;
  outline: none;
  background: var(--bg);
  color: var(--ink);
  font-family: inherit;
  font-size: 14px;
  transition: background var(--t-base) var(--ease), border-color var(--t-base) var(--ease), box-shadow var(--t-base) var(--ease);
}

.text-input::placeholder {
  color: var(--muted-2);
}

.text-input:focus {
  border-color: var(--primary);
  background: var(--surface);
  box-shadow: 0 0 0 4px var(--primary-ring);
}

.text-input.has-error {
  border-color: var(--danger);
}

.text-input.has-error:focus {
  box-shadow: 0 0 0 4px var(--danger-soft);
}

.text-input:disabled {
  opacity: 0.7;
  cursor: not-allowed;
}

.select-input {
  appearance: none;
  -webkit-appearance: none;
  padding-right: 36px;
  cursor: pointer;
  background-image:
    linear-gradient(45deg, transparent 50%, var(--muted) 50%),
    linear-gradient(135deg, var(--muted) 50%, transparent 50%);
  background-position:
    calc(100% - 17px) calc(50% - 2px),
    calc(100% - 12px) calc(50% - 2px);
  background-size: 5px 5px, 5px 5px;
  background-repeat: no-repeat;
}

.select-input:disabled {
  cursor: not-allowed;
}

.enrollment-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.field-error {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--danger-deep);
  font-weight: 500;
}

.upload-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  margin-top: 2px;
}

.upload-field {
  margin-bottom: 0;
}

.upload-input {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  border: 0;
}

.upload-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  width: 100%;
  min-height: 160px;
  padding: 16px 12px;
  box-sizing: border-box;
  border: 1.5px dashed var(--border);
  border-radius: 18px;
  background: var(--bg);
  color: var(--muted);
  font-family: inherit;
  cursor: pointer;
  transition: background var(--t-base) var(--ease), border-color var(--t-base) var(--ease), color var(--t-base) var(--ease);
}

.upload-box:hover:not(:disabled),
.upload-box:focus-visible {
  border-color: var(--primary);
  background: var(--primary-soft);
  color: var(--primary);
  outline: none;
}

.upload-box.has-error {
  border-color: var(--danger);
}

.upload-box:disabled {
  opacity: 0.65;
  cursor: not-allowed;
}

.upload-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: var(--panel);
  color: var(--muted);
}

.upload-box:hover .upload-icon,
.upload-box:focus-visible .upload-icon {
  background: var(--surface);
  color: var(--primary);
}

.upload-icon svg {
  width: 21px;
  height: 21px;
}

.upload-title {
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  text-align: center;
  color: var(--ink);
}

.upload-hint {
  font-size: 11px;
  line-height: 1.55;
  text-align: center;
  color: var(--muted-2);
}

.upload-preview-card {
  overflow: hidden;
  border: 1.5px solid var(--border);
  border-radius: 18px;
  background: var(--bg);
}

.upload-preview-card.has-error {
  border-color: var(--danger);
}

.upload-preview {
  display: block;
  width: 100%;
  height: 160px;
  object-fit: contain;
  background: var(--panel);
}

.upload-file-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 10px;
}

.upload-file-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: var(--muted);
}

.upload-file-actions {
  display: flex;
  flex-shrink: 0;
  gap: 6px;
}

.mini-btn {
  padding: 4px 9px;
  border: none;
  border-radius: 10px;
  background: var(--primary-soft);
  color: var(--primary);
  font-family: inherit;
  font-size: 12px;
  line-height: 1.5;
  cursor: pointer;
  transition: background var(--t-base) var(--ease), color var(--t-base) var(--ease);
}

.mini-btn:hover:not(:disabled) {
  background: var(--primary-soft-hover);
}

.mini-btn-danger {
  background: var(--danger-soft);
  color: var(--danger-deep);
}

.mini-btn-danger:hover:not(:disabled) {
  background: var(--danger-soft);
  color: var(--danger-deep);
  filter: brightness(0.97);
}

.mini-btn:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.verify-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 16px 0 0;
  padding: 11px 13px;
  border-radius: 14px;
  background: var(--primary-soft);
  color: var(--muted);
  font-size: 12px;
  line-height: 1.65;
}

.verify-note-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 16px;
  height: 16px;
  margin-top: 2px;
  border-radius: 50%;
  background: var(--primary);
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
}

.submit-error {
  margin: 12px 0 0;
  padding: 10px 12px;
  border-radius: 12px;
  background: var(--danger-soft);
  color: var(--danger-deep);
  font-size: 13px;
  line-height: 1.6;
  font-weight: 500;
}

.verify-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 20px;
}

.verify-btn {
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

.verify-btn-cancel {
  background: var(--panel);
  color: var(--muted);
}

.verify-btn-cancel:hover:not(:disabled) {
  background: var(--primary-soft);
  color: var(--primary);
}

.verify-btn-submit {
  min-width: 112px;
  background: var(--primary);
  color: #fff;
  box-shadow: var(--shadow-btn);
}

.verify-btn-submit:hover:not(:disabled) {
  background: var(--primary-deep);
}

.verify-btn-submit:active:not(:disabled) {
  transform: translateY(1px);
}

.verify-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  box-shadow: none;
}

.verify-btn:focus-visible,
.verify-close:focus-visible,
.mini-btn:focus-visible {
  outline: none;
  box-shadow: 0 0 0 4px var(--primary-ring);
}

.verify-fade-enter-active,
.verify-fade-leave-active {
  transition: opacity 0.18s ease;
}

.verify-fade-enter-from,
.verify-fade-leave-to {
  opacity: 0;
}

@media (max-width: 620px) {
  .verify-mask {
    padding: 14px;
  }

  .verify-dialog {
    padding: 20px;
    border-radius: 20px;
  }

  .verify-heading {
    gap: 10px;
  }

  .verify-icon {
    width: 38px;
    height: 38px;
    border-radius: 12px;
  }

  .verify-heading h2 {
    font-size: 18px;
  }

  .verify-subtitle {
    font-size: 12px;
  }

  .verify-grid,
  .upload-grid {
    grid-template-columns: 1fr;
  }

  .verify-grid .field {
    margin-bottom: 0;
  }

  .upload-box {
    min-height: 132px;
  }

  .upload-preview {
    height: 140px;
  }

  .verify-actions {
    gap: 8px;
  }

  .verify-btn {
    flex: 1;
    padding: 0 12px;
  }
}

@media (max-width: 380px) {
  .enrollment-row {
    grid-template-columns: 1fr;
  }
}

@media (prefers-reduced-motion: reduce) {
  .verify-fade-enter-active,
  .verify-fade-leave-active {
    transition: none;
  }

  .verify-btn,
  .verify-close,
  .mini-btn,
  .upload-box,
  .text-input {
    transition: none;
  }
}
</style>
