# Instagram automático: @felipeleal_ia

Sistema de conteúdo + publicação automática. Os posts ficam em `posts/`, as imagens são geradas por `render.py` e o `publisher/publish.py` publica todo dia útil às 19h (Brasília) pelo GitHub Actions.

```
brand/        paleta 60/30/10, fontes, foto e capa do ebook
posts/<id>/   post.json (texto, slides, legenda) + slides/*.jpg (gerados)
render.py     gera os JPEGs a partir do post.json
tools/check.py  confere tudo antes de publicar
publisher/    publish.py (publica) e refresh_token.py (renova o token)
state/        published.json (o que já foi publicado, para não repetir)
.github/workflows/  rotina diária e renovação do token
ESTRATEGIA.md / CALENDARIO.csv  estratégia e calendário de 20 posts
```

## O que só você pode fazer (login e chaves são seus)

### 1. Conta do Instagram
A conta precisa ser **profissional** (Criador de conteúdo ou Empresa): Configurações > Tipo de conta e ferramentas. Com o "Login do Instagram" da API **não é preciso** ter uma Página do Facebook.

### 2. App e token da Meta
1. Entre em **developers.facebook.com** com a sua conta e crie um app (tipo *Empresa/Business*).
2. Adicione o produto **Instagram** e escolha **API do Instagram com login do Instagram**.
3. Adicione a conta `felipeleal_ia` ao app e gere o token, marcando as permissões `instagram_business_basic` e `instagram_business_content_publish`. Guarde o token (vale 60 dias) e o ID da conta.
4. Como o app só publica na **sua própria conta**, ele pode ficar em modo de desenvolvimento, sem revisão da Meta. Confirme no painel, porque a Meta muda essas telas com frequência.

> **Nunca cole o token em conversa, e-mail ou arquivo do repositório.** Ele dá acesso à sua conta.

### 3. GitHub
1. Crie um repositório **público** e envie esta pasta (`git init`, `git add .`, `git commit`, `git push`). Público porque a Meta baixa as imagens por um endereço aberto; se preferir repositório privado, hospede a pasta `posts/` em outro endereço público (Cloudflare R2, S3 etc.) e aponte `MEDIA_BASE_URL` para ele.
2. Em **Settings > Secrets and variables > Actions**:
   - *Secrets:* `IG_ACCESS_TOKEN` (o token) e, opcional, `GH_PAT` (token do GitHub com permissão "Secrets: read and write" neste repositório, para renovar o token sozinho).
   - *Variables:* `MEDIA_BASE_URL` = `https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPO/main` e `IG_USER_ID` (opcional).
3. Em **Actions**, rode **Publicar no Instagram** com *dry_run* ligado. Ele deve listar o post do dia sem enviar nada.
4. Faça um teste real com um post de teste (`only` = id do post, *dry_run* desligado). Conferido o resultado, apague o post de teste do Instagram se não quiser deixá-lo.

## Rotina semanal (5 minutos)

1. Peça ao Claude (aqui ou no Claude Code, na pasta do repositório): *"produza a semana de DD/MM"*.
2. Revise as imagens em `out/` (contact sheet) e as legendas.
3. `python tools/check.py` e `git push` até domingo. A rotina publica sozinha de segunda a sexta às 19h.
4. **Reels:** grave o vídeo com o roteiro de `post.json`, salve como `posts/<id>/reel.mp4` (vertical, MP4) e envie junto. Sem o vídeo, o post do dia **não é publicado** e o workflow avisa por falha de propósito.

## Comandos

```bash
pip install playwright pillow && playwright install chromium   # uma vez
python render.py --sheet        # gera slides + miniaturas em out/
python tools/check.py           # confere os posts
DRY_RUN=1 python publisher/publish.py --only 2026-11-25_5-erros-de-prompt   # simula
```

## Limites e cuidados

- A API só aceita **JPEG** para imagens (já é o que o `render.py` gera) e a mídia precisa estar em URL pública.
- O Instagram não tem agendamento nativo pela API, por isso a hora vem do agendador do GitHub. Ele pode atrasar alguns minutos.
- Antes de publicar, o script confere os últimos posts da conta e **não repete** uma legenda que já exista.
- Não testei a publicação real: ela depende do seu token. Faça os passos 3 e 4 acima antes de confiar na rotina.
- Conteúdo realista feito por IA (rostos, cenas) deve ter `"ai_generated": true` no `post.json` para ligar o rótulo de IA.

## Token da BM (usuário do sistema) em vez do login do Instagram

Se você usar o app da Business Manager com **token de usuário do sistema** (conta do Instagram ligada a uma Página do Facebook):
- Variável `IG_API_BASE` = `https://graph.facebook.com/v25.0` e `IG_USER_ID` = id numérico da conta do Instagram (obrigatório neste modo).
- Permissões do token: `instagram_basic`, `instagram_content_publish` e `pages_show_list` (e `pages_read_engagement`, se a Meta pedir). Gere o token com o app e a conta do Instagram atribuídos ao usuário do sistema.
- O token de usuário do sistema pode ser criado sem expiração, então a renovação (`refresh-token.yml`) não é necessária: desative esse workflow.
- Se usar `IG_USER_ID`/`IG_API_BASE`, mantenha `MEDIA_BASE_URL` como antes. O restante do fluxo é igual.

## Subagentes

`.claude/agents/` tem `pesquisador`, `produtor` e `revisor`. Abra a pasta no Claude Code e peça "produza a semana de DD/MM": o Claude orquestra os três.

## Resposta automática por DM (Cloudflare Worker)

Quem comentar a palavra-chave (ex.: GUIA) num post de oferta recebe o link por mensagem. Código em `worker/worker.js`, lista de posts em `dm.json`.

1. Cloudflare > Workers & Pages > Create > Hello World, nome `felipe-dm`. Edit code, cole `worker/worker.js` e Deploy.
2. Settings > Variables and Secrets. **Secrets:** `IG_ACCESS_TOKEN` (token com permissões de comentários e mensagens), `APP_SECRET` (App settings > Basic), `VERIFY_TOKEN` (palavra sua), `ADMIN_KEY` (outra palavra sua, diferente). **Text:** `IG_USER_ID` = `17841438314779496`, `DATA_URL` = `https://raw.githubusercontent.com/Leal2508/Insta/main`, `DRY_RUN` = `1`.
3. Painel do app (RedeSocial) > Instagram > Webhooks: URL `https://SEU-WORKER.workers.dev/webhook` e o mesmo `VERIFY_TOKEN`. Verifique e assine o campo `comments`.
4. Abra `https://SEU-WORKER.workers.dev/admin/subscribe?key=SUA_ADMIN_KEY` e depois `/admin/status?key=...`.
5. Teste com outra conta (não a `felipeleal_ia`): comente "guia" no post de 27/11. Em Observability > Logs deve aparecer o post reconhecido. Se estiver certo, apague `DRY_RUN`.
6. Token: o atual foi criado para publicar. Gere um novo do usuário do sistema incluindo `instagram_manage_comments` e `instagram_manage_messages` e troque o secret `IG_ACCESS_TOKEN` na Cloudflare (e no GitHub, para manter a publicação).
