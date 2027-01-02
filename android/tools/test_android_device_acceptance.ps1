# 衣序 OOTD AI — Android 真机验收脚本跨平台 18 组 Mock ADB 回归测试套件
# 兼容：Windows PowerShell 5.1 / PowerShell 7+ / Ubuntu Linux pwsh
# 用法：pwsh -NoProfile -File android/tools/test_android_device_acceptance.ps1 -OutRoot <dir>

param(
    [string]$OutRoot = "",
    [string]$TargetScript = ""
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($TargetScript)) {
    $TargetScript = Join-Path $PSScriptRoot "run_android_device_acceptance.ps1"
}
$TargetScript = (Resolve-Path -LiteralPath $TargetScript).Path

if ([string]::IsNullOrWhiteSpace($OutRoot)) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutRoot = Join-Path ([System.IO.Path]::GetTempPath()) "ootd_mock_adb_v2_$stamp"
}
New-Item -ItemType Directory -Force -Path $OutRoot | Out-Null

$IsWinEnv = ($PSVersionTable.PSVersion.Major -le 5) -or ($PSVersionTable.Platform -eq "Win32NT")
$PwshBin = if ($PSVersionTable.PSVersion.Major -le 5) { "powershell" } else { "pwsh" }

# 1. Parser 语法零错误门禁
$parserChecks = @()
foreach ($scriptToParse in @($TargetScript, $PSCommandPath)) {
    $errs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($scriptToParse, [ref]$null, [ref]$errs)
    $errCount = if ($errs) { $errs.Count } else { 0 }
    $parserChecks += [ordered]@{ file = (Split-Path -Leaf $scriptToParse); parse_errors = $errCount }
    if ($errCount -gt 0) {
        $detail = ($errs | ForEach-Object { "L$($_.Extent.StartLineNumber): $($_.Message)" }) -join "; "
        throw "PowerShell 解析错误 ($scriptToParse): $detail"
    }
}

# 2. 启动本地轻量 HTTP /health 服务（纯 .NET TcpListener，零外部依赖）
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$listener.Start()
$healthPort = ([System.Net.IPEndPoint]$listener.LocalEndpoint).Port

# 找到一个确定未监听的端口（先绑定再释放）
$deadListener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$deadListener.Start()
$deadPort = ([System.Net.IPEndPoint]$deadListener.LocalEndpoint).Port
$deadListener.Stop()

# 用后台 Runspace 响应 /health -> 200 OK
$rs = [runspacefactory]::CreateRunspace()
$rs.Open()
$psServer = [powershell]::Create()
$psServer.Runspace = $rs
[void]$psServer.AddScript({
    param($tcpListener)
    try {
        while ($true) {
            $client = $tcpListener.AcceptTcpClient()
            try {
                $stream = $client.GetStream()
                $buf = New-Object byte[] 1024
                $stream.ReadTimeout = 1000
                [void]$stream.Read($buf, 0, $buf.Length)
                $body = '{"status":"ok"}'
                $resp = "HTTP/1.1 200 OK`r`nContent-Type: application/json`r`nContent-Length: $($body.Length)`r`nConnection: close`r`n`r`n$body"
                $bytes = [System.Text.Encoding]::ASCII.GetBytes($resp)
                $stream.Write($bytes, 0, $bytes.Length)
                $stream.Flush()
            } catch {
            } finally {
                $client.Close()
            }
        }
    } catch {
    }
}).AddArgument($listener)
$serverAsync = $psServer.BeginInvoke()

