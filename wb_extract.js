// wb_extract.js —— 通过 ELECTRON_RUN_AS_NODE=1 WorkBuddy-app.exe wb_extract.js 运行。
// 直接用原生绑定取 atRestSecretKey 并解出 accessToken。不开调试端口、独立进程。
// 输出(stdout 一行 JSON): {"ok":true,"token":"...","uid":"..."} 或 {"ok":false,"err":"..."}
const crypto = require('crypto'), fs = require('fs'), os = require('os'), path = require('path');
function out(o) { try { process.stdout.write(JSON.stringify(o)); } catch (e) {} process.exit(o.ok ? 0 : 1); }

let binding;
try { binding = process._linkedBinding('electron_browser_workbuddy_storage'); }
catch (e) { out({ ok: false, err: 'no-binding: ' + (e && e.message || e) }); }
let atRest;
try { const payload = JSON.parse(binding.loggerGet()); atRest = payload && payload.atRestSecretKey; }
catch (e) { out({ ok: false, err: 'loggerGet: ' + (e && e.message || e) }); }
if (!atRest) out({ ok: false, err: 'no-atRestSecretKey' });

const key = crypto.createHash('sha256').update(atRest, 'utf8').digest();
const u32 = n => { const b = Buffer.alloc(4); b.writeUInt32BE(n >>> 0); return b; };
const elp = s => { const b = Buffer.from(s, 'utf8'); return Buffer.concat([u32(b.length), b]); };
const F = { file: 'WBEF1', field: 'WBEV1', record: 'WBER1', stream: 'WBES1' };
const N = { file: 1, field: 2, record: 3, stream: 4 };
const AADP = Buffer.from('WB-AAD\u0000', 'ascii');
function aad(keyId, suite, fr) { return Buffer.concat([AADP, Buffer.from([1]), elp(F[fr]), elp('sym-v1'), u32(suite), elp(keyId), Buffer.from([N[fr]]), Buffer.from([0]), Buffer.from([0])]); }
function openEnv(e, k, fr) { const d = crypto.createDecipheriv('aes-256-gcm', k, Buffer.from(e.nonce, 'base64'), { authTagLength: 16 }); d.setAAD(aad(e.keyId, e.suite, fr)); d.setAuthTag(Buffer.from(e.authTag, 'base64')); return Buffer.concat([d.update(Buffer.from(e.ciphertext, 'base64')), d.final()]); }
function dec(w) { const e = JSON.parse(Buffer.from(w.envelope, 'base64').toString('utf8')); return openEnv(e, key, 'field').toString('utf8'); }
function walk(o) { if (o && typeof o === 'object') { if (o.$wbEncrypted === 1 && typeof o.envelope === 'string') return dec(o); const r = Array.isArray(o) ? [] : {}; for (const k in o) r[k] = walk(o[k]); return r; } return o; }

const roots = [];
if (process.env.LOCALAPPDATA) roots.push(path.join(process.env.LOCALAPPDATA, 'CodeBuddyExtension', 'Data', 'Public'));
if (process.platform === 'darwin') {
  roots.push(path.join(os.homedir(), 'Library', 'Application Support', 'CodeBuddyExtension', 'Data', 'Public'));
  roots.push(path.join(os.homedir(), 'Library', 'Application Support', 'WorkBuddy'));
}
roots.push(path.join(os.homedir(), '.workbuddy'));
if (process.env.WORKBUDDY_CONFIG_DIR) roots.push(process.env.WORKBUDDY_CONFIG_DIR);
if (process.env.APPDATA) roots.push(path.join(process.env.APPDATA, 'WorkBuddy'));
let cand = [];
for (const r of roots) { const p = path.join(r, 'auth', 'workbuddy-desktop.info'); try { if (fs.existsSync(p)) cand.push(p); } catch (e) {} }
function search(root) { const o = [], st = [[root, 0]]; while (st.length) { const it = st.pop(), d = it[0], dep = it[1]; if (dep > 5) continue; let ents; try { ents = fs.readdirSync(d, { withFileTypes: true }); } catch (e) { continue; } for (const e of ents) { const fp = path.join(d, e.name); if (e.isDirectory()) st.push([fp, dep + 1]); else if (e.isFile() && e.name.slice(-5) === '.info' && path.basename(d) === 'auth') o.push(fp); } } return o; }
if (!cand.length) for (const r of roots) cand = cand.concat(search(r));

let lastErr = 'no-info-file';
for (const c of cand) {
  try {
    const info = JSON.parse(fs.readFileSync(c, 'utf8'));
    const s = walk(info);
    const tok = s && s.auth && s.auth.accessToken;
    if (!tok) { lastErr = 'no-accessToken'; continue; }
    let uid = (s.account && s.account.uid) || '';
    if (!uid) { try { const p = JSON.parse(Buffer.from(tok.split('.')[1], 'base64').toString('utf8')); uid = p.uid || p.userId || p.sub || ''; } catch (e) {} }
    out({ ok: true, token: tok, uid: uid, info: c });
  } catch (e) { lastErr = String(e && e.message || e); }
}
out({ ok: false, err: lastErr, candCount: cand.length });
