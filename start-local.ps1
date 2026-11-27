<#
.SYNOPSIS
    Arranca el escenario completo de ESMS Modern en local (Backend FastAPI + Base de Datos SQLite + Frontend Vite) con un solo clic.
    Verifica automaticamente Python, crea el entorno virtual (.venv) si no existe, comprueba todas las librerias de Python necesarias e instala cualquier dependencia que falte sin requerir herramientas externas.
#>
param(
    [int]$ApiPort = 8000,
    [int]$WebPort = 5173,
    [switch]$NoBrowser,
    [switch]$SeedDemo,
    [switch]$ForceRestart
)

$ErrorActionPreference = "Stop"
$RepoRoot = $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
}
if ([string]::IsNullOrWhiteSpace($RepoRoot)) {
    $RepoRoot = (Get-Location).Path
}
Set-Location $RepoRoot

Write-Host "============================================================" -ForegroundColor Green
Write-Host "   ESMS MODERN - LANZADOR LOCAL 1-CLICK (API + WEB + DB)    " -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Green

# 1. Configurar variables de entorno para desarrollo local con SQLite
$DbPath = ($RepoRoot -replace "\\", "/") + "/esms_dev.db"
if (-not $env:APP_ENV) {
    $env:APP_ENV = "development"
}
if (-not $env:DATABASE_URL) {
    $env:DATABASE_URL = "sqlite+aiosqlite:///$DbPath"
}
if (-not $env:CORS_ORIGINS) {
    $env:CORS_ORIGINS = "http://localhost:$WebPort,http://127.0.0.1:$WebPort"
}

Write-Host "[1/5] Entorno configurado:" -ForegroundColor Yellow
Write-Host "      APP_ENV      = $($env:APP_ENV)"
Write-Host "      DATABASE_URL = $($env:DATABASE_URL)"

