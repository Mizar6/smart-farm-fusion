<script setup>
import { computed, onMounted, ref } from 'vue'
import api from '../api/client'
import { toast } from '../composables/toast'

const tabs = [
  { key: 'farm', label: '农场' },
  { key: 'crop', label: '作物' },
  { key: 'plot', label: '地块' },
  { key: 'sensor', label: '传感器' },
  { key: 'environment_data', label: '环境数据' },
  { key: 'farming_operation', label: '农事操作' },
  { key: 'alarm', label: '告警' },
  { key: 'daily_stat', label: '日统计' },
]

const stats = ref({})
const active = ref('farm')
const rows = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = 10
const loading = ref(false)

const columns = computed(() => (rows.value.length ? Object.keys(rows.value[0]) : []))
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))
const currentLabel = computed(() => tabs.find((t) => t.key === active.value)?.label || active.value)

async function loadStats() {
  try {
    const d = await api.farmOverview()
    stats.value = d.counts || {}
  } catch (e) { toast.error(e.message) }
}

async function loadTable() {
  loading.value = true
  try {
    const d = await api.farmTable(active.value, page.value, pageSize)
    rows.value = d.records || []
    total.value = d.total || 0
  } catch (e) { toast.error(e.message) } finally { loading.value = false }
}

function switchTab(key) {
  if (active.value === key) return
  active.value = key
  page.value = 1
  loadTable()
}

function prevPage() { if (page.value > 1) { page.value--; loadTable() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; loadTable() } }

onMounted(async () => {
  await loadStats()
  await loadTable()
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>总览</h1>
      <p>智慧农场 8 张课程设计报告表：农场、作物、地块、传感器、环境数据、农事操作、告警、日统计。</p>
    </div>

    <div class="stats overview-stats">
      <div v-for="t in tabs" :key="t.key" class="stat">
        <b>{{ stats[t.key] ?? '-' }}</b>
        <span>{{ t.label }}</span>
      </div>
    </div>

    <div class="card card-pad overview-table-card">
      <div class="card-title">
        <span>{{ currentLabel }} <small class="sub">共 {{ total }} 条</small></span>
      </div>

      <div class="tabs overview-tabs">
        <button
          v-for="t in tabs" :key="t.key"
          class="tab" :class="{ on: active === t.key }"
          @click="switchTab(t.key)"
        >{{ t.label }}</button>
      </div>

      <div class="table-wrap">
        <table class="table overview-table">
          <thead>
            <tr><th v-for="c in columns" :key="c">{{ c }}</th></tr>
          </thead>
          <tbody>
            <tr v-if="!rows.length"><td :colspan="Math.max(1, columns.length)" class="empty">暂无数据</td></tr>
            <tr v-for="(r, i) in rows" :key="i">
              <td v-for="c in columns" :key="c">{{ r[c] }}</td>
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
  </div>
</template>

<style scoped>
.overview-stats { margin-bottom: 16px; }
.overview-table-card { margin-top: 2px; }
.overview-tabs { margin: 4px 0 14px; flex-wrap: wrap; }
.table-wrap { overflow-x: auto; }
.overview-table tbody td:first-child::before { content: none; }
.empty { text-align: center; color: var(--muted); padding: 28px 0; }
.pager { display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin-top: 14px; color: var(--muted); font-size: 12px; }
</style>
