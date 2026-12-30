# 衣序 OOTD AI — Android 真机验收自动采样脚本（通用参数化版本）
# 归档位置：android/tools/run_android_device_acceptance.ps1
# 示例：
#   powershell -ExecutionPolicy Bypass -File android/tools/run_android_device_acceptance.ps1
#   powershell -ExecutionPolicy Bypass -File android/tools/run_android_device_acceptance.ps1 -ApkPath <path> -ApiBaseUrl http://127.0.0.1:8000 -Serial <device_serial>

param(
    [string]$ApkPath = "",
    [string]$OutDir = "",
    [string]$PkgName = "com.ootd.ai",
    [string]$MainActivity = "",
    [string]$Serial = "",
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [string]$AdbPath = "",
    [int]$LogcatMaxLines = 1500,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"

# 基于脚本位置推断仓库根目录，禁止硬编码个人本机路径
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if ([string]::IsNullOrWhiteSpace($ApkPath)) {
    $ApkPath = Join-Path $RepoRoot "android\app\build\outputs\apk\debug\app-arm64-v8a-debug.apk"
}
if ([string]::IsNullOrWhiteSpace($OutDir)) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutDir = Join-Path $RepoRoot "outputs\android-device-acceptance\$stamp"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$SummarySteps = New-Object System.Collections.ArrayList
$RunStartedAt = Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz"

function Add-StepResult {
    param(
        [string]$Step,
        [string]$Status,
        [string]$Detail
    )
    [void]$SummarySteps.Add([ordered]@{
        step   = $Step
        status = $Status
        detail = $Detail
    })
}

function Save-Summary {
    param(
        [string]$OverallStatus,
        [int]$ExitCode,
        [string]$Reason,
        [hashtable]$DeviceMeta = @{},
        [hashtable]$ApkMeta = @{},
        [hashtable]$ApiMeta = @{}
    )
    $summary = [ordered]@{
        overall_status = $OverallStatus
        exit_code      = $ExitCode
        reason         = $Reason
        started_at     = $RunStartedAt
        finished_at    = (Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz")
        package_name   = $PkgName
        serial         = $Serial
        device         = $DeviceMeta
        apk            = $ApkMeta
        api            = $ApiMeta
        steps          = $SummarySteps
    }
    $jsonPath = Join-Path $OutDir "acceptance_summary.json"
    ($summary | ConvertTo-Json -Depth 6) | Set-Content -Path $jsonPath -Encoding UTF8

    $md = New-Object System.Collections.ArrayList
    [void]$md.Add("# Android 真机验收摘要")
    [void]$md.Add("")
    [void]$md.Add("- 总状态：**``$OverallStatus``**（退出码 ``$ExitCode``）")
    [void]$md.Add("- 原因：$Reason")
    [void]$md.Add("- 时间：$RunStartedAt -> $($summary.finished_at)")
    [void]$md.Add("- 包名：``$PkgName``")
    if ($ApkMeta.sha256) {
        [void]$md.Add("- APK：``$($ApkMeta.path)``（$($ApkMeta.bytes) B，SHA-256 ``$($ApkMeta.sha256)``）")
    }
    if ($DeviceMeta.Count -gt 0) {
        [void]$md.Add("- 设备：$($DeviceMeta['ro.product.manufacturer']) $($DeviceMeta['ro.product.model'])（Android $($DeviceMeta['ro.build.version.release']) / SDK $($DeviceMeta['ro.build.version.sdk'])）")
    }
    if ($ApiMeta.base_url) {
        [void]$md.Add("- API：``$($ApiMeta.base_url)``（health=``$($ApiMeta.health_status)``，reverse=``$($ApiMeta.reverse_status)``）")
    }
    [void]$md.Add("")
    [void]$md.Add("| 步骤 | 状态 | 说明 |")
    [void]$md.Add("| --- | :---: | --- |")
    foreach ($s in $SummarySteps) {
        [void]$md.Add("| $($s.step) | ``$($s.status)`` | $($s.detail) |")
    }
    $mdPath = Join-Path $OutDir "acceptance_summary.md"
    $md | Set-Content -Path $mdPath -Encoding UTF8
}

function Resolve-AdbExecutable {
    if (-not [string]::IsNullOrWhiteSpace($AdbPath)) {
        if (Test-Path -LiteralPath $AdbPath) {
            return (Resolve-Path -LiteralPath $AdbPath).Path
        }
        throw "指定的 -AdbPath 不存在：$AdbPath"
    }
    $cmd = Get-Command adb -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }

    $candidates = @()
    foreach ($envVar in @("ANDROID_HOME", "ANDROID_SDK_ROOT")) {
        $sdk = [Environment]::GetEnvironmentVariable($envVar)
        if (-not [string]::IsNullOrWhiteSpace($sdk)) {
            $candidates += (Join-Path $sdk "platform-tools\adb.exe")
            $candidates += (Join-Path $sdk "platform-tools\adb")
        }
    }
    $localApp = [Environment]::GetEnvironmentVariable("LOCALAPPDATA")
    if (-not [string]::IsNullOrWhiteSpace($localApp)) {
        $candidates += (Join-Path $localApp "Android\Sdk\platform-tools\adb.exe")
    }
    $userProfile = [Environment]::GetEnvironmentVariable("USERPROFILE")
    if (-not [string]::IsNullOrWhiteSpace($userProfile)) {
        $candidates += (Join-Path $userProfile "AppData\Local\Android\Sdk\platform-tools\adb.exe")
    }
    foreach ($cand in $candidates) {
        if (Test-Path -LiteralPath $cand) {
            return (Resolve-Path -LiteralPath $cand).Path
        }
    }
    return ""
}

function Resolve-BuildTool {
    param([string]$ToolName, [string]$AdbResolved)
    $cmd = Get-Command $ToolName -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    if (-not [string]::IsNullOrWhiteSpace($AdbResolved)) {
        $sdkRoot = Split-Path -Parent (Split-Path -Parent $AdbResolved)
        $btDir = Join-Path $sdkRoot "build-tools"
        if (Test-Path -LiteralPath $btDir) {
            $found = Get-ChildItem -LiteralPath $btDir -Recurse -File -Filter "$ToolName*" -ErrorAction SilentlyContinue |
                Sort-Object FullName -Descending | Select-Object -First 1
            if ($found) { return $found.FullName }
        }
    }
    return ""
}

function Invoke-Adb {
    param(
        [string]$AdbExe,
        [string[]]$ArgsList,
        [switch]$UseSerial,
        [switch]$AllowFailure
    )
    $fullArgs = @()
    if ($UseSerial -and -not [string]::IsNullOrWhiteSpace($Serial)) {
        $fullArgs += @("-s", $Serial)
    }
    $fullArgs += $ArgsList
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = & $AdbExe @fullArgs 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevPref
    }
    $lines = @($output | ForEach-Object { [string]$_ })
    if (-not $AllowFailure -and $code -ne 0) {
        $joined = ($lines -join " | ")
        throw "ADB 命令失败 (exit=$code): adb $($fullArgs -join ' ') => $joined"
    }
    return [pscustomobject]@{
        ExitCode = $code
        Lines    = $lines
        Text     = ($lines -join "`n")
    }
}

