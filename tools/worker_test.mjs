// Teste local do Worker com chamadas SIMULADAS (não fala com a Meta). Uso: node tools/worker_test.mjs
import fs from "fs"; import os from "os"; import path from "path"; import crypto from "crypto"; import { pathToFileURL } from "url";
const root = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const tmp = path.join(os.tmpdir(), "worker_under_test.mjs");
fs.copyFileSync(path.join(root, "worker", "worker.js"), tmp);
const w = (await import(pathToFileURL(tmp).href)).default;
const dm = JSON.parse(fs.readFileSync(path.join(root, "dm.json")));
const ids = Object.keys(dm);
const env = { IG_ACCESS_TOKEN: "TOK", APP_SECRET: "SEC", VERIFY_TOKEN: "VER", ADMIN_KEY: "ADM", IG_USER_ID: "1784", DATA_URL: "http://data" };
let state = { [ids[0]]: { media_id: "M1" } }, captionOf = "outra legenda";
const calls = [];
globalThis.fetch = async (u, o = {}) => {
  u = String(u); calls.push({ u, o });
  if (u.endsWith("/dm.json")) return new Response(JSON.stringify(dm));
  if (u.endsWith("/state/published.json")) return new Response(JSON.stringify(state));
  if (u.includes("?fields=caption")) return new Response(JSON.stringify({ caption: captionOf }));
  return new Response(JSON.stringify({ recipient_id: "9", message_id: "m" }));
};
let ok = 0, bad = 0; const t = (n, c) => { c ? ok++ : bad++; console.log(c ? "OK  " : "FAIL", n); };
const sign = (b) => "sha256=" + crypto.createHmac("sha256", "SEC").update(b).digest("hex");
const ctx = { p: [], waitUntil(x) { this.p.push(x); } };
const mk = (v) => JSON.stringify({ object: "instagram", entry: [{ id: "1784", changes: [{ field: "comments", value: v }] }] });
const post = async (body, sig) => { ctx.p = []; const r = await w.fetch(new Request("https://w/webhook", { method: "POST", body, headers: { "x-hub-signature-256": sig } }), env, ctx); await Promise.all(ctx.p); return r; };
const sent = () => calls.find((c) => c.u.endsWith("/1784/messages"));

let r = await w.fetch(new Request("https://w/webhook?hub.mode=subscribe&hub.verify_token=VER&hub.challenge=123"), env, ctx);
t("verificação GET", r.status === 200 && (await r.text()) === "123");
r = await w.fetch(new Request("https://w/webhook?hub.mode=subscribe&hub.verify_token=X&hub.challenge=123"), env, ctx);
t("verify token errado = 403", r.status === 403);

let b = mk({ id: "c1", text: "Eu QUERO o guia!!", from: { id: "55", username: "ana" }, media: { id: "M1" } });
r = await post(b, "sha256=ruim"); t("assinatura ruim = 401", r.status === 401);
calls.length = 0; r = await post(b, sign(b));
const m = sent(); const body = m && JSON.parse(m.o.body);
t("DM enviada com comment_id", body?.recipient?.comment_id === "c1");
t("link do guia na DM", body?.message?.text.includes("go.hotmart.com/K108420760O"));
t("token no header, não na URL", m?.o.headers.Authorization === "Bearer TOK" && !m.u.includes("TOK"));
console.log("\n--- mensagem ---\n" + body?.message?.text + "\n");

for (const [label, text] of [["acento/caixa 'GUIA'", "GUIA"], ["'Quero 😍'", "Quero 😍"], ["'link pfv'", "link pfv"], ["'ebook?'", "ebook?"]]) {
  calls.length = 0; b = mk({ id: "k", text, from: { id: "5" }, media: { id: "M1" } }); await post(b, sign(b)); t("palavra-chave " + label, !!sent());
}
for (const [label, text] of [["'lindo demais'", "lindo demais"], ["'requeiro' (não é 'quero')", "requeiro"], ["'guiado'", "guiado"]]) {
  calls.length = 0; b = mk({ id: "k", text, from: { id: "5" }, media: { id: "M1" } }); await post(b, sign(b)); t("sem DM para " + label, !sent());
}
calls.length = 0; b = mk({ id: "c2", text: "quero", from: { id: "1784" }, media: { id: "M1" } }); await post(b, sign(b)); t("ignora a própria conta", !sent());
calls.length = 0; b = mk({ id: "c3", text: "quero", from: { id: "5" }, media: { id: "M1" }, parent_id: "c1" }); await post(b, sign(b)); t("ignora resposta em thread", !sent());
calls.length = 0; b = mk({ id: "c4", text: "quero", from: { id: "5" }, media: { id: "M2" } }); await post(b, sign(b)); t("post sem DM configurada não envia", !sent());
captionOf = dm[ids[1]].caption_head + " ...resto"; calls.length = 0; b = mk({ id: "c5", text: "guia", from: { id: "5" }, media: { id: "M3" } }); await post(b, sign(b));
t("acha o post pela legenda se o media_id não bater", !!sent());
env.DRY_RUN = "1"; calls.length = 0; b = mk({ id: "c6", text: "quero", from: { id: "5" }, media: { id: "M1" } }); await post(b, sign(b)); t("DRY_RUN não envia", !sent()); delete env.DRY_RUN;
env.PUBLIC_REPLY = "1"; calls.length = 0; b = mk({ id: "c7", text: "quero", from: { id: "5" }, media: { id: "M1" } }); await post(b, sign(b)); t("resposta pública quando ligada", calls.some((c) => c.u.endsWith("/c7/replies"))); delete env.PUBLIC_REPLY;
r = await w.fetch(new Request("https://w/admin/status?key=errada"), env, ctx); t("admin sem chave = 401", r.status === 401);
calls.length = 0; r = await w.fetch(new Request("https://w/admin/subscribe?key=ADM"), env, ctx);
t("admin assina o campo comments", calls.some((c) => c.u.includes("/1784/subscribed_apps?subscribed_fields=comments") && c.o.method === "POST"));
console.log(`\n${ok} ok, ${bad} falhas`); process.exit(bad ? 1 : 0);
