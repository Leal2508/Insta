// Cloudflare Worker: comentário com palavra-chave num post de oferta -> resposta privada (DM) com o link.
// Conta: @felipeleal_ia. Só posts que têm o campo "dm" no post.json respondem (ver dm.json).
//
// Variáveis (Cloudflare > Settings > Variables and Secrets):
//   Secret: IG_ACCESS_TOKEN, APP_SECRET, VERIFY_TOKEN, ADMIN_KEY
//   Text:   IG_USER_ID, DATA_URL (ex.: https://raw.githubusercontent.com/Leal2508/Insta/main),
//           GRAPH_BASE (opcional, padrão https://graph.facebook.com/v25.0),
//           DRY_RUN ("1" = só registra no log, não envia), PUBLIC_REPLY ("1" = também responde no comentário)

const DEFAULT_KEYWORDS = ["guia", "ebook", "quero", "link"];

const norm = (s) =>
  String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/\s+/g, " ").trim();

const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function matchesKeyword(text, keywords) {
  const t = norm(text);
  return keywords.some((k) => new RegExp(`(^|[^a-z0-9])${esc(norm(k))}($|[^a-z0-9])`).test(t));
}

async function hmacHex(secret, body) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(body));
  return [...new Uint8Array(sig)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r ^= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

const base = (env) => (env.GRAPH_BASE || "https://graph.facebook.com/v25.0").replace(/\/$/, "");

async function graph(env, method, path, body) {
  const r = await fetch(`${base(env)}/${path}`, {
    method,
    headers: { Authorization: `Bearer ${env.IG_ACCESS_TOKEN}`, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const json = await r.json().catch(() => ({}));
  return { ok: r.ok, status: r.status, json };
}

async function loadJson(url) {
  const r = await fetch(url, { cf: { cacheTtl: 60 } });
  if (!r.ok) throw new Error(`${url} -> HTTP ${r.status}`);
  return r.json();
}

// Descobre o post pelo media_id (state/published.json); se não achar, pela legenda da mídia.
async function findPost(env, mediaId) {
  let dm, state = {};
  try {
    dm = await loadJson(`${env.DATA_URL}/dm.json`);
  } catch (e) {
    console.log("dm.json indisponível:", e.message);
    return null;
  }
  try {
    state = await loadJson(`${env.DATA_URL}/state/published.json`);
  } catch (e) {
    console.log("published.json indisponível:", e.message);
  }
  for (const [id, info] of Object.entries(state)) {
    if (String(info.media_id) === String(mediaId) && dm[id]) return { id, ...dm[id] };
  }
  const m = await graph(env, "GET", `${mediaId}?fields=caption`);
  if (m.ok && m.json.caption) {
    const head = norm(m.json.caption).slice(0, 40);
    for (const [id, p] of Object.entries(dm)) {
      if (p.caption_head && norm(p.caption_head).slice(0, 40) === head) return { id, ...p };
    }
  }
  return null;
}

function buildMessage(p) {
  if (p.message) return p.message.replace("{link}", p.link);
  return (
    `Oi! Que bom que você comentou 🙌\n\n` +
    (p.name ? `${p.name}\n` : "") +
    `${p.link}\n\n` +
    `Se tiver qualquer dúvida, é só responder esta mensagem.\n\n— Felipe | @felipeleal_ia`
  );
}

async function handleComment(env, value) {
  const { id: commentId, text = "", from = {}, media, parent_id } = value;
  if (!commentId || !media || !media.id) return;
  if (String(from.id) === String(env.IG_USER_ID)) return; // comentário da própria conta
  if (parent_id) return; // resposta dentro de uma conversa de comentários

  const post = await findPost(env, media.id);
  if (!post) {
    console.log("post sem DM configurada (ignorado):", media.id);
    return;
  }
  const keywords = post.keywords && post.keywords.length ? post.keywords : DEFAULT_KEYWORDS;
  if (!matchesKeyword(text, keywords)) {
    console.log("sem palavra-chave:", JSON.stringify(text).slice(0, 80));
    return;
  }
  console.log("comentário de", from.username, "| post", post.id);
  if (env.DRY_RUN === "1") return;

  const dm = await graph(env, "POST", `${env.IG_USER_ID}/messages`, {
    recipient: { comment_id: commentId },
    message: { text: buildMessage(post) },
  });
  console.log("DM:", dm.status, JSON.stringify(dm.json).slice(0, 300));

  if (dm.ok && env.PUBLIC_REPLY === "1") {
    const variants = ["Te mandei no direct! 💛", "Enviei por mensagem, dá uma olhada! 🙌", "Link no seu direct! ✅"];
    const pick = variants[Math.floor(Math.random() * variants.length)];
    const rep = await graph(env, "POST", `${commentId}/replies`, { message: pick });
    console.log("Resposta pública:", rep.status);
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);

    if (url.pathname === "/webhook" && request.method === "GET") {
      const ok = url.searchParams.get("hub.mode") === "subscribe" && url.searchParams.get("hub.verify_token") === env.VERIFY_TOKEN;
      return ok ? new Response(url.searchParams.get("hub.challenge"), { status: 200 }) : new Response("forbidden", { status: 403 });
    }

    if (url.pathname === "/webhook" && request.method === "POST") {
      const raw = await request.text();
      const got = (request.headers.get("x-hub-signature-256") || "").replace("sha256=", "");
      const want = await hmacHex(env.APP_SECRET, raw);
      if (!got || !safeEqual(got, want)) return new Response("invalid signature", { status: 401 });
      let payload;
      try {
        payload = JSON.parse(raw);
      } catch {
        return new Response("bad json", { status: 400 });
      }
      for (const entry of payload.entry || []) {
        for (const ch of entry.changes || []) {
          if (ch.field === "comments" && ch.value) {
            ctx.waitUntil(handleComment(env, ch.value).catch((e) => console.log("erro:", e.message)));
          }
        }
      }
      return new Response("ok", { status: 200 });
    }

    if (url.pathname.startsWith("/admin/")) {
      if (!env.ADMIN_KEY || url.searchParams.get("key") !== env.ADMIN_KEY) return new Response("unauthorized", { status: 401 });
      if (url.pathname === "/admin/subscribe") {
        const r = await graph(env, "POST", `${env.IG_USER_ID}/subscribed_apps?subscribed_fields=comments`);
        return Response.json({ subscribe: r });
      }
      if (url.pathname === "/admin/status") {
        const [acc, subs] = await Promise.all([
          graph(env, "GET", `${env.IG_USER_ID}?fields=username`),
          graph(env, "GET", `${env.IG_USER_ID}/subscribed_apps`),
        ]);
        return Response.json({ conta: acc, assinaturas: subs, dry_run: env.DRY_RUN === "1", public_reply: env.PUBLIC_REPLY === "1" });
      }
    }

    return new Response("ok", { status: 200 });
  },
};
