# Python版 → Rust版の順に、子スクリプトを呼ぶだけ。どちらかが非0ならそこで止めて非0で終わる。
$ErrorActionPreference = "Stop"
foreach ($Name in @("build_python.ps1", "build_rust.ps1")) {
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot $Name)
    if ($LASTEXITCODE -ne 0) {
        Write-Host "BUILD ALL FAILED at $Name (exit code $LASTEXITCODE)"
        exit 1
    }
}
Write-Host "BUILD ALL OK"
exit 0
