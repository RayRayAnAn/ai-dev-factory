<script setup lang="ts">
import { computed } from 'vue';

const props = defineProps<{ name: string; size?: number }>();

const paths: Record<string, string> = {
  home: 'M3 10.5 12 4l9 6.5V20a1 1 0 0 1-1 1h-6v-6H10v6H4a1 1 0 0 1-1-1z',
  projects: 'M3 7h6l2 2h10v11H3z',
  account: 'M12 4a3.5 3.5 0 1 0 0 7 M5 20c1-3.5 4.2-5 7-5s6 1.5 7 5',
  docs: 'M5 4h9l5 5v12H5z M14 4v5h5',
  features: 'M12 3l2.6 5.8L21 9.4l-4.3 4.7L17.6 21 12 18l-5.6 3 .9-6.9L3 9.4l6.4-.6z',
  board: 'M4 5h16v14H4z M8 9h3v6H8z M13.5 9h3v4h-3z',
  execution: 'M4 7l5 5-5 5 M12 17h8',
  chat: 'M4 6h16v10H7l-3 4z',
  settings: 'M4 6h16 M4 18h16 M8 3v6 M16 15v6',
  refresh: 'M20 7v5h-5 M4 12a8 8 0 1 1 2.3 6.7 M4 17v-5h5',
};

const size = computed(() => props.size ?? 20);
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.7"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="paths[name] ?? paths.home" />
  </svg>
</template>
