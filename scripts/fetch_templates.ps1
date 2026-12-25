[CmdletBinding()]
param(
    [string]$Tag = '',
    [string]$Repo = 'BD3QWS/PostGlass'
)

$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$version = (Get-Content -LiteralPath (Join-Path $root 'VERSION') -TotalCount 1).Trim()
if ([string]::IsNullOrWhiteSpace($Tag)) {
    $Tag = "v$version"
}
$zipName = "PostGlass-Templates-$version.zip"
$url = "https://github.com/$Repo/releases/download/$Tag/$zipName"
$tmpZip = Join-Path $env:TEMP ("$zipName-" + [Guid]::NewGuid().ToString('N') + '.zip')

try {
    Write-Host "Downloading $url ..."
    Invoke-WebRequest -Uri $url -OutFile $tmpZip -UseBasicParsing
    Write-Host "Extracting into $root ..."
    Expand-Archive -LiteralPath $tmpZip -DestinationPath $root -Force
    $probe = Join-Path $root 'atlas\018.cpform'
    if (-not (Test-Path -LiteralPath $probe)) {
        throw "Verification failed: $probe not found after extraction."
    }
    $count = (Get-ChildItem -LiteralPath (Join-Path $root 'atlas') -Filter '*.cpform').Count +
             (Get-ChildItem -LiteralPath (Join-Path $root 'templates') -Filter '*.cpform' -Recurse).Count
    Write-Host "Done: restored $count .cpform templates."
}
finally {
    if (Test-Path -LiteralPath $tmpZip) {
        Remove-Item -LiteralPath $tmpZip -Force -ErrorAction SilentlyContinue
    }
}
