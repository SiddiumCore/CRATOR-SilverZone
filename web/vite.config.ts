import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// @ts-expect-error The build-only plugin uses plain Node JavaScript.
import { bundleOrigins } from './bundle-origins.mjs'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), bundleOrigins()],
  base: './', // Use relative paths so the UI works when served from any path
})
