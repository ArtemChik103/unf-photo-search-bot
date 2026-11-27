param(
    [string]$V8BinPath = "C:\Program Files (x86)\1cv8t\8.5.1.1150\bin",
    [string]$InfoBasePath = "$PSScriptRoot\..\build\ib",
    [string]$ApachePath = "$PSScriptRoot\..\tools\Apache24",
    [string]$AppName = "unf_bot",
    [int]$Port = 8081,
    [string]$UserName = "",
    [string]$Password = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$InfoBasePath = [System.IO.Path]::GetFullPath($InfoBasePath)
$ApachePath = [System.IO.Path]::GetFullPath($ApachePath)

$wsapDll = Join-Path $V8BinPath "wsap24t.dll"
if (-not (Test-Path $wsapDll)) {
    $wsapDll = Join-Path $V8BinPath "wsap24.dll"
}
if (-not (Test-Path $wsapDll)) {
    Write-Error "1C Apache module (wsap24t.dll / wsap24.dll) not found in $V8BinPath"
    exit 1
}

$httpdExe = Join-Path $ApachePath "bin\httpd.exe"
if (-not (Test-Path $httpdExe)) {
    Write-Error "Apache httpd.exe not found at $httpdExe"
    exit 1
}

$publishDir = Join-Path $ApachePath "publish\$AppName"
New-Item -ItemType Directory -Path $publishDir -Force | Out-Null

$vrdPath = Join-Path $publishDir "default.vrd"
$ibParts = @("File=&quot;$InfoBasePath&quot;")
if ($UserName) { $ibParts += "Usr=&quot;$UserName&quot;" }
if ($Password) { $ibParts += "Pwd=&quot;$Password&quot;" }
$ibString = ($ibParts -join ";") + ";"

$vrdContent = @"
<?xml version="1.0" encoding="UTF-8"?>
<point xmlns="http://v8.1c.ru/8.2/virtual-resource-system"
       xmlns:xs="http://www.w3.org/2001/XMLSchema"
       xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
       base="/$AppName"
       ib="$ibString"
       enableStandardOdata="false">
    <httpServices publishByDefault="true" publishExtensionsByDefault="true"/>
</point>
"@

$utf8Bom = New-Object System.Text.UTF8Encoding($true)
[System.IO.File]::WriteAllText($vrdPath, $vrdContent, $utf8Bom)

$confFile = Join-Path $ApachePath "conf\httpd.conf"
$confContent = [System.IO.File]::ReadAllText($confFile)

$apachePathFwd = $ApachePath -replace '\\', '/'
$wsapDllFwd = $wsapDll -replace '\\', '/'
$publishDirFwd = $publishDir -replace '\\', '/'
$vrdPathFwd = $vrdPath -replace '\\', '/'

$confContent = $confContent -replace '(?m)^Define SRVROOT .*$', "Define SRVROOT `"$apachePathFwd`""
$confContent = $confContent -replace '(?m)^(#?)Listen\s+80\s*$', "#Listen 80"

$globalMarkerStart = "# --- 1C: global ---"
$globalMarkerEnd = "# --- End: global ---"
$globalBlock = @"
$globalMarkerStart
Listen $Port
LoadModule _1cws_module "$wsapDllFwd"
$globalMarkerEnd
"@

if ($confContent -match [regex]::Escape($globalMarkerStart)) {
    $pattern = [regex]::Escape($globalMarkerStart) + '[\s\S]*?' + [regex]::Escape($globalMarkerEnd)
    $confContent = [regex]::Replace($confContent, $pattern, $globalBlock)
} else {
    $confContent = $confContent.TrimEnd() + "`n`n" + $globalBlock + "`n"
}

$pubMarkerStart = "# --- 1C Publication: $AppName ---"
$pubMarkerEnd = "# --- End: $AppName ---"
$pubBlock = @"
$pubMarkerStart
Alias "/$AppName" "$publishDirFwd"
<Directory "$publishDirFwd">
    AllowOverride All
    Require all granted
    SetHandler 1c-application
    ManagedApplicationDescriptor "$vrdPathFwd"
</Directory>
$pubMarkerEnd
"@

if ($confContent -match [regex]::Escape($pubMarkerStart)) {
    $pattern = [regex]::Escape($pubMarkerStart) + '[\s\S]*?' + [regex]::Escape($pubMarkerEnd)
    $confContent = [regex]::Replace($confContent, $pattern, $pubBlock)
} else {
    $confContent = $confContent.TrimEnd() + "`n`n" + $pubBlock + "`n"
}

[System.IO.File]::WriteAllText($confFile, $confContent)

Write-Host "Checking httpd.conf..."
& $httpdExe -t
if ($LASTEXITCODE -ne 0) {
    Write-Error "httpd.conf syntax check failed"
    exit 1
}

Write-Host "Configuration OK. Publication URL: http://localhost:$Port/$AppName/hs/bot_api/v1/ping"
