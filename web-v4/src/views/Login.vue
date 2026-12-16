<script setup>
import { ref } from 'vue'
import { api } from '../api/client'

const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  if (!username.value.trim() || !password.value.trim()) {
    error.value = '请输入用户名和密码'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const user = await api.authLogin(username.value.trim(), password.value.trim())
    localStorage.setItem('hj_user', JSON.stringify(user))
    window.location.href = '/'
  } catch (e) {
    error.value = e.message || '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card card card-pad">
      <div class="login-brand">
        <div class="login-mark">农</div>
        <div>
          <h1>智慧农场</h1>
          <p>智慧农业 · 病虫害识别与农场监测</p>
        </div>
      </div>

      <form class="login-form" @submit.prevent="submit">
        <label>
          <span>用户名</span>
          <input v-model="username" class="input" autocomplete="username" placeholder="admin" />
        </label>
        <label>
          <span>密码</span>
          <input v-model="password" class="input" type="password" autocomplete="current-password" placeholder="admin" />
        </label>
        <div v-if="error" class="login-error">{{ error }}</div>
        <button class="btn primary lg login-btn" type="submit" :disabled="loading">
          {{ loading ? '登录中...' : '登录' }}
        </button>
        <p class="login-hint">演示账号：admin / admin</p>
      </form>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background:
    radial-gradient(900px 420px at 80% -10%, rgba(140, 58, 30, .10), transparent 65%),
    var(--paper, #f5f2ea);
}
.login-card {
  width: min(420px, 100%);
  padding: 28px 30px;
  box-shadow: 0 18px 60px -36px rgba(27, 26, 21, .55);
}
.login-brand { display: flex; align-items: center; gap: 14px; margin-bottom: 22px; }
.login-mark {
  width: 48px; height: 48px; display: grid; place-items: center;
  background: var(--accent, #8c3a1e); color: #fffdf8;
  font-family: "Noto Serif SC", "Songti SC", serif; font-size: 24px; font-weight: 700;
}
.login-brand h1 { margin: 0; font-family: "Noto Serif SC", "Songti SC", serif; font-size: 25px; }
.login-brand p { margin: 4px 0 0; color: var(--muted, #6f6c5f); font-size: 12.5px; }
.login-form { display: flex; flex-direction: column; gap: 14px; }
.login-form label { display: flex; flex-direction: column; gap: 6px; font-size: 12.5px; color: var(--text-2, #4a473d); }
.login-form .input { width: 100%; }
.login-error { color: var(--accent, #8c3a1e); font-size: 12.5px; }
.login-btn { width: 100%; margin-top: 4px; }
.login-hint { margin: 2px 0 0; text-align: center; color: var(--text-3, #8f8b7a); font-size: 11.5px; }
</style>

