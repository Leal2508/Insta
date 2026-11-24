#!/usr/bin/env python3
"""Testa o token: consulta o nome de usuário da conta. NÃO publica nada e não imprime o token."""
import json, os, sys, urllib.error, urllib.parse, urllib.request

base = os.environ.get("IG_API_BASE") or "https://graph.instagram.com/v25.0"
uid = os.environ.get("IG_USER_ID") or "me"
token = os.environ.get("IG_ACCESS_TOKEN")
if not token:
    sys.exit("IG_ACCESS_TOKEN não definido.")
qs = urllib.parse.urlencode({"fields": "username,account_type,media_count", "access_token": token})
try:
    with urllib.request.urlopen(f"{base}/{uid}?{qs}", timeout=30) as r:
        print("OK:", json.loads(r.read().decode()))
except urllib.error.HTTPError as e:
    try:
        err = json.loads(e.read().decode()).get("error", {})
        sys.exit(f"FALHOU: {err.get('message')} (code {err.get('code')}, subcode {err.get('error_subcode')})")
    except Exception:
        sys.exit(f"FALHOU: HTTP {e.code}")
