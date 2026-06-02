@echo off
setlocal

cd /d "%~dp0"

echo.
echo CineLocal - atualizar estilos
echo =============================

where npm >nul 2>nul
if errorlevel 1 (
    echo ERRO: npm nao encontrado.
    echo Instale Node.js LTS para Windows.
    pause
    exit /b 1
)

if not exist "node_modules\" (
    echo node_modules nao encontrado. Instalando dependencias npm...
    call npm install
    if errorlevel 1 (
        echo ERRO: falha ao instalar dependencias npm.
        pause
        exit /b 1
    )
)

echo Compilando Tailwind CSS...
call npm run build:css
if errorlevel 1 (
    echo ERRO: falha ao compilar estilos.
    pause
    exit /b 1
)

echo Estilos atualizados em static\css\app.css.
pause
endlocal
