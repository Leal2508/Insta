#!/usr/bin/env python3
"""Renova o token de longa duração do Instagram (vale 60 dias) e, se possível, atualiza o segredo do GitHub.

Precisa de:
  IG_ACCESS_TOKEN   token atual (ainda válido e com mais de 24 horas)
Opcional (para gravar o novo token no GitHub automaticamente):
  GH_TOKEN          token pessoal do GitHub com permissão de escrever "Secrets" no repositório
  GITHUB_REPOSITORY dono/repositório (já definido dentro do GitHub Actions)

O token nunca é impresso no log.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


def main():
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token:
        sys.exit("IG_ACCESS_TOKEN não definido.")
    qs = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": token})
    try:
        with urllib.request.urlopen(f"https://graph.instagram.com/refresh_access_token?{qs}", timeout=60) as r:
            data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        sys.exit(f"Falha ao renovar (HTTP {e.code}): {e.read().decode(errors='replace')[:300]}")
    new = data["access_token"]
    days = int(data.get("expires_in", 0)) // 86400
    print(f"Token renovado. Validade: cerca de {days} dias.")

    repo = os.environ.get("GITHUB_REPOSITORY")
    if os.environ.get("GH_TOKEN") and repo:
        subprocess.run(["gh", "secret", "set", "IG_ACCESS_TOKEN", "--repo", repo], input=new.encode(), check=True)
        print("Segredo IG_ACCESS_TOKEN atualizado no GitHub.")
    else:
        print("GH_TOKEN não definido: atualize o segredo IG_ACCESS_TOKEN manualmente antes de ele vencer.")


if __name__ == "__main__":
    main()