# Funcion auxiliar para localizar un interprete de Python 3.11+ instalado en el sistema
function Find-SystemPython {
    $candidates = @(
        @{ Exe = "python"; Args = @() },
        @{ Exe = "py"; Args = @("-3") },
        @{ Exe = "python3"; Args = @() }
    )
    foreach ($cand in $candidates) {
        $cmd = Get-Command $cand.Exe -ErrorAction SilentlyContinue
        if ($null -eq $cmd) { continue }
        try {
            $verOut = & $cand.Exe @($cand.Args + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")) 2>$null
            if ($LASTEXITCODE -eq 0 -and $verOut -match "^(\d+)\.(\d+)$") {
                $maj = [int]$Matches[1]
                $min = [int]$Matches[2]
                if ($maj -gt 3 -or ($maj -eq 3 -and $min -ge 11)) {
                    return $cand
                }
            }
        } catch {
            continue
        }
    }
    return $null
}

# 2. Verificar entorno virtual Python (.venv) y todas las librerias necesarias
$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$HasUv = $null -ne (Get-Command uv -ErrorAction SilentlyContinue)

if (-not (Test-Path $VenvPython)) {
    Write-Host "[2/5] No se encontro entorno virtual (.venv). Creando entorno Python..." -ForegroundColor Yellow
    $sysPy = Find-SystemPython
    if ($null -ne $sysPy) {
        Write-Host "      Usando Python del sistema ($($sysPy.Exe)) para crear .venv..." -ForegroundColor Cyan
        & $sysPy.Exe @($sysPy.Args + @("-m", "venv", $VenvDir))
    } elseif ($HasUv) {
        Write-Host "      Creando entorno virtual con uv..." -ForegroundColor Cyan
        & uv venv $VenvDir
    } else {
        throw "No se encontro Python 3.11 o superior instalado en el sistema. Instala Python desde https://www.python.org/downloads/ (marcando 'Add Python to PATH') y vuelve a ejecutar este script."
    }

    if (-not (Test-Path $VenvPython)) {
        throw "No se pudo crear el entorno virtual en $VenvPython."
    }
}

Write-Host "[2/5] Comprobando librerias de Python requeridas..." -ForegroundColor Yellow

# Script Python que verifica cada libreria externa y los paquetes locales del proyecto
$CheckPythonDepsScript = @'
import importlib
import sys

REQUIRED_PACKAGES = [
    ("fastapi", "fastapi>=0.115"),
    ("uvicorn", "uvicorn[standard]>=0.32"),
    ("pydantic", "pydantic>=2.9"),
    ("pydantic_settings", "pydantic-settings>=2.6"),
    ("sqlalchemy", "sqlalchemy[asyncio]>=2.0.36"),
    ("aiosqlite", "aiosqlite>=0.20"),
    ("alembic", "alembic>=1.14"),
    ("asyncpg", "asyncpg>=0.30"),
    ("psycopg", "psycopg[binary]>=3.2"),
    ("redis", "redis>=5.2"),
    ("arq", "arq>=0.26.1"),
    ("jwt", "pyjwt>=2.9"),
    ("pwdlib", "pwdlib[argon2]>=0.2.1"),
    ("argon2", "pwdlib[argon2]>=0.2.1"),
    ("multipart", "python-multipart>=0.0.17"),
    ("httpx", "httpx>=0.28"),
]

LOCAL_PACKAGES = [
    ("esms_engine", "packages/esms_engine"),
    ("esms_importers", "packages/esms_importers"),
    ("esms_api", "apps/api"),
    ("esms_worker", "apps/worker"),
]

missing_pip = []
for mod_name, pip_spec in REQUIRED_PACKAGES:
    try:
        importlib.import_module(mod_name)
    except Exception:
        if pip_spec not in missing_pip:
            missing_pip.append(pip_spec)

missing_local = []
for mod_name, rel_path in LOCAL_PACKAGES:
    try:
        importlib.import_module(mod_name)
    except Exception:
        missing_local.append(rel_path)

if not missing_pip and not missing_local:
    print("ALL_OK")
    sys.exit(0)

if missing_pip:
    print("MISSING_PIP:" + "|".join(missing_pip))
if missing_local:
    print("MISSING_LOCAL:" + "|".join(missing_local))
sys.exit(2)
'@

$checkOutput = $CheckPythonDepsScript | & $VenvPython -
$checkExit = $LASTEXITCODE

if ($checkExit -ne 0) {
    $missingPipSpecs = @()
    $missingLocalPaths = @()
    foreach ($line in @($checkOutput)) {
        if ($line -like "MISSING_PIP:*") {
            $missingPipSpecs = ($line.Substring(12)) -split "\|" | Where-Object { $_ -ne "" }
        }
        if ($line -like "MISSING_LOCAL:*") {
            $missingLocalPaths = ($line.Substring(14)) -split "\|" | Where-Object { $_ -ne "" }
        }
    }

    if ($missingPipSpecs.Count -gt 0) {
        Write-Host "      Faltan librerias de Python: $($missingPipSpecs -join ', ')" -ForegroundColor Cyan
    }
    if ($missingLocalPaths.Count -gt 0) {
        Write-Host "      Faltan paquetes locales del workspace: $($missingLocalPaths -join ', ')" -ForegroundColor Cyan
    }
    Write-Host "      Instalando automaticamente las dependencias que faltan..." -ForegroundColor Yellow

    # Asegurar que pip existe dentro de .venv
    & $VenvPython -m pip --version >$null 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "      Habilitando pip en el entorno virtual (ensurepip)..." -ForegroundColor Cyan
        & $VenvPython -m ensurepip --upgrade
    }

    if ($missingPipSpecs.Count -gt 0) {
        & $VenvPython -m pip install --upgrade pip --quiet
        & $VenvPython -m pip install @missingPipSpecs
        if ($LASTEXITCODE -ne 0) {
            throw "Error instalando las librerias de Python con pip."
        }
    }

    if ($missingLocalPaths.Count -gt 0) {
        $editableArgs = @("install", "--no-build-isolation")
        foreach ($rel in @("packages/esms_engine", "packages/esms_importers", "apps/api", "apps/worker")) {
            $fullPkgPath = Join-Path $RepoRoot ($rel -replace "/", "\")
            $editableArgs += @("-e", $fullPkgPath)
        }
        & $VenvPython -m pip @editableArgs
        if ($LASTEXITCODE -ne 0) {
            # Fallback sin --no-build-isolation por si hatchling no estaba en cache
            $editableFallback = @("install")
            foreach ($rel in @("packages/esms_engine", "packages/esms_importers", "apps/api", "apps/worker")) {
                $fullPkgPath = Join-Path $RepoRoot ($rel -replace "/", "\")
                $editableFallback += @("-e", $fullPkgPath)
            }
            & $VenvPython -m pip @editableFallback
            if ($LASTEXITCODE -ne 0) {
                throw "Error registrando los paquetes locales del proyecto en Python."
            }
        }
    }

    # Re-comprobar que todas las librerias han quedado instaladas correctamente
    $recheckOutput = $CheckPythonDepsScript | & $VenvPython -
    if ($LASTEXITCODE -ne 0) {
        throw "Tras la instalacion automatica siguen faltando dependencias de Python: $($recheckOutput -join '; ')"
    }
    Write-Host "      Todas las librerias de Python se han instalado correctamente." -ForegroundColor Green
} else {
    Write-Host "      Todas las librerias de Python estan instaladas y listas." -ForegroundColor Green
}

# 3. Verificar dependencias Frontend (apps/web/node_modules)
$WebDir = Join-Path $RepoRoot "apps\web"
$NodeModules = Join-Path $WebDir "node_modules"
if (-not (Test-Path $NodeModules)) {
    Write-Host "[3/5] Instalando dependencias de frontend (npm install)..." -ForegroundColor Yellow
    & npm.cmd --prefix $WebDir install
} else {
    Write-Host "[3/5] Dependencias de frontend listas." -ForegroundColor Green
}

function Test-ApiHealth {
    param([int]$Port)
    try {
        $res = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -Method Get -TimeoutSec 2
        return ($null -ne $res -and $res.status -eq "ok")
    } catch {
        return $false
    }
}

# Si ForceRestart esta activo, liberar puertos ocupados previamente
if ($ForceRestart) {
    foreach ($p in @($ApiPort, $WebPort)) {
        $conns = Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue
        if ($null -ne $conns) {
            foreach ($c in $conns) {
                if ($c.OwningProcess -gt 0) {
                    Write-Host "      Deteniendo proceso previo en puerto $p (PID $($c.OwningProcess))..." -ForegroundColor DarkYellow
                    Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
                }
            }
        }
    }
}

# 4. Arrancar Backend FastAPI (si no esta ya escuchando)
$ApiProc = $null
if (Test-ApiHealth -Port $ApiPort) {
    Write-Host "[4/5] Backend FastAPI ya esta activo en http://127.0.0.1:$ApiPort" -ForegroundColor Green
} else {
    Write-Host "[4/5] Iniciando Backend FastAPI en http://127.0.0.1:$ApiPort ..." -ForegroundColor Yellow
    $ApiSrc = Join-Path $RepoRoot "apps\api\src"
    $PkgDir = Join-Path $RepoRoot "packages"
    $ApiArgs = @(
        "-m", "uvicorn", "esms_api.main:app",
        "--host", "127.0.0.1",
        "--port", "$ApiPort",
        "--reload",
        "--reload-dir", "`"$ApiSrc`"",
        "--reload-dir", "`"$PkgDir`""
    )
    $ApiProc = Start-Process -FilePath $VenvPython -ArgumentList $ApiArgs -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

    $Ready = $false
    for ($i = 0; $i -lt 50; $i++) {
        if ($ApiProc.HasExited) {
            throw "El proceso de FastAPI termino prematuramente con codigo $($ApiProc.ExitCode)."
        }
        if (Test-ApiHealth -Port $ApiPort) {
            $Ready = $true
            break
        }
        Start-Sleep -Milliseconds 300
    }
    if (-not $Ready) {
        throw "Tiempo de espera agotado aguardando a http://127.0.0.1:$ApiPort/api/health"
    }
    Write-Host "      Backend FastAPI operativo (PID $($ApiProc.Id))." -ForegroundColor Green
}

# Opcional: cargar liga demo unicamente si se solicita explicitamente con -SeedDemo
if ($SeedDemo) {
    try {
        Write-Host "      Inicializando Liga Demo (-SeedDemo)..." -ForegroundColor Cyan
        $seedRes = Invoke-RestMethod -Uri "http://127.0.0.1:$ApiPort/api/leagues/demo-seed" -Method Post -TimeoutSec 10
        Write-Host "      Liga Demo creada ($($seedRes.slug))." -ForegroundColor Green
    } catch {
        Write-Host "      Aviso: no se pudo sembrar la liga demo: $($_.Exception.Message)" -ForegroundColor DarkYellow
    }
}

# 5. Arrancar Frontend Vite y abrir navegador
Write-Host ""
Write-Host "[5/5] Iniciando interfaz Web en http://localhost:$WebPort ..." -ForegroundColor Yellow
Write-Host "      - Panel Web:  http://localhost:$WebPort" -ForegroundColor Cyan
Write-Host "      - API Docs:   http://127.0.0.1:$ApiPort/docs" -ForegroundColor Cyan
Write-Host "      - 1er Uso:    Si no existe ningun Admin, la web abrira /setup-admin automaticamente" -ForegroundColor Cyan
Write-Host "      Pulsa Ctrl+C para detener todos los servicios." -ForegroundColor DarkGray
Write-Host ""

$ErrorActionPreference = "Continue"
try {
    if (-not $NoBrowser) {
        & npm.cmd --prefix $WebDir run dev -- --port $WebPort --open
    } else {
        & npm.cmd --prefix $WebDir run dev -- --port $WebPort
    }
} finally {
    if ($null -ne $ApiProc -and -not $ApiProc.HasExited) {
        Write-Host "`nDeteniendo Backend FastAPI (PID $($ApiProc.Id))..." -ForegroundColor Yellow
        cmd /c "taskkill /PID $($ApiProc.Id) /T /F >nul 2>&1"
    }
}
