import { defineConfig } from 'vite';

// Library build: an ES module (for the app) and a standalone IIFE (`ThreoRenderer`) that the
// threo Python package inlines into its static HTML pages.
export default defineConfig({
  build: {
    lib: {
      entry: 'src/index.ts',
      name: 'ThreoRenderer',
      formats: ['es', 'iife'],
      fileName: (format) => (format === 'es' ? 'index.js' : 'threo-renderer.iife.js'),
    },
    minify: true,
    sourcemap: false,
    target: 'es2020',
  },
  test: {
    environment: 'node',
  },
});
