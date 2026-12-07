import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'workspace',
      component: () => import('@/views/WorkspaceView.vue'),
      meta: { title: '工作台' },
    },
    {
      path: '/workspace/:uploadId',
      name: 'workspace-detail',
      component: () => import('@/views/WorkspaceDetailView.vue'),
      meta: { title: '工作区' },
    },
    {
      path: '/jobs',
      name: 'jobs',
      component: () => import('@/views/JobsView.vue'),
      meta: { title: '任务' },
    },
    {
      path: '/jobs/new',
      name: 'job-new',
      component: () => import('@/views/JobNewView.vue'),
      meta: { title: '新建转换' },
    },
    {
      path: '/jobs/:id',
      name: 'job-detail',
      component: () => import('@/views/JobDetailView.vue'),
      meta: { title: '任务详情' },
    },
    {
      path: '/tools',
      name: 'tools',
      component: () => import('@/views/ToolsView.vue'),
      meta: { title: 'PDF 工具' },
    },
    {
      path: '/tools/tasks/:id',
      name: 'tool-task-detail',
      component: () => import('@/views/ToolTaskDetailView.vue'),
      meta: { title: '工具任务' },
    },
    {
      path: '/system',
      name: 'system',
      component: () => import('@/views/SystemView.vue'),
      meta: { title: '系统' },
    },
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
})

router.afterEach((to) => {
  const title = typeof to.meta.title === 'string' ? to.meta.title : ''
  document.title = title ? `${title} · MyBooks PDF2EPUB` : 'MyBooks PDF2EPUB'
})

export default router
