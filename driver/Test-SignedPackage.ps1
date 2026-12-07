# SPDX-License-Identifier: MIT
# Release gate: validate the signed package, never install or change OS policy.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Package,
    [Parameter(Mandatory=$true)][string]$SignTool,
    [Parameter(Mandatory=$true)][string]$Manifest
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $Package).Path
$signToolPath = (Resolve-Path -LiteralPath $SignTool).Path
$files = @('InputForgePad.inf','InputForgePad.sys','InputForgePad.cat')
$actual = @(Get-ChildItem -LiteralPath $root -Force)
if ($actual.Count -ne $files.Count -or @($actual | Where-Object { $_.PSIsContainer -or ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $_.Name -cnotin $files }).Count -ne 0) {
    throw 'Неполный пакет или неожиданные файлы.'
}
$catalog = Join-Path $root 'InputForgePad.cat'
# Trust the platform signature policy plus the reviewed, exact package hashes;
# a valid generic Authenticode signature alone is insufficient for a driver.
$signature = Get-AuthenticodeSignature -LiteralPath $catalog
if ($signature.Status -ne 'Valid' -or $null -eq $signature.SignerCertificate) {
    throw 'Каталог не имеет действительной подписи.'
}
$inf = Join-Path $root 'InputForgePad.inf'
$sys = Join-Path $root 'InputForgePad.sys'
$content = Get-Content -LiteralPath $inf -Raw
if ($content -notmatch '(?im)^CatalogFile\s*=\s*InputForgePad\.cat\s*$' -or
    $content -notmatch '(?im)^\s*%DeviceName%\s*=\s*Pad_Install,Root\\InputForgePad\s*$') {
    throw 'Неизвестный INF или аппаратный идентификатор.'
}
$expected = Get-Content -LiteralPath $Manifest -Raw | ConvertFrom-Json
if (@($expected.PSObject.Properties).Count -ne $files.Count) { throw 'Неверный список хешей.' }
foreach ($name in $files) {
    $property = $expected.PSObject.Properties[$name]
    if ($null -eq $property -or $property.Value -notmatch '^[0-9a-fA-F]{64}$') { throw "Нет проверенного SHA-256 для $name" }
    $hash = (Get-FileHash -LiteralPath (Join-Path $root $name) -Algorithm SHA256).Hash
    if ($hash -ne $property.Value) { throw "Не совпадает SHA-256: $name" }
}
& $signToolPath verify /kp /v $catalog
if ($LASTEXITCODE -ne 0) { throw 'Не пройдена политика подписи драйвера Windows.' }
& $signToolPath verify /kp /v /c $catalog $sys
if ($LASTEXITCODE -ne 0) { throw 'SYS не прошёл проверку подписанного каталога.' }
& $signToolPath verify /pa /v /c $catalog $inf
if ($LASTEXITCODE -ne 0) { throw 'INF не прошёл проверку подписанного каталога.' }
Write-Host 'Проверка подписи и хешей пройдена. Это не подтверждает совместимость или безопасность исполнения.'
