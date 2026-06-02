@echo off
setlocal

cd /d "%~dp0"

echo.
echo Sínema - iniciar
echo ====================

if not exist ".venv\Scripts\python.exe" (
    echo ERRO: ambiente virtual .venv nao encontrado.
    echo Execute instalar_cinelocal.bat antes de iniciar.
    pause
    exit /b 1
)

set "ENV_CREATED=0"
if not exist ".env" (
    echo AVISO: arquivo .env nao encontrado.
    echo Criando .env a partir de .env.example.
    copy ".env.example" ".env" >nul
    set "ENV_CREATED=1"
)

set "DJANGO_SETTINGS_MODULE=config.settings.base"
set "DJANGO_DEBUG=False"
set "DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost"

call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo ERRO: nao foi possivel ativar .venv.
    pause
    exit /b 1
)

if "%ENV_CREATED%"=="1" (
    python -c "from pathlib import Path; from django.core.management.utils import get_random_secret_key; p=Path('.env'); s=p.read_text(encoding='utf-8'); s=s.replace('DJANGO_SECRET_KEY=change-me-for-local-development', 'DJANGO_SECRET_KEY=' + get_random_secret_key()).replace('DJANGO_SECRET_KEY=change-me-local-only', 'DJANGO_SECRET_KEY=' + get_random_secret_key()); p.write_text(s, encoding='utf-8')"
)

echo Aplicando migracoes pendentes...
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
echo Abrindo Sínema em http://127.0.0.1:8000/
echo O servidor ficara disponivel apenas neste computador.
echo Para parar, feche esta janela ou pressione CTRL+C.
echo.

start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8000/'"
python -m waitress --listen=127.0.0.1:8000 config.wsgi:application

endlocal
