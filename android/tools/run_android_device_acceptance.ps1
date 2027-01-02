# 衣序 OOTD AI — Android 真机验收自动采样脚本（通用参数化 V2，兼容 PS 5.1 / pwsh）
# 归档位置：android/tools/run_android_device_acceptance.ps1
# 状态分级：
#   PASS    (exit 0) = 所有必需检查真实通过，且人工压力/视觉检查已确认
#   PARTIAL (exit 4) = 全部自动采样真实通过，但非交互模式下未完成人工压力与视觉验收
#   BLOCKED (exit 2) = 外部环境阻塞（无 adb / 无设备 / offline / unauthorized / online 模式下后端不可达）
#   FAIL    (exit 1) = 关键步骤失败（安装失败 / 包名不符 / Activity 非法 / reverse 失败 / 启动无 PID 或闪退 / meminfo|gfxinfo|logcat 失败 / 截图无效）
#   FAIL    (exit 3) = 多台在线设备且未通过 -Serial 指定目标

param(
    [string]$ApkPath = "",
    [string]$OutDir = "",
    [string]$PkgName = "com.ootd.ai",
    [string]$MainActivity = "",
    [string]$Serial = "",
    [string]$ApiBaseUrl = "http://127.0.0.1:8000",
    [ValidateSet("online", "offline")]
    [string]$Mode = "online",
    [string]$AdbPath = "",
    [string]$Aapt2Path = "",
    [int]$StartupTimeoutSec = 6,
    [int]$StabilityCheckMs = 1000,
    [int]$LogcatMaxLines = 1500,
    [switch]$NonInteractive,
    [switch]$ManualChecksCompleted
)

$ErrorActionPreference = "Stop"

# 跨平台仓库根目录推断（禁止硬编码个人本机路径）
$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..\..")).Path
if ([string]::IsNullOrWhiteSpace($ApkPath)) {
    $ApkPath = Join-Path $RepoRoot (Join-Path "android" (Join-Path "app" (Join-Path "build" (Join-Path "outputs" (Join-Path "apk" (Join-Path "debug" "app-arm64-v8a-debug.apk"))))))
}
if ([string]::IsNullOrWhiteSpace($OutDir)) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutDir = Join-Path $RepoRoot (Join-Path "outputs" (Join-Path "android-device-acceptance" $stamp))
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$SummarySteps = New-Object System.Collections.ArrayList
$RunStartedAt = Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz"
$DeviceMeta = @{}
$ApkMeta = @{}
$ApiMeta = [ordered]@{
    mode                        = $Mode
    base_url                    = $ApiBaseUrl
    api_config_source           = "cli_parameter_unverified_in_apk"
    host_health_status          = "NOT_CHECKED"
    reverse_status              = "NOT_NEEDED"
    device_reachability_status  = "NOT_CHECKED"
}
$EvidenceMeta = [ordered]@{
    auto_sampling_completed  = $false
    stress_test_completed    = $false
    manual_visual_completed  = $false
}