# 3. 构造 ASCII 安全目录存放 mock 脚本与样本 PNG（中文/空格场景独立建目录）
$asciiToolDir = Join-Path ([System.IO.Path]::GetTempPath()) ("ootd_mock_bin_" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Force -Path $asciiToolDir | Out-Null

$pngPath = Join-Path $asciiToolDir "sample.png"
$pngB64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
[System.IO.File]::WriteAllBytes($pngPath, [Convert]::FromBase64String($pngB64))

$defaultApk = Join-Path $asciiToolDir "sample.apk"
[System.IO.File]::WriteAllBytes($defaultApk, [System.Text.Encoding]::ASCII.GetBytes("PKFAKEAPK"))

$mockAdbPs = Join-Path $asciiToolDir "mock_adb.ps1"
@'
$mode = $env:OOTD_MOCK_MODE
$invLog = $env:OOTD_MOCK_INV_LOG
$joined = $args -join " "
if ($invLog) {
    $line = "adb " + $joined
    [System.IO.File]::AppendAllText($invLog, $line + [Environment]::NewLine, [System.Text.Encoding]::UTF8)
}

if ($joined -eq "devices -l") {
    switch ($mode) {
        "no_device"    { Write-Output "List of devices attached"; exit 0 }
        "offline"      { Write-Output "List of devices attached"; Write-Output "DEV001 offline"; exit 0 }
        "unauthorized" { Write-Output "List of devices attached"; Write-Output "DEV001 unauthorized usb:1-1"; exit 0 }
        "multi"        { Write-Output "List of devices attached"; Write-Output "DEV001 device model:M1"; Write-Output "DEV002 device model:M2"; exit 0 }
        default        { Write-Output "List of devices attached"; Write-Output "DEV001 device model:25098PN5AC"; exit 0 }
    }
}
if ($joined -match "reverse tcp:(\d+) tcp:(\d+)") {
    if ($mode -eq "reverse_fail") { Write-Output "adb: error: cannot bind listener"; exit 1 }
    exit 0
}
if ($joined -match "reverse --list") {
    $p = $env:OOTD_MOCK_PORT
    if ($mode -eq "reverse_fail") { Write-Output ""; exit 0 }
    Write-Output "Usbfwd tcp:$p tcp:$p"
    exit 0
}
if ($joined -match "PROBE_OK") {
    Write-Output "PROBE_OK"
    exit 0
}
if ($joined -match "getprop") { Write-Output "MockProp"; exit 0 }
if ($joined -match "install -r") {
    if ($mode -eq "install_fail") { Write-Output "Failure [INSTALL_FAILED_USER_RESTRICTED]"; exit 0 }
    Write-Output "Success"
    exit 0
}
if ($joined -match "resolve-activity") {
    if ($mode -eq "full_activity") { Write-Output "com.ootd.ai/com.ootd.ai.MainActivity"; exit 0 }
    Write-Output "com.ootd.ai/.MainActivity"
    exit 0
}
if ($joined -match "am force-stop") { exit 0 }
if ($joined -match "pidof") {
    $stateFile = $env:OOTD_MOCK_PID_STATE
    $cnt = 0
    if ($stateFile -and (Test-Path -LiteralPath $stateFile)) {
        $cnt = [int]([System.IO.File]::ReadAllText($stateFile).Trim())
    }
    if ($stateFile) {
        [System.IO.File]::WriteAllText($stateFile, [string]($cnt + 1))
    }
    if ($cnt -eq 0) {
        # force-stop 后确认为空
        Write-Output ""
        exit 1
    }
    if ($mode -eq "no_pid") {
        Write-Output ""
        exit 1
    }
    if ($mode -eq "crash_after_start") {
        if ($cnt -eq 1) { Write-Output "4321"; exit 0 }
        Write-Output ""
        exit 1
    }
    Write-Output "4321"
    exit 0
}
if ($joined -match "shell date") { Write-Output "01-02 15:30:00.000"; exit 0 }
if ($joined -match "am start -W") {
    Write-Output "Starting: Intent { cmp=com.ootd.ai/.MainActivity }"
    Write-Output "Status: ok"
    Write-Output "TotalTime: 412"
    Write-Output "Complete"
    exit 0
}
if ($joined -match "exec-out screencap -p") {
    $b = [System.IO.File]::ReadAllBytes($env:OOTD_MOCK_PNG)
    $s = [Console]::OpenStandardOutput()
    $s.Write($b, 0, $b.Length)
    $s.Flush()
    exit 0
}
if ($joined -match "dumpsys meminfo") {
    if ($mode -eq "meminfo_fail") { Write-Output "Error: meminfo failed"; exit 1 }
    Write-Output "Applications Memory Usage (in Kilobytes):"
    Write-Output "TOTAL PSS: 123456"
    exit 0
}
if ($joined -match "dumpsys gfxinfo") {
    if ($joined -match "reset") { Write-Output "Graphics info reset"; exit 0 }
    if ($mode -eq "gfxinfo_fail") { Write-Output "Error: gfxinfo failed"; exit 1 }
    Write-Output "Total frames rendered: 120"
    Write-Output "Janky frames: 2 (1.67%)"
    exit 0
}
if ($joined -match "logcat") {
    if ($mode -eq "logcat_fail") { Write-Output "logcat: read failure"; exit 1 }
    Write-Output "01-02 15:30:01.000 I/Ootd: Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secretvalue"
    Write-Output "01-02 15:30:02.000 I/Ootd: api_key=sk-supersecret123456789 password=myPassWord1"
    Write-Output "01-02 15:30:03.000 I/Ootd: Cookie: session=abcdef123456"
    exit 0
}
exit 0
'@ | Set-Content -Path $mockAdbPs -Encoding UTF8

$mockAaptPs = Join-Path $asciiToolDir "mock_aapt2.ps1"
@'
$mode = $env:OOTD_MOCK_MODE
if ($mode -eq "pkg_mismatch") {
    Write-Output "package: name='com.evil.other' versionCode='1' versionName='1.0'"
    Write-Output "launchable-activity: name='com.evil.other.MainActivity'"
    exit 0
}
Write-Output "package: name='com.ootd.ai' versionCode='1' versionName='1.0'"
if ($mode -eq "full_activity") {
    Write-Output "launchable-activity: name='com.ootd.ai.MainActivity'"
} else {
    Write-Output "launchable-activity: name='com.ootd.ai.MainActivity'"
}
exit 0
'@ | Set-Content -Path $mockAaptPs -Encoding UTF8

if ($IsWinEnv) {
    $mockAdbExe = Join-Path $asciiToolDir "adb.cmd"
    "@echo off`r`n$PwshBin -NoProfile -ExecutionPolicy Bypass -File `"$mockAdbPs`" %*`r`n" | Set-Content -Path $mockAdbExe -Encoding ASCII
    $mockAaptExe = Join-Path $asciiToolDir "aapt2.cmd"
    "@echo off`r`n$PwshBin -NoProfile -ExecutionPolicy Bypass -File `"$mockAaptPs`" %*`r`n" | Set-Content -Path $mockAaptExe -Encoding ASCII
} else {
    $mockAdbExe = Join-Path $asciiToolDir "adb"
    "#!/usr/bin/env bash`nexec pwsh -NoProfile -File `"$mockAdbPs`" `"`$@`"`n" | Set-Content -Path $mockAdbExe -Encoding UTF8
    chmod +x $mockAdbExe
    $mockAaptExe = Join-Path $asciiToolDir "aapt2"
    "#!/usr/bin/env bash`nexec pwsh -NoProfile -File `"$mockAaptPs`" `"`$@`"`n" | Set-Content -Path $mockAaptExe -Encoding UTF8
    chmod +x $mockAaptExe
}

$scenarios = @(
    @{ Id = "01_no_device";             MockMode = "no_device";         ExpExit = 2; ExpStatus = "BLOCKED"; Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "02_offline";               MockMode = "offline";           ExpExit = 2; ExpStatus = "BLOCKED"; Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "03_unauthorized";          MockMode = "unauthorized";      ExpExit = 2; ExpStatus = "BLOCKED"; Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "04_multi_device";          MockMode = "multi";             ExpExit = 3; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "05_install_fail";          MockMode = "install_fail";      ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "06_pkg_mismatch";          MockMode = "pkg_mismatch";      ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "07_full_activity_name";    MockMode = "full_activity";     ExpExit = 0; ExpStatus = "PASS";    Port = $healthPort; Manual = $true;  ExtraCheck = "full_activity" },
    @{ Id = "08_backend_unreachable";   MockMode = "normal";            ExpExit = 2; ExpStatus = "BLOCKED"; Port = $deadPort;   Manual = $false; ExtraCheck = "none" },
    @{ Id = "09_reverse_fail";          MockMode = "reverse_fail";      ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "none" },
    @{ Id = "10_no_pid_after_start";    MockMode = "no_pid";            ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "no_logcat_no_dumpsys" },
    @{ Id = "11_crash_after_start";     MockMode = "crash_after_start"; ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $false; ExtraCheck = "no_logcat_no_dumpsys" },
    @{ Id = "12_gfxinfo_fail";          MockMode = "gfxinfo_fail";      ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $true;  ExtraCheck = "none" },
    @{ Id = "13_meminfo_fail";          MockMode = "meminfo_fail";      ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $true;  ExtraCheck = "none" },
    @{ Id = "14_logcat_fail";           MockMode = "logcat_fail";       ExpExit = 1; ExpStatus = "FAIL";    Port = $healthPort; Manual = $true;  ExtraCheck = "none" },
    @{ Id = "15_log_redaction";         MockMode = "normal";            ExpExit = 0; ExpStatus = "PASS";    Port = $healthPort; Manual = $true;  ExtraCheck = "redaction" },
    @{ Id = "16_chinese_and_space_path";MockMode = "normal";            ExpExit = 0; ExpStatus = "PASS";    Port = $healthPort; Manual = $true;  ExtraCheck = "png_magic" },
    @{ Id = "17_full_pass_with_manual"; MockMode = "normal";            ExpExit = 0; ExpStatus = "PASS";    Port = $healthPort; Manual = $true;  ExtraCheck = "png_magic" },
    @{ Id = "18_noninteractive_partial";MockMode = "normal";            ExpExit = 4; ExpStatus = "PARTIAL"; Port = $healthPort; Manual = $false; ExtraCheck = "partial_evidence" }
)

$allResults = New-Object System.Collections.ArrayList
$failedCount = 0

try {
    foreach ($sc in $scenarios) {
        $scId = $sc.Id
        $scDir = if ($scId -eq "16_chinese_and_space_path") {
            Join-Path $OutRoot "16 中文 空格 目录"
        } else {
            Join-Path $OutRoot $scId
        }
        New-Item -ItemType Directory -Force -Path $scDir | Out-Null

        $scApk = $defaultApk
        if ($scId -eq "16_chinese_and_space_path") {
            $apkSub = Join-Path $scDir "安装包 目录"
            New-Item -ItemType Directory -Force -Path $apkSub | Out-Null
            $scApk = Join-Path $apkSub "测试 包.apk"
            Copy-Item -Force -LiteralPath $defaultApk -Destination $scApk
        }

        $invLog = Join-Path $scDir "adb_invocations.log"
        if (Test-Path -LiteralPath $invLog) { Remove-Item -Force -LiteralPath $invLog }
        $pidState = Join-Path $asciiToolDir "pid_$scId.txt"
        if (Test-Path -LiteralPath $pidState) { Remove-Item -Force -LiteralPath $pidState }

        $env:OOTD_MOCK_MODE = $sc.MockMode
        $env:OOTD_MOCK_PORT = [string]$sc.Port
        $env:OOTD_MOCK_PNG = $pngPath
        $env:OOTD_MOCK_INV_LOG = $invLog
        $env:OOTD_MOCK_PID_STATE = $pidState

        $invokeArgs = @(
            "-NoProfile", "-File", $TargetScript,
            "-AdbPath", $mockAdbExe,
            "-Aapt2Path", $mockAaptExe,
            "-ApkPath", $scApk,
            "-OutDir", $scDir,
            "-ApiBaseUrl", "http://127.0.0.1:$($sc.Port)",
            "-Mode", "online",
            "-StartupTimeoutSec", "1",
            "-StabilityCheckMs", "100",
            "-NonInteractive"
        )
        if ($IsWinEnv) {
            $invokeArgs = @("-NoProfile", "-ExecutionPolicy", "Bypass") + $invokeArgs[1..($invokeArgs.Length - 1)]
        }
        if ($scId -eq "07_full_activity_name") {
            $invokeArgs += @("-MainActivity", "com.ootd.ai.MainActivity")
        }
        if ($sc.Manual) {
            $invokeArgs += "-ManualChecksCompleted"
        }

        $consolePath = Join-Path $scDir "console.log"
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        $consoleOut = & $PwshBin @invokeArgs 2>&1
        $actualExit = $LASTEXITCODE
        $ErrorActionPreference = $prevPref
        ($consoleOut | ForEach-Object { [string]$_ }) | Set-Content -Path $consolePath -Encoding UTF8
        [string]$actualExit | Set-Content -Path (Join-Path $scDir "actual_exit.txt") -Encoding UTF8

        $sumPath = Join-Path $scDir "acceptance_summary.json"
        $actualStatus = "MISSING_JSON"
        $sumObj = $null
        if (Test-Path -LiteralPath $sumPath) {
            $sumObj = Get-Content -LiteralPath $sumPath -Raw -Encoding UTF8 | ConvertFrom-Json
            $actualStatus = [string]$sumObj.overall_status
        }

        $invText = if (Test-Path -LiteralPath $invLog) { Get-Content -LiteralPath $invLog -Raw -Encoding UTF8 } else { "" }
        $extraOk = $true
        $extraNote = "ok"
        switch ($sc.ExtraCheck) {
            "full_activity" {
                $extraOk = ($invText -match "am start -W -n com\.ootd\.ai/com\.ootd\.ai\.MainActivity")
                $extraNote = if ($extraOk) { "component=com.ootd.ai/com.ootd.ai.MainActivity" } else { "missing expected full component in adb_invocations.log" }
            }
            "no_logcat_no_dumpsys" {
                $extraOk = ($invText -notmatch "logcat" -and $invText -notmatch "dumpsys")
                $extraNote = if ($extraOk) { "no logcat/dumpsys after failed start" } else { "unexpected logcat or dumpsys call!" }
            }
            "redaction" {
                $redFile = Join-Path $scDir "logcat_redacted.txt"
                $redTxt = if (Test-Path -LiteralPath $redFile) { Get-Content -LiteralPath $redFile -Raw -Encoding UTF8 } else { "" }
                $noLeak = ($redTxt -notmatch "secretvalue" -and $redTxt -notmatch "sk-supersecret" -and $redTxt -notmatch "myPassWord1" -and $redTxt -notmatch "abcdef123456")
                $hasPid = ($invText -match "--pid 4321")
                $noClear = ($invText -notmatch "logcat -c")
                $extraOk = ($noLeak -and $hasPid -and $noClear)
                $extraNote = "noLeak=$noLeak hasPid=$hasPid noClear=$noClear"
            }
            "png_magic" {
                $shot = Join-Path $scDir "01_cold_start.png"
                $b = if (Test-Path -LiteralPath $shot) { [System.IO.File]::ReadAllBytes($shot) } else { @() }
                $extraOk = ($b.Length -ge 8 -and $b[0] -eq 0x89 -and $b[1] -eq 0x50 -and $b[2] -eq 0x4E -and $b[3] -eq 0x47)
                $extraNote = "png_magic=$extraOk bytes=$($b.Length)"
            }
            "partial_evidence" {
                $ev = $sumObj.evidence
                $extraOk = ($null -ne $ev -and $ev.auto_sampling_completed -eq $true -and $ev.stress_test_completed -eq $false -and $ev.manual_visual_completed -eq $false)
                $extraNote = "auto=$($ev.auto_sampling_completed) stress=$($ev.stress_test_completed) manual=$($ev.manual_visual_completed)"
            }
        }

        $jsonExitMatch = ($null -ne $sumObj -and [int]$sumObj.exit_code -eq [int]$actualExit)
        $passed = ($actualExit -eq $sc.ExpExit) -and ($actualStatus -eq $sc.ExpStatus) -and $jsonExitMatch -and $extraOk
        if (-not $passed) { $failedCount++ }

        $scRecord = [ordered]@{
            id              = $scId
            expected_exit   = $sc.ExpExit
            actual_exit     = $actualExit
            expected_status = $sc.ExpStatus
            actual_status   = $actualStatus
            json_exit_match = $jsonExitMatch
            extra_ok        = $extraOk
            extra_note      = $extraNote
            passed          = $passed
            summary_json    = (Join-Path $scDir "acceptance_summary.json")
            summary_md      = (Join-Path $scDir "acceptance_summary.md")
            invocations_log = $invLog
        }
        ($scRecord | ConvertTo-Json -Depth 4) | Set-Content -Path (Join-Path $scDir "scenario_result.json") -Encoding UTF8
        [void]$allResults.Add($scRecord)
        $badge = if ($passed) { "PASS" } else { "FAIL" }
        Write-Output "[$badge] $scId | exit=$actualExit (exp $($sc.ExpExit)) | status=$actualStatus (exp $($sc.ExpStatus)) | $extraNote"
    }
} finally {
    try { $listener.Stop() } catch {}
    try { $psServer.Dispose() } catch {}
    try { $rs.Close(); $rs.Dispose() } catch {}
    Remove-Item -Recurse -Force -LiteralPath $asciiToolDir -ErrorAction SilentlyContinue
}

# 汇总报告 100% 由各场景原始 JSON 与实际退出码自动聚合生成
$passCount = @($allResults | Where-Object { $_.passed }).Count
$reportObj = [ordered]@{
    generated_at  = (Get-Date -Format "yyyy-MM-ddTHH:mm:sszzz")
    target_script = $TargetScript
    platform      = [string]$PSVersionTable.PSVersion
    parser_checks = $parserChecks
    total         = $allResults.Count
    passed        = $passCount
    failed        = $failedCount
    scenarios     = $allResults
}
($reportObj | ConvertTo-Json -Depth 6) | Set-Content -Path (Join-Path $OutRoot "summary_report.json") -Encoding UTF8

$mdLines = New-Object System.Collections.ArrayList
[void]$mdLines.Add("# Android 真机验收脚本 18 组 Mock ADB 自动汇总报告")
[void]$mdLines.Add("")
[void]$mdLines.Add("- 生成时间：$($reportObj.generated_at)")
[void]$mdLines.Add("- PowerShell 版本：``$($reportObj.platform)``")
[void]$mdLines.Add("- 解析错误：``0``")
[void]$mdLines.Add("- 结果：**``$passCount / $($allResults.Count) PASS``**（失败：``$failedCount``）")
[void]$mdLines.Add("")
[void]$mdLines.Add("| 场景 | 预期 (exit/status) | 实际 (exit/status) | 附加断言 | 结论 |")
[void]$mdLines.Add("| --- | :---: | :---: | --- | :---: |")
foreach ($r in $allResults) {
    $verdict = if ($r.passed) { "PASS" } else { "FAIL" }
    [void]$mdLines.Add("| ``$($r.id)`` | $($r.expected_exit) / ``$($r.expected_status)`` | $($r.actual_exit) / ``$($r.actual_status)`` | $($r.extra_note) | **$verdict** |")
}
$mdLines | Set-Content -Path (Join-Path $OutRoot "summary_report.md") -Encoding UTF8

Write-Output "SUMMARY: $passCount/$($allResults.Count) PASS (failed=$failedCount) => $OutRoot"
if ($failedCount -gt 0) { exit 1 }
exit 0
