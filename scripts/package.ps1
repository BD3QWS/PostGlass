[CmdletBinding()]
param(
    [string]$Makensis = 'makensis.exe',
    [string]$Version = '',
    [string]$X86 = 'out/build/xp-x86/Release/PostGlass.exe',
    [string]$X64 = 'out/build/win-x64/Release/PostGlass.exe',
    [string]$Arm64 = 'out/build/win-arm64/Release/PostGlass.exe',
    [string]$SignCommand = '',
    [switch]$ModernPreview
)

$ErrorActionPreference = 'Stop'

function Get-Payload([string]$Path, [int]$Machine, [switch]$Xp) {
    $resolved = (Resolve-Path -LiteralPath $Path).Path
    $source = [IO.File]::OpenRead($resolved)
    $reader = [IO.BinaryReader]::new($source)
    try {
        if ($reader.ReadUInt16() -ne 0x5a4d) { throw "Invalid DOS header in $resolved" }
        $source.Position = 0x3c
        $pe = $reader.ReadUInt32()
        $source.Position = $pe
        if ($reader.ReadUInt32() -ne 0x4550 -or $reader.ReadUInt16() -ne $Machine) {
            throw "Unexpected PE architecture in $resolved"
        }
        $source.Position = $pe + 24 + 48
        $major = $reader.ReadUInt16()
        $minor = $reader.ReadUInt16()
        $source.Position = $pe + 24 + 68
        if ($reader.ReadUInt16() -ne 2) { throw "Expected a Windows GUI executable in $resolved" }
        if ($Xp -and ($major -ne 5 -or $minor -ne 1)) {
            throw "XP payload must declare the Windows 5.01 subsystem. Build the xp-x86 preset."
        }
    }
    finally { $reader.Dispose() }
    return $resolved
}

Push-Location -LiteralPath (Join-Path $PSScriptRoot '..')
try {
    if ([string]::IsNullOrWhiteSpace($Version)) {
        $Version = (Get-Content -LiteralPath 'VERSION' -TotalCount 1).Trim()
    }
    if ($Version -notmatch '^[0-9]{1,5}[.][0-9]{1,5}[.][0-9]{1,5}$') {
        throw 'Version must have three numeric components.'
    }
    $x64Path = Get-Payload $X64 0x8664
    $armPath = Get-Payload $Arm64 0xaa64
    $suffix = if ($ModernPreview) { '-ModernPreview' } else { '' }
    $folder = New-Item -Path 'out/installers' -ItemType Directory -Force
    $out = Join-Path $folder.FullName "PostGlass-$Version$suffix-Setup.exe"
    $defines = @("/DVERSION=$Version", "/DAPP_X64=$x64Path", "/DAPP_ARM64=$armPath", "/DSETUP_OUT=$out")
    if ($ModernPreview) {
        $defines += '/DMODERN_PREVIEW'
    } else {
        $x86Path = Get-Payload $X86 0x014c -Xp
        $defines += "/DAPP_X86=$x86Path"
    }
    $compiled = Join-Path $PWD 'out\compiled26'
    & python tools/build_catalog.py $compiled
    if ($LASTEXITCODE) { throw 'Catalog compilation failed' }
    $install = @('!macro InstallPostalTemplates','SetOutPath "$INSTDIR\atlas"')
    $uninstall = @('!macro UninstallPostalTemplates')
    $uninstall += 'Delete "$INSTDIR\atlas\atlas.pdf"'
    $install += 'SetOutPath "$INSTDIR\atlas\compiled"'
    foreach($file in 'catalog-index.json','catalog-art.dat','catalog-paths.dat'){
        $install += 'File "' + (Join-Path $compiled $file) + '"'
        $uninstall += 'Delete "$INSTDIR\atlas\compiled\' + $file + '"'
    }
    $uninstall += 'RMDir "$INSTDIR\atlas\compiled"'
    $uninstall += 'RMDir "$INSTDIR\atlas"'
    $list = Join-Path $env:TEMP ('PostGlass-templates-' + [Guid]::NewGuid().ToString('N') + '.nsh')
    try {
        [IO.File]::WriteAllLines($list, ($install + '!macroend' + $uninstall + 'RMDir "$INSTDIR\templates"' + '!macroend'), [Text.UTF8Encoding]::new($true))
        $defines += "/DTEMPLATE_PAYLOAD=$list"
        & $Makensis /V3 /WX /INPUTCHARSET UTF8 @defines 'installer/PostGlass.nsi'
    }
    finally { Remove-Item -LiteralPath $list -ErrorAction SilentlyContinue }
    if ($LASTEXITCODE -ne 0) { throw "NSIS failed ($LASTEXITCODE)." }
    if (-not [string]::IsNullOrWhiteSpace($SignCommand)) {
        Write-Host "Signing installer using SignCommand ..."
        & ([scriptblock]::Create($SignCommand.Replace('{FILE}', $out)))
        if ($LASTEXITCODE -ne 0) { throw "Code signing failed ($LASTEXITCODE)." }
    }
    Get-Item -LiteralPath $out | Select-Object -ExpandProperty FullName
}
finally { Pop-Location }