function Save-AdbScreenshotBinary {
    param(
        [string]$AdbExe,
        [string]$TargetPath
    )
    # 通过 Process.StandardOutput.BaseStream 读取原始 PNG 字节，避免 PowerShell 重定向破坏二进制
    $argParts = @()
    if (-not [string]::IsNullOrWhiteSpace($Serial)) {
        $argParts += "-s"
        $argParts += ('"{0}"' -f $Serial)
    }
    $argParts += "exec-out"
    $argParts += "screencap"
    $argParts += "-p"

    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $AdbExe
    $psi.Arguments = ($argParts -join " ")
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true

    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()

    $ms = New-Object System.IO.MemoryStream
    $proc.StandardOutput.BaseStream.CopyTo($ms)
    $errText = $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    $bytes = $ms.ToArray()
    $ms.Dispose()

    if ($proc.ExitCode -ne 0) {
        throw "截图命令失败 (exit=$($proc.ExitCode)): $errText"
    }
    if ($bytes.Length -lt 8 -or $bytes[0] -ne 0x89 -or $bytes[1] -ne 0x50 -or $bytes[2] -ne 0x4E -or $bytes[3] -ne 0x47) {
        throw "截图输出非有效 PNG（length=$($bytes.Length)，魔数不匹配）"
    }
    [System.IO.File]::WriteAllBytes($TargetPath, $bytes)
    return $bytes.Length
}

