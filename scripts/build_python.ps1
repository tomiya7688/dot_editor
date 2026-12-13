# Python版のビルド: .venv作成・pip信頼検査・依存導入（足りない時だけ）・Windows配布物の作成。Rustには触れない。
# 成否は終了コードで返す（0=成功）。build_python.bat から呼ばれる。
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$Step = "start"

# {
#   責務: [Invoke-Step: 段階名を記録して処理を実行する]
#   処理: [1: 失敗時に表示する段階名を更新, 2: ブロックを実行, 3: 終了コードが非0なら例外]
#   引数: [Name: 段階名, Action: 実行するスクリプトブロック]
#   戻り値: []
# }
function Invoke-Step {
    param([string]$Name, [scriptblock]$Action)
    $script:Step = $Name
    Write-Host "== $Name =="
    $global:LASTEXITCODE = 0
    & $Action
    if ($LASTEXITCODE -ne 0) { throw "exit code $LASTEXITCODE" }
}

# {
#   責務: [Get-ExitCode: ネイティブコマンドを実行し、出力を表示して終了コードを返す]
#   処理: [1: stderrで例外化しないようContinueにする, 2: 出力を表示, 3: 終了コードを返す]
#   引数: [Exe: 実行ファイル, Arguments: 引数の配列]
#   戻り値: [終了コード（整数）]
# }
function Get-ExitCode {
    param([string]$Exe, [string[]]$Arguments)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @Arguments 2>&1 | ForEach-Object { Write-Host $_ }
        return [int]$LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
}

Push-Location $Root
try {
    Invoke-Step "venv" {
        if (Test-Path -LiteralPath $Python) {
            Write-Host "[skip] .venv already exists."
        } else {
            Write-Host "[run] creating .venv"
            $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
            if ($PyLauncher) {
                & $PyLauncher.Source -3 -m venv $Venv
            } else {
                $BasePython = Get-Command python -ErrorAction SilentlyContinue
                if (-not $BasePython) { throw "Python 3.10 or later is required." }
                & $BasePython.Source -m venv $Venv
            }
        }
        if ($LASTEXITCODE -ne 0) { throw "Failed to create the virtual environment." }
        & $Python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
        if ($LASTEXITCODE -ne 0) { throw "Python 3.10 or later is required." }
    }
    Invoke-Step "python trust" {
        # pipの信頼ストアは依存取得より先に確認する（setup_environment.ps1と同じ順序）。
        $TrustScript = Join-Path $PSScriptRoot "python_trust.py"
        if ((Get-ExitCode $Python @($TrustScript, "--check")) -eq 0) {
            Write-Host "[skip] Python trust already verified."
        } else {
            Write-Host "[run] bootstrapping Python trust"
            if ((Get-ExitCode $Python @($TrustScript)) -ne 0) { throw "Failed to bootstrap Python trust." }
        }
    }
    Invoke-Step "dependencies" {
        if ((Get-ExitCode $Python @((Join-Path $PSScriptRoot "check_dependencies.py"))) -eq 0) {
            Write-Host "[skip] dependencies already satisfied."
        } else {
            Write-Host "[run] installing dependencies"
            & $Python -m pip install -e $Root -r (Join-Path $Root "requirements.txt") -r (Join-Path $Root "requirements-build.txt")
            if ($LASTEXITCODE -ne 0) { throw "Failed to install dependencies." }
        }
        # 導入後も、依存解決が信頼パッケージを置換していないことを確かめる。
        if ((Get-ExitCode $Python @((Join-Path $PSScriptRoot "python_trust.py"), "--check")) -ne 0) { throw "Python trust verification failed." }
    }
    Invoke-Step "python build" {
        # 同じプロセスで実行する（失敗はbuild_windows.ps1のthrowとしてここで捕捉される）。
        & (Join-Path $PSScriptRoot "build_windows.ps1") -SkipInstall
    }
} catch {
    Write-Host "PYTHON BUILD FAILED at step '$Step': $($_.Exception.Message)"
    exit 1
} finally {
    Pop-Location
}
Write-Host "PYTHON BUILD OK: dist/windows, dist/HyperDotEditor-windows-x64.zip"
exit 0
