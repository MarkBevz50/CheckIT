import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'

// E1.20: one scenario. The home page takes the tender number, the tender page holds everything about the tender,
// "Мої перевірки" is the history. The old tool pages are gone; their addresses lead to the new ones.
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  scrollBehavior() {
    return { top: 0 }
  },
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/method', name: 'method', component: () => import('../views/MethodView.vue') },
    { path: '/register', name: 'register', component: () => import('../views/RegisterView.vue'), meta: { guestOnly: true } },
    { path: '/signin', name: 'SignIn', component: () => import('@/views/SignInView.vue'), meta: { guestOnly: true } },
    { path: '/checks', name: 'Checks', component: () => import('@/views/tenders/TenderListView.vue'), meta: { requiresAuth: true } },
    { path: '/tenders/:id', name: 'TenderDetail', component: () => import('@/views/tenders/TenderDetailView.vue'), meta: { requiresAuth: true } },

    // old addresses
    { path: '/about', redirect: '/method' },
    { path: '/tenders', redirect: '/checks' },
    { path: '/search-tender', redirect: '/' },
    { path: '/xpath', redirect: '/' },
    { path: '/excel-page', redirect: '/' },
  ],
})

router.beforeEach((to, from, next) => {
  const isAuthenticated = !!localStorage.getItem('token')

  if (to.meta.requiresAuth && !isAuthenticated) {
    return next('/signin')
  }

  if (to.meta.guestOnly && isAuthenticated) {
    return next('/')
  }

  next()
})

export default router