function Protect-LogText {
    param([string[]]$Lines)
    $patterns = @(
        @{ Regex = '(?i)(Bearer\s+)[A-Za-z0-9._\-+=/:]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)(Authorization\s*[:=]\s*)(?!Bearer\s)[^\s,;]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)(api[_-]?key["'']?\s*[:=]\s*["'']?)[A-Za-z0-9._\-+=]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)((?:access|refresh|id|ootd)[_-]?token["'']?\s*[:=]\s*["'']?)[A-Za-z0-9._\-+=]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)(password["'']?\s*[:=]\s*["'']?)[^\s"'',;&]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)(secret["'']?\s*[:=]\s*["'']?)[^\s"'',;&]+'; Replacement = '$1***REDACTED***' },
        @{ Regex = '(?i)(Cookie\s*:\s*)[^\r\n]+'; Replacement = '$1***REDACTED***' }
    )
    $out = New-Object System.Collections.Generic.List[string]
    foreach ($line in $Lines) {
        $clean = $line
        foreach ($p in $patterns) {
            $clean = [System.Text.RegularExpressions.Regex]::Replace($clean, $p.Regex, $p.Replacement)
        }
        $out.Add($clean)
    }
    return $out.ToArray()
}

$DeviceMeta = @{}
$ApkMeta = @{}
$ApiMeta = @{ base_url = $ApiBaseUrl; health_status = "UNKNOWN"; reverse_status = "NOT_NEEDED" }

