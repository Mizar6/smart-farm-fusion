<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import { toast } from '../composables/toast'

const status = ref('all')
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)
const adviceLoading = ref(false)
const selected = ref(null)
const advice = ref('')

const tabs = [
  { key: 'all', label: '全部' },
  { key: 'unhandled', label: '未处理' },
  { key: 'handled', label: '已处理' },
]

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

async function load() {
  loading.value = true
  try {
    const d = await api.farmAlarms(status.value, page.value, pageSize)
    rows.value = d.records || []
    total.value = d.total || 0
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}

function switchStatus(key) {
  if (status.value === key) return
  status.value = key
  page.value = 1
  selected.value = null
  advice.value = ''
  load()
}

function prevPage() { if (page.value > 1) { page.value--; load() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; load() } }

function choose(row) {
  selected.value = row
  advice.value = ''
}

async function askAdvice(row) {
  selected.value = row
  adviceLoading.value = true
  advice.value = ''
  try {
    const d = await api.farmAlarmAdvice(row.alarm_id)
    advice.value = d.advice || ''
  } catch (e) { toast.error(e.message) } finally { adviceLoading.value = false }
}

async function markHandled(row) {
  if (row.handled) return
  try {
    await api.farmAlarmHandled(row.alarm_id)
    toast.success('已标记为已处理')
    load()
  } catch (e) { toast.error(e.message) }
}

onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>告警处理</h1>
      <p>课程设计报告中的五类环境告警：温度、湿度、CO2、土壤pH、光照；区分已处理 / 未处理，可选择一条告警让大模型给出处置建议。</p>
    </div>

    <div class="stats alarm-stats">
      <div class="stat"><b>{{ total }}</b><span>当前筛选</span></div>
      <div class="stat"><b>{{ rows.filter(r => !r.handled).length }}</b><span>本页未处理</span></div>
      <div class="stat"><b>{{ rows.filter(r => r.handled).length }}</b><span>本页已处理</span></div>
    </div>

    <div class="alarm-layout">
      <div class="card card-pad alarm-main">
        <div class="card-title">
          <span>告警列表 <small class="sub">共 {{ total }} 条</small></span>
        </div>

        <div class="tabs alarm-tabs">
          <button v-for="t in tabs" :key="t.key" class="tab" :class="{ on: status === t.key }" @click="switchStatus(t.key)">
            {{ t.label }}
          </button>
        </div>

        <div class="table-wrap">
          <table class="table alarm-table">
            <thead>
              <tr><th>ID</th><th>地块</th><th>类型</th><th>说明</th><th>时间</th><th>状态</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-if="!rows.length"><td colspan="7" class="empty">暂无告警</td></tr>
              <tr v-for="r in rows" :key="r.alarm_id" :class="{ selected: selected?.alarm_id === r.alarm_id }" @click="choose(r)">
                <td>{{ r.alarm_id }}</td>
                <td>{{ r.plot_name || r.plot_id }}</td>
                <td>{{ r.alarm_type }}</td>
                <td class="desc">{{ r.alarm_desc }}</td>
                <td class="time">{{ r.alarm_time }}</td>
                <td>
                  <span class="badge" :class="r.handled ? 'green' : 'red'">{{ r.handled ? '已处理' : '未处理' }}</span>
                </td>
                <td class="ops">
                  <button class="btn sm" @click.stop="askAdvice(r)">AI 建议</button>
                  <button v-if="!r.handled" class="btn sm" @click.stop="markHandled(r)">标记已处理</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="pager">
          <button class="btn sm" :disabled="page <= 1" @click="prevPage">上一页</button>
          <span>第 {{ page }} / {{ totalPages }} 页</span>
          <button class="btn sm" :disabled="page >= totalPages" @click="nextPage">下一页</button>
        </div>
      </div>

      <aside class="card card-pad alarm-side">
        <div class="card-title">
          <span>AI 处置建议</span>
          <small class="sub" v-if="selected">告警 #{{ selected.alarm_id }}</small>
        </div>
        <div v-if="!selected" class="empty">点击左侧一条告警，再点“AI 建议”。</div>
        <div v-else-if="adviceLoading" class="empty">正在生成建议...</div>
        <div v-else-if="advice" class="advice">{{ advice }}</div>
        <div v-else class="empty">还没有生成建议。</div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.alarm-stats { margin-bottom: 14px; }
.alarm-layout { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(320px, .85fr); gap: 14px; align-items: start; }
.alarm-tabs { margin: 4px 0 12px; }
.table-wrap { overflow-x: auto; }
.alarm-table tbody td:first-child::before { content: none; }
.alarm-table tbody tr { cursor: pointer; }
.alarm-table tbody tr.selected td { background: #f9f4e6; }
.alarm-table .desc { min-width: 180px; }
.alarm-table .time { white-space: nowrap; color: var(--muted); font-size: 11.5px; }
.ops { display: flex; gap: 6px; white-space: nowrap; }
.empty { color: var(--muted); text-align: center; padding: 26px 10px; }
.pager { display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin-top: 14px; color: var(--muted); font-size: 12px; }
.advice { white-space: pre-wrap; line-height: 1.85; color: var(--text-2); font-size: 13px; }
.alarm-side { min-height: 300px; }
@media (max-width: 1000px) {
  .alarm-layout { grid-template-columns: 1fr; }
}
</style>
