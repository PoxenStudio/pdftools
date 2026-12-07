<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    message?: string
    confirmText?: string
    cancelText?: string
    danger?: boolean
    requireText?: string
    loading?: boolean
  }>(),
  {
    message: '',
    confirmText: '确认',
    cancelText: '取消',
    danger: false,
    requireText: '',
    loading: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  confirm: []
  cancel: []
}>()

const typed = ref('')

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      typed.value = ''
    }
  },
)

const canConfirm = computed(() => !props.requireText || typed.value === props.requireText)

function close(): void {
  if (props.loading) {
    return
  }
  emit('update:modelValue', false)
  emit('cancel')
}

function onDialogUpdate(value: boolean): void {
  if (!value) {
    close()
  }
}

function confirm(): void {
  if (props.loading || !canConfirm.value) {
    return
  }
  emit('confirm')
}
</script>

<template>
  <v-dialog
    :model-value="modelValue"
    max-width="480"
    :persistent="loading"
    @update:model-value="onDialogUpdate"
  >
    <v-card class="app-confirm" rounded="lg">
      <div class="app-confirm__header">
        <h2 class="app-confirm__title">{{ title }}</h2>
        <v-btn
          icon="mdi-close"
          variant="text"
          size="small"
          aria-label="关闭对话框"
          :disabled="loading"
          @click="close"
        />
      </div>
      <div class="app-confirm__body">
        <p v-if="message" class="app-confirm__message">{{ message }}</p>
        <slot />
        <v-text-field
          v-if="requireText"
          v-model="typed"
          :label="`输入 ${requireText} 以确认`"
          class="app-confirm__input"
        />
      </div>
      <div class="app-confirm__footer">
        <v-btn variant="text" :disabled="loading" @click="close">{{ cancelText }}</v-btn>
        <v-btn
          :color="danger ? 'error' : 'primary'"
          variant="flat"
          rounded="lg"
          :loading="loading"
          :disabled="!canConfirm"
          @click="confirm"
        >
          {{ confirmText }}
        </v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.app-confirm__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  padding: var(--at-space-4) var(--at-space-5) 0;
}

.app-confirm__title {
  font-size: 18px;
  font-weight: 600;
}

.app-confirm__body {
  padding: var(--at-space-3) var(--at-space-5);
  color: var(--at-text-secondary);
  font-size: var(--at-font-md);
  line-height: var(--at-line-normal);
  max-height: 70vh;
  overflow-y: auto;
}

.app-confirm__message {
  overflow-wrap: anywhere;
}

.app-confirm__input {
  margin-top: var(--at-space-3);
}

.app-confirm__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--at-space-2);
  padding: var(--at-space-3) var(--at-space-5) var(--at-space-4);
}
</style>
