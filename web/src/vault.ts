// Lulu's vault in the browser (WebCrypto). Same format as lulu/vault.py.
// AES-256-GCM with a PBKDF2-SHA256 key from the passphrase; inbox messages are
// RSA-OAEP-256 + AES-256-GCM, unlocked with the private key stored inside the vault.

export type SealedVault = {
  v: number; kdf: { name: 'PBKDF2'; hash: 'SHA-256'; iterations: number; salt: string }
  alg: 'AES-256-GCM'; iv: string; ct: string; updated?: number
}
export type InboxItem = { v: number; alg: string; ek: string; iv: string; ct: string }
export type VaultPayload = {
  files: Record<string, string>
  secrets: { anthropic_api_key?: string; ntfy_topic?: string; github_token?: string }
  inbox_private_key: string
}

const AAD = new TextEncoder().encode('lulu-vault-v1')
const subtle = globalThis.crypto.subtle

const b64 = (b: ArrayBuffer | Uint8Array) => {
  const bytes = b instanceof Uint8Array ? b : new Uint8Array(b)
  let s = ''
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  return btoa(s)
}
const unb64 = (s: string) => Uint8Array.from(atob(s), c => c.charCodeAt(0))

async function derive(passphrase: string, salt: Uint8Array<ArrayBuffer>, iterations: number) {
  const base = await subtle.importKey('raw', new TextEncoder().encode(passphrase), 'PBKDF2', false, ['deriveKey'])
  return subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations }, base,
    { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt'])
}

export async function unseal(blob: SealedVault, passphrase: string): Promise<VaultPayload> {
  const key = await derive(passphrase, unb64(blob.kdf.salt), blob.kdf.iterations)
  const pt = await subtle.decrypt({ name: 'AES-GCM', iv: unb64(blob.iv), additionalData: AAD }, key, unb64(blob.ct))
  return JSON.parse(new TextDecoder().decode(pt))
}

export async function seal(payload: VaultPayload, passphrase: string, iterations = 600_000): Promise<SealedVault> {
  const salt = crypto.getRandomValues(new Uint8Array(16))
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const key = await derive(passphrase, salt, iterations)
  const ct = await subtle.encrypt({ name: 'AES-GCM', iv, additionalData: AAD }, key,
    new TextEncoder().encode(JSON.stringify(payload)))
  return { v: 1, kdf: { name: 'PBKDF2', hash: 'SHA-256', iterations, salt: b64(salt) },
           alg: 'AES-256-GCM', iv: b64(iv), ct: b64(ct), updated: Math.floor(Date.now() / 1000) }
}

const OAEP = { name: 'RSA-OAEP', hash: 'SHA-256' } as const

export async function unlockInbox<T = Record<string, unknown>>(item: InboxItem, privPkcs8B64: string): Promise<T> {
  const priv = await subtle.importKey('pkcs8', unb64(privPkcs8B64), OAEP, false, ['decrypt'])
  const raw = await subtle.decrypt(OAEP, priv, unb64(item.ek))
  const key = await subtle.importKey('raw', raw, 'AES-GCM', false, ['decrypt'])
  const pt = await subtle.decrypt({ name: 'AES-GCM', iv: unb64(item.iv) }, key, unb64(item.ct))
  return JSON.parse(new TextDecoder().decode(pt))
}

export async function lockForInbox(message: unknown, pubSpkiB64: string): Promise<InboxItem> {
  const pub = await subtle.importKey('spki', unb64(pubSpkiB64), OAEP, false, ['encrypt'])
  const raw = crypto.getRandomValues(new Uint8Array(32))
  const key = await subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt'])
  const iv = crypto.getRandomValues(new Uint8Array(12))
  const ct = await subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(message)))
  return { v: 1, alg: 'RSA-OAEP-256+A256GCM', ek: b64(await subtle.encrypt(OAEP, pub, raw)), iv: b64(iv), ct: b64(ct) }
}
// Cups_Y1106
