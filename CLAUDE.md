# Instruções para o Claude Code neste repositório

Projeto: conteúdo diário de @felipeleal_ia (Felipe Leal | Soluções com IA) sobre IA em educação e empreendedorismo, em português do Brasil.

## Quando o Felipe pedir "produza a semana de DD/MM"

1. Leia `ESTRATEGIA.md` e `CALENDARIO.csv`. Siga o ritmo: seg reel, ter carrossel Educação, qua carrossel Prompts, qui carrossel Empreendedorismo, sex imagem única.
2. Crie uma pasta `posts/AAAA-MM-DD_slug/` por dia com `post.json` (copie a estrutura de um post existente do mesmo formato).
3. Rode `python render.py --sheet`, abra as imagens de `out/` e corrija texto cortado, excesso de texto ou contraste ruim.
4. Rode `python tools/check.py` até zerar os erros.
5. Atualize a coluna `status` do `CALENDARIO.csv`. **Não faça `git push` sem o Felipe pedir.**

## Regras de conteúdo

- Útil de verdade: cada post ensina algo aplicável no mesmo dia. Prompts completos vão **na legenda** (imagem não se copia).
- **Casos reais** só com fonte confirmada na hora (busca na web). Nunca invente número, empresa ou estudo.
- **Atualidade (decisão do Felipe, 24/11/2026):** estudos, dados e casos novos devem ser de **2026**, com **previsões e projeções para 2027** quando houver fonte. Fonte mais antiga só como contexto, e dita com a data (o caso Letrus de 2019 foi a exceção aprovada). Em toda legenda, cite ano e fonte.
- Nada de promessa de ganho ("fature X", "renda garantida").
- Oferta do ebook: no máximo 1 em cada 5 posts, no último slide ou em um "P.S." na legenda. Sem preço em imagem (preço muda). Preço de promoção só na legenda, e só se o Felipe confirmar que ainda vale.
- **Promoções (decisão do Felipe, 24/11/2026):** posts de novembro podem manter o desconto da Black Friday. Em dezembro NÃO falar do desconto da Black Friday: a oferta de dezembro será uma **promoção de Natal com combo de 3 ebooks por um valor a definir**. Só mencionar o combo depois que o Felipe informar nome dos 3 ebooks, valor e prazo.
- Lembrar, em posts de estudo, que a IA pode errar e os fatos importantes precisam de conferência.
- Conteúdo com rosto/cena realista gerado por IA: `"ai_generated": true`.

## Regras visuais (60/30/10)

- Fundo azul-noite (60%), off-white em textos e cartões (30%), âmbar `#F5A623` (10%) em 1 a 2 destaques por slide. Não crie outras cores.
- Tipos de slide disponíveis em `render.py`: `cover`, `compare`, `step`, `prompt`, `list`, `cta`, `quote` (imagem única), `reelcover`.
- Destaque âmbar com `*palavra*`; campos preenchíveis do prompt com `[colchetes]`.
- Carrossel: 6 a 8 slides (máximo 10). Slide 1 é a capa com gancho; último é o `cta`.
- Imagens: 1080x1350 JPEG (feed) e 1080x1920 (capa de reel). A API do Instagram só aceita JPEG.

## Estrutura do post.json

`id` (= nome da pasta), `date`, `time` (padrão 19:00, horário de Brasília), `format` (`carousel`, `image` ou `reel`), `pillar`, `slides`, `caption`, `ai_generated`. Reels também têm `video` (arquivo `reel.mp4` que o Felipe grava), `cover` e `script` (roteiro).

## Segurança

- Nunca peça, grave ou imprima tokens. Segredos ficam só nos Secrets do GitHub.
- Não publique de verdade pelo `publisher/publish.py` sem o Felipe pedir; use `--dry-run` para testar.

## Foto fixa do Felipe

- Sempre que um post usar uma foto fixa do Felipe, use **`brand/felipe-original.jpg`** (foto oficial, 1080x1080, escolhida por ele). O recorte circular do avatar `brand/felipe.jpg` é gerado a partir dela.
- Não troque por outra foto sem o Felipe pedir.

## Fluxo com subagentes (`.claude/agents/`)

Para "produza a semana de DD/MM", atue como orquestrador:
1. `pesquisador` para os posts de caso ou com dados (briefing em `pesquisa/`).
2. `produtor` para criar e renderizar os posts, um por vez ou em paralelo.
3. `revisor` em todos os posts. Só dê a semana por pronta quando ele aprovar; devolva ao produtor o que ele pedir para corrigir.
4. Resuma ao Felipe o que ficou pronto e o que depende dele (gravar reel, aprovar caso). Sem `git push` sem pedido.

## Resposta automática por DM (comentário com palavra-chave)

- O Worker da Cloudflare (`worker/worker.js`) responde por DM com o link a quem comenta uma palavra-chave. **Só posts com o campo `dm` no `post.json` respondem** (isso evita mandar oferta em post que não é de oferta). Esses posts contam na regra de no máximo 1 oferta a cada 5 posts.
- Formato: `"dm": {"link": "https://...", "name": "Nome do material", "keywords": ["guia","quero"]}` (`message` é opcional e aceita `{link}`).
- Em post com `dm`, a legenda deve dizer a palavra: "Comente GUIA que eu te envio o link por mensagem."
- Depois de criar ou mudar um `dm`, rode `python tools/build_dm.py` (gera `dm.json`) e `node tools/worker_test.mjs`. O `check.py` falha se o `dm.json` estiver desatualizado.
- Nunca grave token, `APP_SECRET`, `VERIFY_TOKEN` ou `ADMIN_KEY` em arquivo. Eles ficam nos Secrets da Cloudflare.
