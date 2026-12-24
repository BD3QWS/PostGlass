[CmdletBinding()]
param(
    [ValidateSet('xp-x86', 'win-x64', 'win-arm64')]
    [string]$Preset = 'win-x64'
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    & cmake --preset $Preset
    if ($LASTEXITCODE -ne 0) { throw "CMake configure failed for $Preset ($LASTEXITCODE)." }

    & cmake --build --preset $Preset
    if ($LASTEXITCODE -ne 0) { throw "CMake build failed for $Preset ($LASTEXITCODE)." }

    $exe = Join-Path $PWD "out\build\$Preset\Release\PostalLabelStudio.exe"
    Get-Item -LiteralPath $exe | Select-Object -ExpandProperty FullName
}
finally {
    Pop-Location
}
