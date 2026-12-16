import { defineConfig } from 'vite';

export default defineConfig({
  base: './',
  server: { open: false, host: '127.0.0.1', port: 5181 },
  build: {
    chunkSizeWarningLimit: 1600,
    rollupOptions: { output: { manualChunks: { three: ['three'], echarts: ['echarts'] } } },
  },
});
