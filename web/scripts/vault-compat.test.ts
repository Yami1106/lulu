// Checks the browser vault code opens what Python locked, and vice versa.
// Run: node --experimental-strip-types web/scripts/vault-compat.test.ts <fixture.json> <out.json>
import { readFileSync, writeFileSync } from 'node:fs'
import { lockForInbox, seal, unlockInbox, unseal } from '../src/vault.ts'

const [fixturePath, outPath] = process.argv.slice(2)
const f = JSON.parse(readFileSync(fixturePath, 'utf8'))

const payload = await unseal(f.vault, f.passphrase)
if (JSON.stringify(payload) !== JSON.stringify(f.payload)) throw new Error('vault payload mismatch')
let rejected = false
try { await unseal(f.vault, 'not the passphrase') } catch { rejected = true }
if (!rejected) throw new Error('wrong passphrase opened the vault')
const msg = await unlockInbox<{ markdown: string }>(f.inbox_item, f.inbox_private_key)
if (msg.markdown !== '# hi') throw new Error('inbox mismatch')

// Lock things here for Python to open.
writeFileSync(outPath, JSON.stringify({
  vault: await seal({ files: { 'x.txt': 'from browser' }, secrets: {}, inbox_private_key: '' }, f.passphrase, 1000),
  inbox_item: await lockForInbox({ kind: 'laptop_task', task: 'from browser' }, f.inbox_public_key),
}))
console.log('browser vault ok: opened Python vault + inbox, wrong passphrase rejected, wrote items for Python')
// Cups_Y1106
