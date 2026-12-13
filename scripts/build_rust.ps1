# Rust版のビルド: cargoを探し、cargo buildして、成果物をdist/rustへ集める。Pythonの.venvや依存導入には触れない。
# cargoが無い場合は導入せず案内を出して非0で終わる。成否は終了コードで返す（0=成功）。
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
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
#   責務: [Find-Cargo: cargoの場所を探す]
#   処理: [PATH、無ければ %USERPROFILE%\.cargo\bin を調べる]
#   引数: []
#   戻り値: [cargo.exeのパス。無ければ$null]
# }
function Find-Cargo {
    $Found = Get-Command cargo -ErrorAction SilentlyContinue
    if ($Found) { return $Found.Source }
    $Candidate = Join-Path $env:USERPROFILE ".cargo\bin\cargo.exe"
    if (Test-Path -LiteralPath $Candidate) { return $Candidate }
    return $null
}

Push-Location $Root
try {
    $Cargo = $null
    Invoke-Step "find cargo" {
        $script:Cargo = Find-Cargo
        if (-not $script:Cargo) {
            Write-Host "cargo (Rust) was not found. Install it yourself, then run this again:"
            Write-Host "  1. Open https://rustup.rs and download rustup-init.exe"
            Write-Host "  2. Run: rustup-init.exe -y   (installs the stable toolchain to %USERPROFILE%\.cargo)"
            Write-Host "  3. Open a new terminal so PATH is refreshed"
            throw "cargo not found (not installed automatically)"
        }
        Write-Host "cargo: $script:Cargo"
    }
    Invoke-Step "cargo build" {
        & $script:Cargo build --release --locked --manifest-path (Join-Path $Root "rust\Cargo.toml") -p hyper-dot-cli
    }
    Invoke-Step "package" {
        # package_rust_cli.pyは標準ライブラリだけで動くため、PATH上のPythonを使う（.venv不要）。
        $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
        $Base = Get-Command python -ErrorAction SilentlyContinue
        if ($PyLauncher) { $PyExe = $PyLauncher.Source; $PyPre = @("-3") }
        elseif ($Base) { $PyExe = $Base.Source; $PyPre = @() }
        else { throw "Python 3 is required to package the Rust CLI." }
        $BuildDir = Join-Path $Root "rust\target\release"
        $Out = Join-Path $Root "dist\rust\package"
        # 前回の梱包出力は自分の生成物なので消して作り直す。
        if (Test-Path -LiteralPath $Out) { Remove-Item -LiteralPath $Out -Recurse -Force }
        & $PyExe @PyPre (Join-Path $PSScriptRoot "package_rust_cli.py") --target x86_64-pc-windows-msvc --build-dir $BuildDir --out $Out
        if ($LASTEXITCODE -ne 0) { throw "package check failed" }
        foreach ($Name in @("pixel-cli.exe", "cli-anything-dot-editor.exe")) {
            Copy-Item -LiteralPath (Join-Path $BuildDir $Name) -Destination (Join-Path $Root "dist\rust") -Force
        }
    }
} catch {
    Write-Host "RUST BUILD FAILED at step '$Step': $($_.Exception.Message)"
    exit 1
} finally {
    Pop-Location
}
Write-Host "RUST BUILD OK: dist/rust/pixel-cli.exe, dist/rust/cli-anything-dot-editor.exe"
exit 0
