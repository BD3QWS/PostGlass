# Guest-only integration check. Never run on a host account.
$ErrorActionPreference='Stop'
if($env:USERNAME -ne 'WDAGUtilityAccount' -or !(Test-Path 'C:\PostGlassInput\old.exe') -or !(Test-Path 'C:\PostGlassOutput')){throw 'Windows Sandbox required'}
$log='C:\PostGlassOutput\run.log'
$dest='C:\PostGlassQA'
function Invoke-SetupCheck($file,$arguments){
    $process=Start-Process -FilePath $file -ArgumentList $arguments -Wait -PassThru -WindowStyle Hidden
    if($process.ExitCode -ne 0){throw "$file exited $($process.ExitCode)"}
}
try {
    'Guest started'|Out-File $log
    if(Test-Path $dest){throw 'Unexpected directory'}
    foreach($key in 'HKLM:\SOFTWARE\PostGlass','HKLM:\SOFTWARE\WOW6432Node\PostGlass'){
        if(Test-Path $key){throw 'Not an empty guest'}
    }
    Copy-Item C:\PostGlassInput\old.exe C:\old.exe
    Copy-Item C:\PostGlassInput\new.exe C:\new.exe
    Invoke-SetupCheck C:\old.exe "/S /D=$dest"
    $key='HKLM:\SOFTWARE\WOW6432Node\PostGlass'
    if(!(Test-Path $key)){$key='HKLM:\SOFTWARE\PostGlass'}
    $before=Get-ItemProperty $key
    $count=@(Get-ChildItem $dest -Filter *.cpform -Recurse).Count
    "Installed $($before.Version), $count loose files"|Out-File $log -Append
    if($count -ne 373 -or $before.Version -ne '0.9.25'){throw 'old payload mismatch'}
    Invoke-SetupCheck C:\new.exe '/S'
    $after=Get-ItemProperty $key
    $bytes=(Get-ChildItem $dest -Recurse -File|Measure-Object Length -Sum).Sum
    $count=@(Get-ChildItem $dest -Filter *.cpform -Recurse).Count
    "Installed $($after.Version), $bytes bytes, $count loose files"|Out-File $log -Append
    if($after.Version -ne '0.9.27' -or $dest -ne $after.InstallDir -or $count -or (Test-Path "$dest\templates") -or $bytes -ge 50000000){throw 'upgrade mismatch'}
    Set-Location C:\PostGlassOutput
    $bench=Start-Process -FilePath "$dest\PostalLabelStudio.exe" -WorkingDirectory 'C:\PostGlassOutput' -ArgumentList '--catalog-benchmark' -WindowStyle Hidden -Wait -PassThru
    "Benchmark exit $($bench.ExitCode)"|Out-File $log -Append
    Invoke-SetupCheck "$dest\Uninstall.exe" '/S'
    for($i=0;$i -lt 100 -and (Test-Path $dest);$i++){Start-Sleep -Milliseconds 150}
    if(Test-Path $dest){Get-ChildItem $dest -Recurse|Out-File $log -Append;throw 'residual directory'}
    'Uninstalled; directory absent'|Out-File $log -Append
    'DONE'|Out-File $log -Append
} catch {$_|Out-File $log -Append;throw}
