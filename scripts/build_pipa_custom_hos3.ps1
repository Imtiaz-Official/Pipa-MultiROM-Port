$ErrorActionPreference = 'Stop'
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$bt = "$sdk\build-tools\36.1.0"
$aj = "$sdk\platforms\android-36\android.jar"
$javac = "C:\Program Files\Java\jdk-25.0.5.1\bin\javac.exe"
$ks = "work\extras\pipa_release.jks"
$tmp = "work\hos3_pcmode\build_pc"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
New-Item -ItemType Directory -Force -Path "$tmp\res_flat","$tmp\gen","$tmp\cls","$tmp\dex","work\hos3_pcmode\out" | Out-Null

& "$bt\aapt2.exe" compile --dir "src\PipaCustomisation\res" -o "$tmp\res_flat\res.zip"
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed" }

& "$bt\aapt2.exe" link -o "$tmp\raw.apk" `
    --manifest "src\PipaCustomisation\AndroidManifest.xml" `
    -I $aj --java "$tmp\gen" `
    --min-sdk-version 34 --target-sdk-version 36 `
    "$tmp\res_flat\res.zip"
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed" }

$javaFiles = @(Get-ChildItem -Recurse -Path "$tmp\gen","src\PipaCustomisation\java" -Filter "*.java" | Select-Object -ExpandProperty FullName)
& $javac --release 17 -cp $aj -d "$tmp\cls" $javaFiles
if ($LASTEXITCODE -ne 0) { throw "javac failed" }

$clsFiles = @(Get-ChildItem -Recurse -Path "$tmp\cls" -Filter "*.class" | Select-Object -ExpandProperty FullName)
& "$bt\d8.bat" --release --min-api 35 --lib $aj --output "$tmp\dex" $clsFiles
if ($LASTEXITCODE -ne 0) { throw "d8 failed" }

Push-Location "$tmp\dex"
& "C:\Users\Imtiaz\Desktop\Projetcs\Port Analysis Pipa\tools\bin\7za.exe" u -tzip (Resolve-Path "..\..\build_pc\raw.apk").Path classes.dex | Out-Null
Pop-Location
if ($LASTEXITCODE -ne 0) { throw "7za pack classes.dex failed" }

& "$bt\zipalign.exe" -f -p 4 "$tmp\raw.apk" "$tmp\aligned.apk"
if ($LASTEXITCODE -ne 0) { throw "zipalign failed" }

$outApk = "work\hos3_pcmode\out\PipaCustomisation.apk"
& "$bt\apksigner.bat" sign --ks $ks --ks-pass pass:pipaport123 --key-pass pass:pipaport123 --ks-key-alias pipakey --out $outApk "$tmp\aligned.apk"
if ($LASTEXITCODE -ne 0) { throw "apksigner failed" }

& "$bt\apksigner.bat" verify --print-certs $outApk
if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed" }
Get-Item $outApk | Select-Object FullName, Length
