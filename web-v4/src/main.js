import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './styles/base.css'
import './styles/dossier.css'
import './styles/smartfarm-theme.css'

createApp(App).use(router).mount('#app')
