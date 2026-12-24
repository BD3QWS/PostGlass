[CmdletBinding()]
param(
    [string]$Makensis = 'makensis.exe',
    [string]$CMake = 'cmake.exe',
    [string]$X86,
    [string]$X64,
    [string]$Arm64,
    [switch]$ModernPreview
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    $versionMatch = Select-String -LiteralPath 'CMakeLists.txt' -Pattern 'project\(PostalLabelStudio VERSION ([0-9]+\.[0-9]+\.[0-9]+) ' | Select-Object -First 1
    if (!$versionMatch) { throw 'PostGlass project version is missing.' }
    $version = $versionMatch.Matches[0].Groups[1].Value

    function Build-Payload([string]$Preset, [string]$Provided) {
        if ($Provided) { return (Resolve-Path -LiteralPath $Provided).Path }
        & $CMake --preset $Preset | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Configure failed for $Preset. Check the required Visual Studio toolset." }
        & $CMake --build --preset $Preset | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Build failed for $Preset." }
        return (Resolve-Path -LiteralPath "out/build/$Preset/Release/PostalLabelStudio.exe").Path
    }

    # Build the XP payload first so a missing XP toolset cannot be mistaken for a universal package.
    if (!$ModernPreview) { $X86 = Build-Payload 'xp-x86' $X86 }
    $X64 = Build-Payload 'win-x64' $X64
    $Arm64 = Build-Payload 'win-arm64' $Arm64
    & (Join-Path $PSScriptRoot 'package.ps1') -Version $version -Makensis $Makensis -X86 $X86 -X64 $X64 -Arm64 $Arm64 -ModernPreview:$ModernPreview
}
finally { Pop-Location }