function Add-StepResult {
    param([string]$Step, [string]$Status, [string]$Detail)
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
        [string]$Reason
    )
    $summary = [ordered]@{
        overall_status = $OverallStatus
        exit_code      = $ExitCode
        mode           = $Mode
        reason         = $Reason
        started_at     = $RunStartedAt
        finished_at    = (Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz")
        package_name   = $PkgName
        serial         = $Serial
        device         = $DeviceMeta
        apk            = $ApkMeta
        api            = $ApiMeta
        evidence       = $EvidenceMeta
        steps          = $SummarySteps
    }
    $jsonPath = Join-Path $OutDir "acceptance_summary.json"
    ($summary | ConvertTo-Json -Depth 6) | Set-Content -Path $jsonPath -Encoding UTF8

    $md = New-Object System.Collections.ArrayList
    [void]$md.Add("# Android 真机验收摘要")
    [void]$md.Add("")
    [void]$md.Add("- 总状态：**``$OverallStatus``**（退出码 ``$ExitCode``）")
    [void]$md.Add("- 运行模式：``$Mode``")
    [void]$md.Add("- 原因：$Reason")
    [void]$md.Add("- 时间：$RunStartedAt -> $($summary.finished_at)")
    [void]$md.Add("- 包名：``$PkgName``")
    if ($ApkMeta.sha256) {
        [void]$md.Add("- APK：``$($ApkMeta.path)``（$($ApkMeta.bytes) B，SHA-256 ``$($ApkMeta.sha256)``）")
    }
    if ($DeviceMeta.Count -gt 0) {
        [void]$md.Add("- 设备：$($DeviceMeta['ro.product.manufacturer']) $($DeviceMeta['ro.product.model'])（Android $($DeviceMeta['ro.build.version.release']) / SDK $($DeviceMeta['ro.build.version.sdk'])）")
    }
    [void]$md.Add("- API：``$($ApiMeta.base_url)``（配置来源：``$($ApiMeta.api_config_source)``；本机健康：``$($ApiMeta.host_health_status)``；reverse：``$($ApiMeta.reverse_status)``；设备连通：``$($ApiMeta.device_reachability_status)``）")
    [void]$md.Add("- 证据分级：自动采样=``$($EvidenceMeta.auto_sampling_completed)``｜压力测试=``$($EvidenceMeta.stress_test_completed)``｜人工视觉=``$($EvidenceMeta.manual_visual_completed)``")
    [void]$md.Add("")
    [void]$md.Add("| 步骤 | 状态 | 说明 |")
    [void]$md.Add("| --- | :---: | --- |")
    foreach ($s in $SummarySteps) {
        [void]$md.Add("| $($s.step) | ``$($s.status)`` | $($s.detail) |")
    }
    $mdPath = Join-Path $OutDir "acceptance_summary.md"
    $md | Set-Content -Path $mdPath -Encoding UTF8
}

function Stop-WithResult {
    param(
        [string]$Status,
        [int]$ExitCode,
        [string]$Step,
        [string]$Reason
    )
    Add-StepResult $Step $Status $Reason
    Save-Summary -OverallStatus $Status -ExitCode $ExitCode -Reason $Reason
    Write-Output "${Status}: $Reason"
    exit $ExitCode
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
            $candidates += (Join-Path $sdk (Join-Path "platform-tools" "adb.exe"))
            $candidates += (Join-Path $sdk (Join-Path "platform-tools" "adb"))
        }
    }
    $localApp = [Environment]::GetEnvironmentVariable("LOCALAPPDATA")
    if (-not [string]::IsNullOrWhiteSpace($localApp)) {
        $candidates += (Join-Path $localApp (Join-Path "Android" (Join-Path "Sdk" (Join-Path "platform-tools" "adb.exe"))))
    }
    $userProfile = [Environment]::GetEnvironmentVariable("USERPROFILE")
    if (-not [string]::IsNullOrWhiteSpace($userProfile)) {
        $candidates += (Join-Path $userProfile (Join-Path "AppData" (Join-Path "Local" (Join-Path "Android" (Join-Path "Sdk" (Join-Path "platform-tools" "adb.exe"))))))
    }
    foreach ($cand in $candidates) {
        if (Test-Path -LiteralPath $cand) {
            return (Resolve-Path -LiteralPath $cand).Path
        }
    }
    return ""
}

