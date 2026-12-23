import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react-swc';

// BASE_PATH lets the same build live under a sub-path, e.g. /wsmartbuy/ behind the preview gateway.
export default defineConfig({
  base: process.env.BASE_PATH || '/',
  plugins: [react()],
  server: {
    proxy: { '/api': 'http://localhost:5000' },
  },
});
