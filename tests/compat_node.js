// Confere, com o WebCrypto do Node (o mesmo da web), que o formato gerado pelo Python abre.
// Uso: node compat_node.js ARQUIVO.json  (entrada: usuarios.json do teste + usuario, senha, cifrado)
const fs = require('fs');
const entrada = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const subtle = globalThis.crypto.subtle;
const enc = new TextEncoder();
const dec64 = (t) => new Uint8Array(Buffer.from(t, 'base64'));
(async () => {
  const nome = entrada.usuario.normalize('NFC').trim().toLowerCase();
  const segredo = nome + '\n' + entrada.senha.normalize('NFC');
  const base = await subtle.importKey('raw', enc.encode(segredo), 'PBKDF2', false, ['deriveBits']);
  let k = null, perfil = null;
  for (const u of entrada.usuarios.usuarios) {
    try {
      const bits = await subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: dec64(u.sal), iterations: entrada.usuarios.iteracoes }, base, 256);
      const env = await subtle.importKey('raw', bits, 'AES-GCM', false, ['decrypt']);
      k = await subtle.decrypt({ name: 'AES-GCM', iv: dec64(u.iv), additionalData: enc.encode(u.id) }, env, dec64(u.chave));
      perfil = u.perfil;
      break;
    } catch (e) { /* proxima entrada */ }
  }
  if (!k) throw new Error('usuario ou senha incorretos');
  const chave = await subtle.importKey('raw', k, 'AES-GCM', false, ['decrypt']);
  const carga = dec64(entrada.cifrado[perfil]);
  const claro = await subtle.decrypt({ name: 'AES-GCM', iv: carga.slice(0, 12), additionalData: enc.encode('monitor-prefeito:painel:v1:' + perfil) }, chave, carga.slice(12));
  process.stdout.write(perfil + '|' + Buffer.from(claro).toString('utf8'));
})().catch((e) => { process.stderr.write(String(e)); process.exit(1); });
