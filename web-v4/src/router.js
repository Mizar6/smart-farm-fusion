import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/login', name: 'login', component: () => import('./views/Login.vue'), meta: { title: '登录' } },
  { path: '/', name: 'overview', component: () => import('./views/Overview.vue'), meta: { title: '总览' } },
  { path: '/screen', name: 'screen', component: () => import('./views/BigScreen.vue'), meta: { title: '智慧农场大屏' } },
  { path: '/alarms', name: 'alarms', component: () => import('./views/Alarms.vue'), meta: { title: '告警处理' } },
  { path: '/detect', name: 'detect', component: () => import('./views/Detect.vue'), meta: { title: '智能识别' } },
  { path: '/detect/:tab', name: 'detect-tab', component: () => import('./views/Detect.vue'), meta: { title: '智能识别' } },
  { path: '/chat', name: 'chat', component: () => import('./views/Chat.vue'), meta: { title: 'AI 问答' } },
  { path: '/records', name: 'records', component: () => import('./views/Records.vue'), meta: { title: '检测记录' } },
  { path: '/kb', name: 'kb', component: () => import('./views/Knowledge.vue'), meta: { title: '知识库' } },
  { path: '/train', redirect: '/models' },
  { path: '/models', name: 'models', component: () => import('./views/Models.vue'), meta: { title: '模型管理' } },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 })
})

router.beforeEach((to) => {
  const logged = !!localStorage.getItem('hj_user')
  if (to.path !== '/login' && !logged) return '/login'
  if (to.path === '/login' && logged) return '/'
  return true
})

export default router
