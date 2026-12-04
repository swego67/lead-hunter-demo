import { defineConfig } from 'vite';

export default defineConfig({
  base: '/react/',
  build: { outDir: '../platform_app/react_dist', emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0 },
});
