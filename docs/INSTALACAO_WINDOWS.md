# Instalação no Windows

## Pré-requisitos

- Python 3.14.
- Git.
- Node.js/npm.
- Navegador moderno.

## Clone

```powershell
git clone https://github.com/gustavoponcell/sinema.git
cd sinema
```

## Ambiente Virtual

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear scripts:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Dependências

```powershell
pip install -r requirements.txt
npm install
```

## Configuração

```powershell
copy .env.example .env
```

Edite o `.env` apenas localmente. O TMDB é opcional.

## Banco e Estilos

```powershell
python manage.py migrate
npm run build
python manage.py collectstatic --noinput
```

## Rodar

```powershell
python manage.py runserver
```

Abra:

```text
http://127.0.0.1:8000/
```

## Scripts Windows

O projeto também inclui:

- `instalar_cinelocal.bat`
- `iniciar_cinelocal.bat`
- `atualizar_estilos.bat`

## Problemas Comuns

- Ambiente virtual não ativa: ajuste a política do PowerShell.
- `npm` não encontrado: instale Node.js e reabra o terminal.
- Sem capa ou sinopse: configure `TMDB_API_TOKEN` ou rode com placeholders.
- Providers não aparecem: rode `refresh_provider_availability`.
- Player externo não carrega: teste outro player, outro navegador ou revise bloqueadores.
- `database is locked`: feche processos duplicados e evite comandos pesados simultâneos.
