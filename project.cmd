@echo off
setlocal
set "ROOT=%~dp0"
set "TASK=%~1"

if "%TASK%"=="" goto help
if not "%~2"=="" (
  echo Error: only one task argument is supported.
  exit /b 2
)

if /i "%TASK%"=="--help" goto help
if /i "%TASK%"=="-h" goto help
if /i "%TASK%"=="--install" goto install
if /i "%TASK%"=="--dev" goto dev
if /i "%TASK%"=="--backend-dev" goto backend_dev
if /i "%TASK%"=="--frontend-dev" goto frontend_dev
if /i "%TASK%"=="--test" goto test
if /i "%TASK%"=="--lint" goto lint
if /i "%TASK%"=="--format" goto format
if /i "%TASK%"=="--format-check" goto format_check
if /i "%TASK%"=="--check" goto check
if /i "%TASK%"=="--build" goto build

echo Error: unknown task "%TASK%".
echo Run project.cmd --help to see available tasks.
exit /b 2

:install
pushd "%ROOT%backend"
uv sync
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm ci
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:dev
echo Start the backend and frontend in two separate terminals:
echo   project.cmd --backend-dev
echo   project.cmd --frontend-dev
exit /b 0

:backend_dev
pushd "%ROOT%backend"
uv run --env-file ../.env uvicorn app.main:app --reload --app-dir src
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:frontend_dev
pushd "%ROOT%frontend"
call npm run dev
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:test
pushd "%ROOT%backend"
uv run pytest
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm test -- --run
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:lint
pushd "%ROOT%backend"
uv run ruff check .
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm run lint
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:format
pushd "%ROOT%backend"
uv run ruff format .
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm run format
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:format_check
pushd "%ROOT%backend"
uv run ruff format --check .
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm run format:check
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:check
pushd "%ROOT%backend"
uv run ruff check . && uv run ruff format --check . && uv run pytest
if errorlevel 1 (popd & exit /b 1)
popd
pushd "%ROOT%frontend"
call npm run lint && npm run format:check && npm run typecheck && npm test -- --run
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:build
pushd "%ROOT%frontend"
call npm run build
set "RESULT=%ERRORLEVEL%"
popd
exit /b %RESULT%

:help
echo Usage: project.cmd ^<task^>
echo.
echo Tasks:
echo   --install        Install backend and frontend dependencies
echo   --dev            Show the commands to start both development servers
echo   --backend-dev    Start the FastAPI development server
echo   --frontend-dev   Start the Vite development server
echo   --test           Run backend and frontend tests
echo   --lint           Run backend and frontend linters
echo   --format         Format backend and frontend code
echo   --format-check   Check formatting without changing files
echo   --check          Run lint, format checks, type checks, and tests
echo   --build          Build the frontend for production
echo   --help           Show this help
exit /b 0
