$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]
$awaitMethod=[System.WindowsRuntimeSystemExtensions].GetMethods()|Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetGenericArguments().Count -eq 1}|Select-Object -First 1
function Wait-OcrResult($operation,$type){
 $job=$awaitMethod.MakeGenericMethod($type).Invoke($null,@($operation))
 $job.GetAwaiter().GetResult()
}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage(([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages|Where-Object LanguageTag -eq 'zh-Hans-CN'))
Get-ChildItem out/qa033/ocr/*.png|ForEach-Object {
 $target=$_.FullName+'.txt'
 if(!(Test-Path $target)){
 $file=Wait-OcrResult ([Windows.Storage.StorageFile]::GetFileFromPathAsync($_.FullName)) ([Windows.Storage.StorageFile])
 $stream=Wait-OcrResult ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
 $decoder=Wait-OcrResult ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bmp=Wait-OcrResult ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $result=Wait-OcrResult ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
 [IO.File]::WriteAllText($target,$result.Text)
 $stream.Dispose();$bmp.Dispose()
 }
}