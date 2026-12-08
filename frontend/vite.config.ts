import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'

// Public pages search engines and ChatGPT may list. Logged-in screens and
// personal links (/i/:token invitations, /r/:code referrals, /checkin) are
// kept out: they are per guest, and some carry a guest's name.
const PUBLIC_PAGES = ['/', '/faq', '/providers', '/terms', '/privacy']
const SITE = 'https://daawatey.com'

// Writes robots.txt and sitemap.xml into the build. Staging is built from the
// same code (deploy.yml, VITE_FIREBASE_PROJECT_ID=daawatey-staging), and must
// not be indexed, so its robots.txt shuts every crawler out and it gets no
// sitemap. Local builds without the variable count as prod.
function crawlerFiles(): Plugin {
  return {
    name: 'crawler-files',
    apply: 'build',
    generateBundle() {
      const staging = (process.env.VITE_FIREBASE_PROJECT_ID || '').includes('staging')
      if (staging) {
        this.emitFile({ type: 'asset', fileName: 'robots.txt', source: 'User-agent: *\nDisallow: /\n' })
        return
      }
      const robots = [
        'User-agent: *',
        'Allow: /',
        ...['/i/', '/r/', '/checkin/', '/events', '/dashboard', '/profile', '/my-', '/notifications',
          '/users', '/audit-log', '/event-requests', '/venues', '/venue-schedule', '/planned-weddings',
          '/manage-providers', '/affiliates', '/become-partner', '/login', '/register', '/forgot-password', '/reset-password',
        ].map((p) => `Disallow: ${p}`),
        '',
        `Sitemap: ${SITE}/sitemap.xml`,
        '',
      ].join('\n')
      const sitemap = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        ...PUBLIC_PAGES.map((p) => `  <url><loc>${SITE}${p}</loc></url>`),
        '</urlset>',
        '',
      ].join('\n')
      this.emitFile({ type: 'asset', fileName: 'robots.txt', source: robots })
      this.emitFile({ type: 'asset', fileName: 'sitemap.xml', source: sitemap })
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), crawlerFiles()],
  resolve: {
    alias: {
      // Matches the original app's (github.com/saher987/zaffaf) @/* alias —
      // ported pages/components use it throughout, unchanged.
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
})
