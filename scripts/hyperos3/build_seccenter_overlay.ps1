$ErrorActionPreference = 'Stop'
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$bt = "$sdk\build-tools\36.1.0"
$aj = "$sdk\platforms\android-36\android.jar"
$ks = "work\extras\pipa_release.jks"
$secApk = "work\hos3_pcmode\_sec_hide\product\priv-app\MIUISecurityCenterGlobalPad\MIUISecurityCenterGlobalPad.apk"
$extracted = $false
if (-not (Test-Path $secApk)) {
    & "tools\erofs\extract.erofs.exe" -i "work/output_port/images/product.img" -X "/priv-app/MIUISecurityCenterGlobalPad" -r -f -s -o "work/hos3_pcmode/_sec_hide" | Out-Null
    $extracted = $true
}
$tmp = "work\hos3_pcmode\build_sc_rro"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
New-Item -ItemType Directory -Force -Path "$tmp\res_flat","work\hos3_pcmode\out" | Out-Null

& "$bt\aapt2.exe" compile --dir "src\PipaSecCenterOverlay\res" -o "$tmp\res_flat\res.zip"
if ($LASTEXITCODE -ne 0) { throw "aapt2 compile failed" }

& "$bt\aapt2.exe" link -o "$tmp\raw.apk" `
    --manifest "src\PipaSecCenterOverlay\AndroidManifest.xml" `
    -I $aj -I $secApk `
    --min-sdk-version 34 --target-sdk-version 36 `
    "$tmp\res_flat\res.zip"
if ($LASTEXITCODE -ne 0) { throw "aapt2 link failed" }

& "$bt\zipalign.exe" -f -p 4 "$tmp\raw.apk" "$tmp\aligned.apk"
if ($LASTEXITCODE -ne 0) { throw "zipalign failed" }

$outApk = "work\hos3_pcmode\out\PipaSecCenterOverlay.apk"
& "$bt\apksigner.bat" sign --ks $ks --ks-pass pass:pipaport123 --key-pass pass:pipaport123 --ks-key-alias pipakey --out $outApk "$tmp\aligned.apk"
if ($LASTEXITCODE -ne 0) { throw "apksigner failed" }

& "$bt\apksigner.bat" verify --print-certs $outApk
if ($LASTEXITCODE -ne 0) { throw "apksigner verify failed" }

Copy-Item -Force $outApk "work\extras\PipaSecCenterOverlay.apk"
Remove-Item -Recurse -Force $tmp
if ($extracted -and (Test-Path "work\hos3_pcmode\_sec_hide")) { Remove-Item -Recurse -Force "work\hos3_pcmode\_sec_hide" }
Get-Item $outApk | Select-Object FullName, Length
