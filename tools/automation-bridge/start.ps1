param(
    [string]$Adb = 'F:\android-sdk\platform-tools\adb.exe',
    [string]$Serial = 'debfb5ac'
)
$ErrorActionPreference = 'Stop'

function Invoke-Device {
    param([string[]]$Command)
    $result = & $Adb -s $Serial @Command
    if ($LASTEXITCODE -ne 0) { throw "ADB command failed: $($Command -join ' ')" }
    return $result
}

$state = Invoke-Device -Command @('get-state')
if ($state.Trim() -ne 'device') { throw 'Unlock the phone and approve USB debugging first.' }
$package = Invoke-Device -Command @('shell', 'pm', 'path', 'moe.shizuku.privileged.api')
$base = @($package | Where-Object { $_ -match '/base\.apk$' })[0]
if (-not $base) { throw 'Install the official Shizuku app first.' }
$starter = ($base.Trim() -replace '^package:', '') -replace '/base\.apk$', '/lib/arm64/libshizuku.so'
Invoke-Device -Command @('shell', $starter)
Invoke-Device -Command @('shell', 'am', 'start', '-n', 'com.goz.fundmonitor/com.goz.fundbridge.StarterActivity')
Write-Host 'Shizuku started. Fund Monitor will connect on the phone.'
