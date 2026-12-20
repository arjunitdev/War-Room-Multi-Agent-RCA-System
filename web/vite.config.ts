import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react-swc';

// The React app calls the FastAPI server on port 8000. While you run
// `npm run dev`, Vite forwards /api and /webhook there, so hot reload works
// against the real backend.
export default defineConfig({
  plugins: [react()],
  build: {
    target: 'esnext',
    outDir: 'build',
  },
  server: {
    port: 3000,
    proxy: {
      '/api': 'http://localhost:8000',
      '/webhook': 'http://localhost:8000',
    },
  },
});
