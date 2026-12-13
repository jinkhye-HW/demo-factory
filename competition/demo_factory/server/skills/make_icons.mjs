// Builds icons.svg (a hidden <symbol> sprite injected into every built app) from the lucide icons the web UI already uses.
// Run from web/:  node ../server/skills/make_icons.mjs
import fs from 'fs'
const NAMES = ['check', 'x', 'triangle-alert', 'circle-alert', 'info', 'search', 'funnel', 'chevron-right', 'chevron-down', 'arrow-left',
  'arrow-right', 'file-text', 'files', 'user', 'users', 'clock', 'calendar', 'sparkles', 'send', 'download', 'upload', 'refresh-cw',
  'languages', 'shield-check', 'loader-circle', 'pencil', 'trash-2', 'plus', 'circle-check', 'circle-x', 'list-checks', 'history',
  'building-2', 'wallet', 'receipt', 'stethoscope', 'pill', 'package', 'truck', 'map-pin', 'phone', 'mail', 'message-square', 'eye', 'printer', 'settings']
const out = []
for (const n of NAMES) {
  const dir = new URL('../../web/node_modules/lucide-react/dist/esm/icons/', import.meta.url)
  let file = `${n}.mjs`
  const alias = fs.readFileSync(new URL(file, dir), 'utf8').match(/from '\.\/(.+?\.mjs)'/)  // renamed icons re-export the new name
  if (alias && !alias[1].startsWith('..')) file = alias[1]
  const { __iconData } = await import(new URL(file, dir))
  const body = __iconData.node.map(([tag, a]) => `<${tag} ${Object.entries(a).filter(([k]) => k !== 'key').map(([k, v]) => `${k}="${v}"`).join(' ')}/>`).join('')
  out.push(`<symbol id="i-${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${body}</symbol>`)
}
fs.writeFileSync(new URL('./icons.svg', import.meta.url), `<svg xmlns="http://www.w3.org/2000/svg" style="display:none" aria-hidden="true">${out.join('')}</svg>\n`)
console.log(NAMES.length, 'icons')