function Resolve-BuildTool {
    param([string]$ToolName, [string]$AdbResolved, [string]$ExplicitPath)
    if (-not [string]::IsNullOrWhiteSpace($ExplicitPath)) {
        if (Test-Path -LiteralPath $ExplicitPath) {
            return (Resolve-Path -LiteralPath $ExplicitPath).Path
        }
        throw "指定的 -Aapt2Path 不存在：$ExplicitPath"
    }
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
    param([string]$AdbExe, [string]$TargetPath)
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

function Format-And-ValidateComponent {
    param([string]$Pkg, [string]$Activity)
    if ([string]::IsNullOrWhiteSpace($Pkg) -or [string]::IsNullOrWhiteSpace($Activity)) {
        throw "启动组件参数为空（pkg='$Pkg', activity='$Activity'）"
    }
    $cleanAct = $Activity.Trim()
    if ($cleanAct.Contains("/")) {
        $comp = $cleanAct
    } else {
        # 无论 .MainActivity 还是 com.ootd.ai.MainActivity，统一正确拼接为 package/activity
        $comp = "$Pkg/$cleanAct"
    }
    if ($comp -notmatch '^[A-Za-z0-9_.]+\/[A-Za-z0-9_.$]+$') {
        throw "启动组件格式非法：$comp"
    }
    return $comp
}

function Get-ValidAppPid {
    param([string]$AdbExe, [string]$Pkg)
    $res = Invoke-Adb -AdbExe $AdbExe -UseSerial -ArgsList @("shell", "pidof", $Pkg) -AllowFailure
    if ($res.ExitCode -ne 0) {
        return ""
    }
    $trimmed = $res.Text.Trim()
    if ($trimmed -match '^(\d+)(\s+\d+)*$') {
        return $Matches[1]
    }
    return ""
}

try {
    Write-Output "=== 1. 自动发现 ADB ==="
    $adbExe = Resolve-AdbExecutable
    if ([string]::IsNullOrWhiteSpace($adbExe)) {
        Stop-WithResult -Status "BLOCKED" -ExitCode 2 -Step "locate_adb" -Reason "未在 PATH 或 Android SDK platform-tools 中找到 adb 可执行文件"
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
        Stop-WithResult -Status "BLOCKED" -ExitCode 2 -Step "device_check" -Reason $reason
    }
    if ([string]::IsNullOrWhiteSpace($Serial)) {
        if ($ready.Count -gt 1) {
            Stop-WithResult -Status "FAIL" -ExitCode 3 -Step "device_check" -Reason "检测到多台在线设备 ($($ready -join ', '))，请通过 -Serial 指定目标设备"
        }
        $Serial = $ready[0]
    } elseif ($ready -notcontains $Serial) {
        Stop-WithResult -Status "BLOCKED" -ExitCode 2 -Step "device_check" -Reason "指定设备 $Serial 不在在线列表 ($($ready -join ', '))"
    }
    Add-StepResult "device_check" "PASS" "目标设备在线：$Serial"

    Write-Output "=== 3. 校验 APK 摘要、包名与入口 Activity ==="
    if (-not (Test-Path -LiteralPath $ApkPath)) {
        throw "APK 不存在：$ApkPath"
    }
    $resolvedApk = (Resolve-Path -LiteralPath $ApkPath).Path
    $apkItem = Get-Item -LiteralPath $resolvedApk
    $apkHash = (Get-FileHash -LiteralPath $resolvedApk -Algorithm SHA256).Hash
    $ApkMeta = [ordered]@{
        path         = $resolvedApk
        bytes        = $apkItem.Length
        sha256       = $apkHash
        detected_pkg = $PkgName
        activity     = $MainActivity
        pkg_verified = $false
    }
    $aapt2 = Resolve-BuildTool -ToolName "aapt2" -AdbResolved $adbExe -ExplicitPath $Aapt2Path
    if ($aapt2) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $badging = & $aapt2 dump badging $resolvedApk 2>&1
        $badCode = $LASTEXITCODE
        $ErrorActionPreference = $prevPref
        if ($badCode -ne 0) {
            throw "aapt2 解析 APK 失败 (exit=$badCode)"
        }
        $badLines = @($badging | ForEach-Object { [string]$_ })
        $pkgMatch = ($badLines | Select-String -Pattern "package:\s+name='([^']+)'" | Select-Object -First 1)
        if ($pkgMatch) {
            $detected = $pkgMatch.Matches[0].Groups[1].Value
            $ApkMeta.detected_pkg = $detected
            $ApkMeta.pkg_verified = $true
            if ($detected -ne $PkgName) {
                throw "APK 包名 ($detected) 与参数 -PkgName ($PkgName) 不一致"
            }
        }
        $actMatch = ($badLines | Select-String -Pattern "launchable-activity:\s+name='([^']+)'" | Select-Object -First 1)
        if ($actMatch -and [string]::IsNullOrWhiteSpace($MainActivity)) {
            $MainActivity = $actMatch.Matches[0].Groups[1].Value
            $ApkMeta.activity = $MainActivity
        }
    }
    Add-StepResult "apk_verify" "PASS" "bytes=$($apkItem.Length) sha256=$($apkHash.Substring(0, 12))... pkg=$($ApkMeta.detected_pkg) verified=$($ApkMeta.pkg_verified)"

    Write-Output "=== 4. 采集设备属性 ==="
    foreach ($p in @("ro.product.manufacturer", "ro.product.model", "ro.product.device", "ro.build.version.release", "ro.build.version.sdk", "ro.board.platform")) {
        $pr = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "getprop", $p)
        $DeviceMeta[$p] = ($pr.Text).Trim()
    }
    $infoLines = @("=== Device & APK Info ($RunStartedAt) ===", "SERIAL = $Serial", "MODE = $Mode")
    foreach ($k in $DeviceMeta.Keys) { $infoLines += "$k = $($DeviceMeta[$k])" }
    $infoLines += "APK_PATH = $resolvedApk"
    $infoLines += "APK_BYTES = $($apkItem.Length)"
    $infoLines += "APK_SHA256 = $apkHash"
    $infoLines += "API_BASE_URL = $ApiBaseUrl (source=cli_parameter_unverified_in_apk)"
    $infoLines | Set-Content -Path (Join-Path $OutDir "device_info.txt") -Encoding UTF8
    Add-StepResult "device_info" "PASS" "$($DeviceMeta['ro.product.manufacturer']) $($DeviceMeta['ro.product.model'])"

    Write-Output "=== 5. 检查后端健康状态与 adb reverse（mode=$Mode） ==="
    if ($Mode -eq "offline") {
        $ApiMeta.host_health_status = "SKIPPED_OFFLINE_MODE"
        $ApiMeta.reverse_status = "SKIPPED_OFFLINE_MODE"
        $ApiMeta.device_reachability_status = "SKIPPED_OFFLINE_MODE"
        Add-StepResult "api_check" "PASS" "离线展示模式（不验证联网接口，不可冒充完整联网验收）"
    } else {
        $uri = [Uri]$ApiBaseUrl
        $isLocal = ($uri.Host -eq "127.0.0.1" -or $uri.Host -eq "localhost")
        $healthUrl = ($ApiBaseUrl.TrimEnd("/")) + "/health"
        try {
            $hResp = Invoke-WebRequest -Uri $healthUrl -TimeoutSec 5 -UseBasicParsing -ErrorAction Stop
            if ($hResp.StatusCode -lt 200 -or $hResp.StatusCode -ge 300) {
                $ApiMeta.host_health_status = "HTTP_$($hResp.StatusCode)"
                Stop-WithResult -Status "BLOCKED" -ExitCode 2 -Step "api_health" -Reason "本机后端健康检查返回非 2xx：$($ApiMeta.host_health_status)（$healthUrl）"
            }
            $ApiMeta.host_health_status = "HTTP_$($hResp.StatusCode)"
        } catch {
            $ApiMeta.host_health_status = "UNREACHABLE"
            Stop-WithResult -Status "BLOCKED" -ExitCode 2 -Step "api_health" -Reason "联网验收模式下后端不可达：$healthUrl（如仅做离线演示请显式传 -Mode offline）"
        }

        if ($isLocal) {
            $port = if ($uri.IsDefaultPort) { if ($uri.Scheme -eq "https") { 443 } else { 80 } } else { $uri.Port }
            [void](Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("reverse", "tcp:$port", "tcp:$port"))
            $revList = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("reverse", "--list")
            if ($revList.Text -notmatch "tcp:$port\s+tcp:$port") {
                throw "adb reverse --list 未确认 tcp:$port 端口映射：$($revList.Text)"
            }
            $ApiMeta.reverse_status = "VERIFIED_tcp:$port"
            # 进一步检查设备侧是否真正可达（区分「无探测工具」与「明确连接失败」）
            $probe = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "sh", "-c", "if command -v curl >/dev/null 2>&1; then curl -sf --max-time 3 '$healthUrl' >/dev/null && echo PROBE_OK || echo PROBE_FAIL; else echo PROBE_NO_TOOL; fi") -AllowFailure
            if ($probe.Text -match "PROBE_OK") {
                $ApiMeta.device_reachability_status = "VERIFIED_HTTP_OK"
            } elseif ($probe.Text -match "PROBE_FAIL") {
                $ApiMeta.device_reachability_status = "FAILED"
                throw "本机后端可达且 reverse 已配置，但设备侧访问 $healthUrl 失败"
            } else {
                $ApiMeta.device_reachability_status = "UNVERIFIED_NO_DEVICE_TOOL"
            }
            Add-StepResult "api_check" "PASS" "host=$($ApiMeta.host_health_status) reverse=$($ApiMeta.reverse_status) device=$($ApiMeta.device_reachability_status)（注：API 地址来自 CLI 参数，未从 APK 反编译核实）"
        } else {
            $ApiMeta.reverse_status = "NOT_NEEDED"
            $ApiMeta.device_reachability_status = "UNVERIFIED_NON_LOCAL"
            Add-StepResult "api_check" "PASS" "host=$($ApiMeta.host_health_status) 非 localhost 跳过 reverse（注：设备侧真实网络连通性仍需人工确认）"
        }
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
            $MainActivity = $actLine.Trim()
        } else {
            $MainActivity = ".MainActivity"
        }
        $ApkMeta.activity = $MainActivity
    }
    $component = Format-And-ValidateComponent -Pkg $PkgName -Activity $MainActivity

    Write-Output "=== 7. 冷启动与进程存活检查（不清空全局 logcat） ==="
    [void](Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "am", "force-stop", $PkgName))
    Start-Sleep -Milliseconds 300
    $pidBefore = Get-ValidAppPid -AdbExe $adbExe -Pkg $PkgName
    if ($pidBefore) {
        throw "force-stop 后进程仍存活 (PID=$pidBefore)，无法保证冷启动准确性"
    }
    $devTimeRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "date", "+%m-%d %H:%M:%S.000") -AllowFailure
    $logSince = $devTimeRes.Text.Trim()
    if (-not $logSince -or $logSince -notmatch '^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}') {
        $logSince = (Get-Date).AddMinutes(-1).ToString("MM-dd HH:mm:ss.000")
    }

    $launchRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "am", "start", "-W", "-n", $component)
    $launchRes.Lines | Set-Content -Path (Join-Path $OutDir "cold_start.txt") -Encoding UTF8
    if ($launchRes.Text -match '(?i)(Error:|Error type|Exception|does not exist|unable to resolve)') {
        throw "am start 启动失败：$($launchRes.Text)"
    }
    if ($launchRes.Text -notmatch '(?i)(Status:\s*ok|\bComplete\b)') {
        throw "am start 未确认启动完成：$($launchRes.Text)"
    }

    # 在超时窗口内轮询有效数字 PID；无有效 PID 立即失败并停止后续采样
    $appPid = ""
    $deadline = (Get-Date).AddSeconds([Math]::Max(1, $StartupTimeoutSec))
    do {
        $appPid = Get-ValidAppPid -AdbExe $adbExe -Pkg $PkgName
        if ($appPid) { break }
        Start-Sleep -Milliseconds 250
    } while ((Get-Date) -lt $deadline)
    if (-not $appPid) {
        throw "应用启动后 ${StartupTimeoutSec}s 内未获取到有效 PID，停止后续采样"
    }

    # 启动后短时稳定性检查（防止闪退误判为成功）
    if ($StabilityCheckMs -gt 0) {
        Start-Sleep -Milliseconds $StabilityCheckMs
        $pidStable = Get-ValidAppPid -AdbExe $adbExe -Pkg $PkgName
        if (-not $pidStable) {
            throw "应用启动后发生闪退/立即退出（初始 PID=$appPid 已消失）"
        }
        $appPid = $pidStable
    }

    $shot1Bytes = Save-AdbScreenshotBinary -AdbExe $adbExe -TargetPath (Join-Path $OutDir "01_cold_start.png")
    Add-StepResult "cold_start" "PASS" "component=$component pid=$appPid shot1=${shot1Bytes}B"

    Write-Output "=== 8. 初始内存与帧率采样（严格校验退出码与输出） ==="
    $memBefore = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "meminfo", $PkgName)
    if ($memBefore.Text -match '(?i)No process found' -or $memBefore.Text -notmatch '(?i)(TOTAL\s*PSS|TOTAL:|Applications Memory Usage)') {
        throw "初始 meminfo 输出无效：$($memBefore.Text)"
    }
    $memBefore.Lines | Set-Content -Path (Join-Path $OutDir "meminfo_before.txt") -Encoding UTF8

    $gfxReset = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "gfxinfo", $PkgName, "reset")
    if ($gfxReset.Text -match '(?i)No process found') {
        throw "gfxinfo reset 报告进程不存在：$($gfxReset.Text)"
    }

    if (-not $NonInteractive) {
        Write-Output ""
        Write-Output "请在手机上手动执行验收操作（完成后按回车继续采集）："
        Write-Output "  - 连续换装 30 次（覆盖 top-002/003、outer-001/002、bottom-001/002/003）"
        Write-Output "  - 体型切换 15 次（S/M/L/我的形象）与尺码切换 20 次（S/M/L/XL）"
        Write-Output "  - 核查 preset-l + bottom-001 裤腿、top-003 + bottom-003 腰带、top-002 腋下、暗调状态栏"
        [void](Read-Host "操作完成后按回车采集最终内存、帧率与脱敏日志")
        $EvidenceMeta.stress_test_completed = $true
        $EvidenceMeta.manual_visual_completed = $true
    } elseif ($ManualChecksCompleted) {
        $EvidenceMeta.stress_test_completed = $true
        $EvidenceMeta.manual_visual_completed = $true
    }

    $shot2Bytes = Save-AdbScreenshotBinary -AdbExe $adbExe -TargetPath (Join-Path $OutDir "02_after_stress.png")
    $memAfter = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "meminfo", $PkgName)
    if ($memAfter.Text -match '(?i)No process found' -or $memAfter.Text -notmatch '(?i)(TOTAL\s*PSS|TOTAL:|Applications Memory Usage)') {
        throw "最终 meminfo 输出无效：$($memAfter.Text)"
    }
    $memAfter.Lines | Set-Content -Path (Join-Path $OutDir "meminfo_after.txt") -Encoding UTF8

    $gfxAfter = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList @("shell", "dumpsys", "gfxinfo", $PkgName)
    if ($gfxAfter.Text -match '(?i)No process found' -or $gfxAfter.Text -notmatch '(?i)(Total frames rendered|Graphics info|Janky frames)') {
        throw "最终 gfxinfo 输出无效：$($gfxAfter.Text)"
    }
    $gfxAfter.Lines | Set-Content -Path (Join-Path $OutDir "gfxinfo_after.txt") -Encoding UTF8
    Add-StepResult "dumpsys_metrics" "PASS" "meminfo/gfxinfo 退出码均为 0 且指标有效；shot2=${shot2Bytes}B"

    Write-Output "=== 9. 仅按目标应用 PID 与时间范围采集脱敏 logcat（禁止全设备回退） ==="
    if ($appPid -notmatch '^\d+$') {
        throw "缺少有效应用 PID，禁止退化为全设备 logcat 采集"
    }
    $logArgs = @("logcat", "-d", "-v", "time", "-t", $logSince, "--pid", $appPid)
    $logRes = Invoke-Adb -AdbExe $adbExe -UseSerial -ArgsList $logArgs
    $tailLines = @($logRes.Lines)
    if ($tailLines.Count -gt $LogcatMaxLines) {
        $tailLines = $tailLines[($tailLines.Count - $LogcatMaxLines)..($tailLines.Count - 1)]
    }
    $redacted = Protect-LogText -Lines $tailLines
    $redacted | Set-Content -Path (Join-Path $OutDir "logcat_redacted.txt") -Encoding UTF8
    Add-StepResult "logcat_collect" "PASS" "pid=$appPid lines=$($redacted.Count) (redacted, no global clear)"

    $EvidenceMeta.auto_sampling_completed = $true

    if ($NonInteractive -and -not $ManualChecksCompleted) {
        Stop-WithResult -Status "PARTIAL" -ExitCode 4 -Step "final_verdict" -Reason "自动采样已通过，但非交互模式尚未完成连续换装压力测试与人工视觉验收"
    }
    if ($Mode -eq "offline") {
        Stop-WithResult -Status "PARTIAL" -ExitCode 4 -Step "final_verdict" -Reason "离线展示模式采样完成，未验证联网接口与实时适配，不等同于完整联网验收"
    }
    Stop-WithResult -Status "PASS" -ExitCode 0 -Step "final_verdict" -Reason "真机自动采样与人工核验全部完成"
} catch {
    $errMsg = $_.Exception.Message
    Stop-WithResult -Status "FAIL" -ExitCode 1 -Step "error" -Reason $errMsg
}