try {
    Write-Output "=== 1. 自动发现 ADB ==="
    $adbExe = Resolve-AdbExecutable
    if ([string]::IsNullOrWhiteSpace($adbExe)) {
        Add-StepResult "locate_adb" "BLOCKED" "未在 PATH 或 Android SDK platform-tools 中找到 adb"
        Save-Summary -OverallStatus "BLOCKED" -ExitCode 2 -Reason "未找到 adb 可执行文件，请安装 platform-tools 或传入 -AdbPath" -ApiMeta $ApiMeta
        exit 2
    }
    Add-StepResult "locate_adb" "PASS" "使用 $adbExe"

    Write-Output "=== 2. 检查 ADB 设备状态 ==="
    $devRes = Invoke-Adb -AdbExe $adbExe -ArgsList @("devices", "-l")
    $devLines = @($devRes.Lines | Where-Object { $_ -match '\S' -and $_ -notmatch '^List of devices attached' })
    $ready = @()
    $offline = @()
    $unauth = @()
    foreach ($line in $devLines) {
        if ($line -match '^(\S+)\s+device(\s|$)') { $ready += $Matches[1] }
        elseif ($line -match '^(\S+)\s+offline(\s|$)') { $offline += $Matches[1] }
        elseif ($line -match '^(\S+)\s+(unauthorized|no\s+permissions)(\s|$)') { $unauth += $line }
    }
    if ($ready.Count -eq 0) {
        $reason = if ($unauth.Count -gt 0) {
            "检测到未授权设备：$($unauth -join '; ')"
        } elseif ($offline.Count -gt 0) {
            "检测到 offline 设备：$($offline -join ', ')"
        } else {
            "未检测到已授权的 Android 真机"
        }
        Add-StepResult "device_check" "BLOCKED" $reason
        Save-Summary -OverallStatus "BLOCKED" -ExitCode 2 -Reason $reason -ApiMeta $ApiMeta
        Write-Output "BLOCKED: $reason"
        exit 2
    }
    if ([string]::IsNullOrWhiteSpace($Serial)) {
        if ($ready.Count -gt 1) {
            $reason = "检测到多台在线设备 ($($ready -join ', '))，请通过 -Serial 指定目标设备"
            Add-StepResult "device_check" "FAIL" $reason
            Save-Summary -OverallStatus "FAIL" -ExitCode 3 -Reason $reason -ApiMeta $ApiMeta
            Write-Output "FAIL: $reason"
            exit 3
        }
        $Serial = $ready[0]
    } elseif ($ready -notcontains $Serial) {
        $reason = "指定设备 $Serial 不在在线列表 ($($ready -join ', '))"
        Add-StepResult "device_check" "BLOCKED" $reason
        Save-Summary -OverallStatus "BLOCKED" -ExitCode 2 -Reason $reason -ApiMeta $ApiMeta
        Write-Output "BLOCKED: $reason"
        exit 2
    }
    Add-StepResult "device_check" "PASS" "目标设备在线：$Serial"

    Write-Output "=== 3. 校验 APK 摘要、包名与入口 Activity ==="
    if (-not (Test-Path -LiteralPath $ApkPath)) {
        throw "APK 不存在：$ApkPath"
    }
    $resolvedApk = (Resolve-Path -LiteralPath $ApkPath).Path
    $apkItem = Get-Item -LiteralPath $resolvedApk
    $apkHash = (Get-FileHash -LiteralPath $resolvedApk -Algorithm SHA256).Hash
    $ApkMeta = @{
        path         = $resolvedApk
        bytes        = $apkItem.Length
        sha256       = $apkHash
        detected_pkg = $PkgName
        activity     = $MainActivity
    }
    $aapt2 = Resolve-BuildTool -ToolName "aapt2" -AdbResolved $adbExe
    if ($aapt2) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $badging = & $aapt2 dump badging $resolvedApk 2>&1
        $badCode = $LASTEXITCODE
        $ErrorActionPreference = $prevPref
        if ($badCode -eq 0) {
            $pkgMatch = ($badging | Select-String -Pattern "package:\s+name='([^']+)'" | Select-Object -First 1)
            if ($pkgMatch) {
                $detected = $pkgMatch.Matches[0].Groups[1].Value
                $ApkMeta.detected_pkg = $detected
                if ($detected -ne $PkgName) {
                    throw "APK 包名 ($detected) 与参数 -PkgName ($PkgName) 不一致"
                }
            }
            $actMatch = ($badging | Select-String -Pattern "launchable-activity:\s+name='([^']+)'" | Select-Object -First 1)
            if ($actMatch -and [string]::IsNullOrWhiteSpace($MainActivity)) {
                $MainActivity = $actMatch.Matches[0].Groups[1].Value
                $ApkMeta.activity = $MainActivity
            }
        }
    }
    Add-StepResult "apk_verify" "PASS" "bytes=$($apkItem.Length) sha256=$($apkHash.Substring(0, 12))... pkg=$($ApkMeta.detected_pkg)"

    Write-Output "=== 4. 采集设备属性 ==="
    foreach ($p in @("ro.product.manufacturer", "ro.product.model", "ro.product.device", "ro.build.version.release", "ro.build.version.sdk", "ro.board.platform")) {
        $pr = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "getprop", $p)
        $DeviceMeta[$p] = ($pr.Text).Trim()
    }
    $infoLines = @("=== Device & APK Info ($RunStartedAt) ===", "SERIAL = $Serial")
    foreach ($k in $DeviceMeta.Keys) { $infoLines += "$k = $($DeviceMeta[$k])" }
    $infoLines += "APK_PATH = $resolvedApk"
    $infoLines += "APK_BYTES = $($apkItem.Length)"
    $infoLines += "APK_SHA256 = $apkHash"
    $infoLines += "API_BASE_URL = $ApiBaseUrl"
    $infoLines | Set-Content -Path (Join-Path $OutDir "device_info.txt") -Encoding UTF8
    Add-StepResult "device_info" "PASS" "$($DeviceMeta['ro.product.manufacturer']) $($DeviceMeta['ro.product.model'])"

    Write-Output "=== 5. 检查后端健康状态与 adb reverse ==="
    $uri = [Uri]$ApiBaseUrl
    $isLocal = ($uri.Host -eq "127.0.0.1" -or $uri.Host -eq "localhost")
    $healthUrl = ($ApiBaseUrl.TrimEnd("/")) + "/health"
    try {
        $hResp = Invoke-WebRequest -Uri $healthUrl -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
        $ApiMeta.health_status = "HTTP_$($hResp.StatusCode)"
    } catch {
        $ApiMeta.health_status = "UNREACHABLE"
    }
    if ($isLocal) {
        $port = if ($uri.IsDefaultPort) { if ($uri.Scheme -eq "https") { 443 } else { 80 } } else { $uri.Port }
        $revRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("reverse", "tcp:$port", "tcp:$port")
        $revList = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("reverse", "--list")
        if ($revList.Text -match "tcp:$port\s+tcp:$port") {
            $ApiMeta.reverse_status = "VERIFIED_tcp:$port"
            Add-StepResult "api_reverse" "PASS" "已验证 tcp:$port 反向转发；health=$($ApiMeta.health_status)"
        } else {
            throw "adb reverse --list 未确认 tcp:$port 端口映射：$($revList.Text)"
        }
    } else {
        Add-StepResult "api_reverse" "PASS" "非 localhost 地址，跳过 reverse；health=$($ApiMeta.health_status)"
    }

    Write-Output "=== 6. 非破坏性安装 APK（失败立即中止） ==="
    $instRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("install", "-r", $resolvedApk)
    if ($instRes.Text -notmatch '(?i)\bSuccess\b') {
        throw "APK 安装未返回 Success：$($instRes.Text)"
    }
    Add-StepResult "apk_install" "PASS" "install -r Success"

    if ([string]::IsNullOrWhiteSpace($MainActivity)) {
        $resAct = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "cmd", "package", "resolve-activity", "--brief", $PkgName) -AllowFailure
        $actLine = ($resAct.Lines | Where-Object { $_ -match "^$([regex]::Escape($PkgName))/" } | Select-Object -First 1)
        if ($actLine) {
            $MainActivity = ($actLine.Trim() -split '/')[1]
        } else {
            $MainActivity = ".MainActivity"
        }
        $ApkMeta.activity = $MainActivity
    }
    $component = if ($MainActivity.StartsWith($PkgName)) { $MainActivity } else { "$PkgName/$MainActivity" }

    Write-Output "=== 7. 冷启动采样（不清空全局 logcat） ==="
    [void](Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "am", "force-stop", $PkgName))
    Start-Sleep -Milliseconds 600
    $pidBefore = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "pidof", $PkgName) -AllowFailure
    if ($pidBefore.Text.Trim() -match '^\d+') {
        throw "force-stop 后进程仍存活 (PID=$($pidBefore.Text.Trim()))，无法保证冷启动采样准确性"
    }
    $devTimeRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "date", "+%m-%d %H:%M:%S.000") -AllowFailure
    $logSince = $devTimeRes.Text.Trim()
    if (-not $logSince -or $logSince -notmatch '^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}') {
        $logSince = (Get-Date).AddMinutes(-1).ToString("MM-dd HH:mm:ss.000")
    }

    $launchRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "am", "start", "-W", "-n", $component)
    $launchRes.Lines | Set-Content -Path (Join-Path $OutDir "cold_start.txt") -Encoding UTF8
    Start-Sleep -Seconds 3
    $pidAfter = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "pidof", $PkgName) -AllowFailure
    $appPid = ($pidAfter.Text.Trim() -split '\s+')[0]

    $shot1Bytes = Save-AdbScreenshotBinary -AdbExe $adbExe -TargetPath (Join-Path $OutDir "01_cold_start.png")
    Add-StepResult "cold_start" "PASS" "component=$component pid=$appPid shot1=${shot1Bytes}B"

    $memBefore = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "meminfo", $PkgName)
    $memBefore.Lines | Set-Content -Path (Join-Path $OutDir "meminfo_before.txt") -Encoding UTF8
    [void](Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "gfxinfo", $PkgName, "reset") -AllowFailure)

    if (-not $NonInteractive) {
        Write-Output ""
        Write-Output "请在手机上手动执行验收操作（完成后按回车继续采集）："
        Write-Output "  - 连续换装 30 次（覆盖 top-002/003、outer-001/002、bottom-001/002/003）"
        Write-Output "  - 体型切换 15 次（S/M/L/我的形象）与尺码切换 20 次（S/M/L/XL）"
        Write-Output "  - 核查 preset-l + bottom-001 裤腿、top-003 + bottom-003 腰带、top-002 腋下、暗调状态栏"
        [void](Read-Host "操作完成后按回车采集最终内存、帧率与脱敏日志")
    }

    $shot2Bytes = Save-AdbScreenshotBinary -AdbExe $adbExe -TargetPath (Join-Path $OutDir "02_after_stress.png")
    $memAfter = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "meminfo", $PkgName)
    $memAfter.Lines | Set-Content -Path (Join-Path $OutDir "meminfo_after.txt") -Encoding UTF8
    $gfxAfter = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "gfxinfo", $PkgName) -AllowFailure
    $gfxAfter.Lines | Set-Content -Path (Join-Path $OutDir "gfxinfo_after.txt") -Encoding UTF8

    Write-Output "=== 8. 按 PID 与时间范围采集并脱敏 logcat（不清空设备全局日志） ==="
    $logArgs = @("logcat", "-d", "-v", "time", "-t", $logSince)
    if ($appPid -match '^\d+$') {
        $logArgs += @("--pid", $appPid)
    }
    $logRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList $logArgs -AllowFailure
    $tailLines = @($logRes.Lines)
    if ($tailLines.Count -gt $LogcatMaxLines) {
        $tailLines = $tailLines[($tailLines.Count - $LogcatMaxLines)..($tailLines.Count - 1)]
    }
    $redacted = Protect-LogText -Lines $tailLines
    $redacted | Set-Content -Path (Join-Path $OutDir "logcat_redacted.txt") -Encoding UTF8
    Add-StepResult "collect_evidence" "PASS" "shot2=${shot2Bytes}B log_lines=$($redacted.Count) (redacted)"

    Save-Summary -OverallStatus "PASS" -ExitCode 0 -Reason "真机自动采样全部完成（外观目视项仍需人工复核截图）" -DeviceMeta $DeviceMeta -ApkMeta $ApkMeta -ApiMeta $ApiMeta
    Write-Output "PASS: 采集完成，证据目录：$OutDir"
    exit 0
} catch {
    $errMsg = $_.Exception.Message
    Add-StepResult "error" "FAIL" $errMsg
    Save-Summary -OverallStatus "FAIL" -ExitCode 1 -Reason $errMsg -DeviceMeta $DeviceMeta -ApkMeta $ApkMeta -ApiMeta $ApiMeta
    Write-Error "FAIL: $errMsg"
    exit 1
}
