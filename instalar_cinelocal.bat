@echo off
setlocal

cd /d "%~dp0"

echo.
echo Sínema - instalar
echo ====================

where py >nul 2>nul
if errorlevel 1 (
    echo ERRO: Python Launcher "py" nao encontrado.
    echo Instale Python 3.14 para Windows e marque a opcao "py launcher".
    pause
    exit /b 1
)

py -3.14 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 14) else 1)" >nul 2>nul
if errorlevel 1 (
    echo ERRO: Python 3.14 nao encontrado.
    echo Instale Python 3.14 e tente novamente.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual .venv...
    py -3.14 -m venv .venv
    if errorlevel 1 (
        echo ERRO: falha ao criar .venv.
        pause
        exit /b 1
    )
) else (
    echo Ambiente .venv ja existe.
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo ERRO: nao foi possivel ativar .venv.
    pause
    exit /b 1
)

echo Atualizando pip...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo ERRO: falha ao atualizar pip.
    pause
    exit /b 1
)

echo Instalando dependencias Python...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo ERRO: falha ao instalar dependencias Python.
    pause
    exit /b 1
)

where npm >nul 2>nul
if errorlevel 1 (
    echo ERRO: npm nao encontrado.
    echo Instale Node.js LTS para Windows e execute este script novamente.
    pause
    exit /b 1
)

echo Instalando dependencias npm...
call npm install
if errorlevel 1 (
    echo ERRO: falha ao instalar dependencias npm.
    pause
    exit /b 1
)

echo Compilando Tailwind CSS...
call npm run build:css
if errorlevel 1 (
    echo ERRO: falha ao compilar estilos.
    pause
    exit /b 1
)

if not exist ".env" (
    echo Criando .env a partir de .env.example...
    copy ".env.example" ".env" >nul
    python -c "from pathlib import Path; from django.core.management.utils import get_random_secret_key; p=Path('.env'); s=p.read_text(encoding='utf-8'); s=s.replace('DJANGO_SECRET_KEY=change-me-for-local-development', 'DJANGO_SECRET_KEY=' + get_random_secret_key()).replace('DJANGO_SECRET_KEY=change-me-local-only', 'DJANGO_SECRET_KEY=' + get_random_secret_key()); p.write_text(s, encoding='utf-8')"
    if errorlevel 1 (
        echo AVISO: .env foi criado, mas a chave local nao pode ser gerada automaticamente.
    )
) else (
    echo Arquivo .env ja existe. Nenhuma alteracao aplicada.
)

set "DJANGO_SETTINGS_MODULE=config.settings.base"
set "DJANGO_DEBUG=False"
set "DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost"

echo Aplicando migracoes...
python manage.py migrate --noinput
if errorlevel 1 (
    echo ERRO: falha ao aplicar migracoes.
    pause
    exit /b 1
)

echo Coletando arquivos estaticos...
python manage.py collectstatic --noinput
if errorlevel 1 (
    echo ERRO: falha no collectstatic.
    pause
    exit /b 1
)

echo.
echo Instalacao concluida.
echo Para iniciar, execute iniciar_cinelocal.bat.
echo TMDB_API_TOKEN e opcional. O Sínema funciona sem essa chave.
echo A aplicacao sera servida apenas em http://127.0.0.1:8000/.
echo.
pause
endlocal
