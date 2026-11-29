import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const isPagesBuild = process.env.GITHUB_ACTIONS === 'true';
export default defineConfig({
  base: isPagesBuild ? '/LCR-ResearchHub/' : '/',
  plugins: [react()]
});