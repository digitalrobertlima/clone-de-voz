# Baixa o uv, que instala o Python e as bibliotecas somente nesta pasta. Roda uma vez; depois não faz nada.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$versao = "0.11.32"
$soma = "acfde570451cfdb8689fa159a138ee805ba4e241c466432750302c86254b0984"
$pasta = Join-Path $PSScriptRoot "ferramentas"
$marca = Join-Path $pasta "uv-$versao.txt"
if (Test-Path $marca) { exit 0 }
try {
    Write-Host "Primeira vez: baixando o instalador (uns 25 MB)..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    New-Item -ItemType Directory -Force $pasta | Out-Null
    $zip = Join-Path $pasta "uv.zip"
    Invoke-WebRequest -UseBasicParsing "https://github.com/astral-sh/uv/releases/download/$versao/uv-x86_64-pc-windows-msvc.zip" -OutFile $zip
    if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $soma) {
        Remove-Item $zip
        throw "o arquivo chegou diferente do esperado e foi apagado"
    }
    Expand-Archive -Force $zip $pasta
    Remove-Item $zip
    Set-Content $marca "ok"
} catch {
    Write-Host "Nao consegui preparar: $_"
    Write-Host "Confira a internet e abra de novo."
    exit 1
}
