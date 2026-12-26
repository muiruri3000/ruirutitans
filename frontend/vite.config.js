import crypto from 'node:crypto';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

function cacheBustEntryTagsPlugin() {
  const buildId = crypto.randomBytes(5).toString('hex');
  return {
    name: 'cache-bust-entry-tags',
    transformIndexHtml(html) {
      return html
        .replace(/(\/static\/js\/titans\.js)(?!\?)/g, `$1?v=${buildId}`)
        .replace(/(\/static\/css\/titans\.css)(?!\?)/g, `$1?v=${buildId}`)
        .replace(/(\/static\/bootstrap-init\.js)(?!\?)/g, `$1?v=${buildId}`);
    },
  };
}

export default defineConfig({
  plugins: [react(), cacheBustEntryTagsPlugin()],
  base: '/static/',
  build: {
    target: 'es2022',
    minify: 'esbuild',
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: {
        entryFileNames: 'js/titans.js',
        chunkFileNames: 'js/[name]-[hash].js',
        manualChunks: {
          vendor: ['react', 'react-dom'],
          icons: ['lucide-react'],
        },
        assetFileNames: (assetInfo) => {
          if (assetInfo.name && assetInfo.name.endsWith('.css')) {
            return 'css/titans.css';
          }
          return 'assets/[name]-[hash].[ext]';
        },
      },
    },
  },
  server: {
    port: 5173,
    host: '0.0.0.0',
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/fixtures': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/admin': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/categories': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
});
