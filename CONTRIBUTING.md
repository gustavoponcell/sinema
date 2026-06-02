# Contribuindo

## Ambiente

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install
copy .env.example .env
python manage.py migrate
npm run build
```

## Validação

Antes de enviar alterações:

```powershell
python manage.py check
python manage.py makemigrations --check
pytest
ruff check .
npm run build
```

## Regras

- Não commit `.env`, banco SQLite local, logs, caches, `.venv`, `node_modules` ou `staticfiles`.
- Não commit tokens, keys, cookies ou secrets.
- Não implemente download, proxy, scraping, extração de streams ou bypass de providers.
- Toda integração externa deve ficar isolada em serviços/providers e ter testes.
- Views e templates não devem montar URLs externas manualmente.
- Prefira commits pequenos e descritivos.
