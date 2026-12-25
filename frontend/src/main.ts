import { createApp } from 'vue';
import { createPinia } from 'pinia';
import App from './App.vue';
import router from './router.ts';
import './style.css';
import './oh-ui.css';
import './lifecycle-ui.css';

const app = createApp(App);
app.use(createPinia());
app.use(router);
app.mount('#app');
