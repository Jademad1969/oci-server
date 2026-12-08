<#
.SYNOPSIS
    Auto-updates the 4 reference Markdown files in docs/ and cross-checks local DB if Docker is running.
.DESCRIPTION
    Updates the <!-- AUTO-GEN:...:START --> ... <!-- AUTO-GEN:...:END --> blocks inside:
      1. docs/PROJECT_FILES.md
      2. docs/DATABASE_SCHEMA.md
      3. docs/UI_SCREENS.md
      4. docs/TERMINAL_COMMANDS.md
    Preserves all manual Arabic descriptions outside the AUTO-GEN markers.
#>
[CmdletBinding()]
param(
    [string]$DbContainer = "dic_db_test",
    [string]$DbUser = "dic_admin",
    [string]$DbName = "dic_donor_test"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$Utf8NoBom = New-Object System.Text.UTF8Encoding $false
$NowStr = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

function Read-Utf8([string]$Path) {
    return [System.IO.File]::ReadAllText($Path, [System.Text.Encoding]::UTF8)
}

function Write-Utf8([string]$Path, [string]$Text) {
    [System.IO.File]::WriteAllText($Path, $Text, $Utf8NoBom)
}

function Update-AutoGenSection {
    param(
        [string]$FilePath,
        [string]$Tag,
        [string]$NewBody
    )
    if (-not (Test-Path $FilePath)) {
        throw "Reference file not found: $FilePath"
    }
    $content = Read-Utf8 $FilePath
    $startMarker = "<!-- AUTO-GEN:${Tag}:START -->"
    $endMarker   = "<!-- AUTO-GEN:${Tag}:END -->"
    $pattern = [regex]::Escape($startMarker) + "[\s\S]*?" + [regex]::Escape($endMarker)
    $replacement = "$startMarker`r`n$NewBody`r`n$endMarker"
    if ([regex]::IsMatch($content, $pattern)) {
        $updated = [regex]::Replace($content, $pattern, { param($m) $replacement }, 1)
    } else {
        $updated = $content.TrimEnd() + "`r`n`r`n$replacement`r`n"
    }
    Write-Utf8 $FilePath $updated
}

function Format-Size([long]$Bytes) {
    if ($Bytes -ge 1MB) { return "{0:N2} MB" -f ($Bytes / 1MB) }
    if ($Bytes -ge 1KB) { return "{0:N1} KB" -f ($Bytes / 1KB) }
    return "$Bytes B"
}

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  DIC ERP — Updating Reference Docs (docs/*.md)" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

# -----------------------------------------------------------------------------
# 1. Scan Project Files & Update docs/PROJECT_FILES.md
# -----------------------------------------------------------------------------
Write-Host "[1/4] Scanning project files..." -ForegroundColor Yellow

$trackedSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
$gitFiles = git ls-files 2>$null
if ($LASTEXITCODE -eq 0) {
    foreach ($gf in $gitFiles) {
        if ($gf) { [void]$trackedSet.Add(($gf -replace '/', '\')) }
    }
}

$allFiles = Get-ChildItem -Path $RepoRoot -Recurse -File | Where-Object {
    $_.FullName -notmatch '\\(\.git|__pycache__|\.impeccable\\shots)\\'
} | Sort-Object FullName

$nameGroups = @{}
foreach ($f in $allFiles) {
    if (-not $nameGroups.ContainsKey($f.Name)) { $nameGroups[$f.Name] = @() }
    $nameGroups[$f.Name] += $f.FullName.Substring($RepoRoot.Length + 1)
}
$dupNames = $nameGroups.Keys | Where-Object { $nameGroups[$_].Count -gt 1 } | Sort-Object

# Check known parent-dir ssh key duplicate
$parentDriveKey = Join-Path (Split-Path -Parent $RepoRoot) "ssh-key-2026-11-14.key"
$extraDupNotes = @()
if ((Test-Path $parentDriveKey) -and (Test-Path (Join-Path $RepoRoot "ssh-key-2026-11-14.key"))) {
    $extraDupNotes += "- ``ssh-key-2026-11-14.key`` موجودة في مسارين: ``d:\dic_erp\ssh-key-2026-11-14.key`` و ``$parentDriveKey``."
}

# Check duplicate migration prefixes
$migFiles = Get-ChildItem (Join-Path $RepoRoot "migrations\*.sql") -ErrorAction SilentlyContinue | Sort-Object Name
$migPrefixes = @{}
foreach ($mf in $migFiles) {
    if ($mf.Name -match '^(\d+)_') {
        $p = $Matches[1]
        if (-not $migPrefixes.ContainsKey($p)) { $migPrefixes[$p] = @() }
        $migPrefixes[$p] += $mf.Name
    }
}
foreach ($p in ($migPrefixes.Keys | Sort-Object)) {
    if ($migPrefixes[$p].Count -gt 1) {
        $extraDupNotes += "- تكرار رقم التهجير ``${p}_`` في مجلد ``migrations/``: " + (($migPrefixes[$p] | ForEach-Object { "``$_``" }) -join " ، ")
    }
}

$sbFiles = New-Object System.Text.StringBuilder
[void]$sbFiles.AppendLine("## 8. الجرد الآلي المحدّث لملفات المشروع (Auto-Generated Inventory)")
[void]$sbFiles.AppendLine("")
[void]$sbFiles.AppendLine("> **آخر تحديث آلي:** ``$NowStr`` | **إجمالي الملفات المرصودة:** ``$($allFiles.Count)`` | **الملفات المرفوعة في Git:** ``$($trackedSet.Count)``")
[void]$sbFiles.AppendLine("")
if ($dupNames.Count -gt 0 -or $extraDupNotes.Count -gt 0) {
    [void]$sbFiles.AppendLine("### تنبيهات التكرار المرصودة آلياً:")
    foreach ($dn in $dupNames) {
        [void]$sbFiles.AppendLine("- الاسم ``$dn`` مكرر في: " + (($nameGroups[$dn] | ForEach-Object { "``$_``" }) -join " ، "))
    }
    foreach ($note in $extraDupNotes) {
        [void]$sbFiles.AppendLine($note)
    }
    [void]$sbFiles.AppendLine("")
}
[void]$sbFiles.AppendLine("| المسار النسبي | الحجم | آخر تعديل | الحالة في Git |")
[void]$sbFiles.AppendLine("|---|---:|---|---|")
foreach ($f in $allFiles) {
    $rel = $f.FullName.Substring($RepoRoot.Length + 1)
    $relUnix = $rel -replace '\\', '/'
    $sz = Format-Size $f.Length
    $dt = $f.LastWriteTime.ToString("yyyy-MM-dd HH:mm")
    $gitState = if ($trackedSet.Contains($rel)) { "Tracked" } else { "Local / Ignored" }
    [void]$sbFiles.AppendLine("| ``$relUnix`` | $sz | $dt | $gitState |")
}

Update-AutoGenSection -FilePath (Join-Path $RepoRoot "docs\PROJECT_FILES.md") -Tag "FILES_INVENTORY" -NewBody $sbFiles.ToString().TrimEnd()

# -----------------------------------------------------------------------------
# 2. Scan SQL + Migrations & Compare with Local Docker DB (if running)
# -----------------------------------------------------------------------------
Write-Host "[2/4] Scanning SQL & migrations (and checking local Docker DB)..." -ForegroundColor Yellow

$sqlSources = @()
$sqlSources += Get-ChildItem (Join-Path $RepoRoot "sql\*.sql") -ErrorAction SilentlyContinue | Sort-Object Name
$sqlSources += Get-ChildItem (Join-Path $RepoRoot "migrations\*.sql") -ErrorAction SilentlyContinue | Sort-Object Name

$codeTables = New-Object 'System.Collections.Generic.SortedDictionary[string,string]'
$codeViews  = New-Object 'System.Collections.Generic.SortedDictionary[string,string]'
$codeProcs  = New-Object 'System.Collections.Generic.SortedDictionary[string,string]'

foreach ($sf in $sqlSources) {
    $text = Read-Utf8 $sf.FullName
    $relPath = $sf.FullName.Substring($RepoRoot.Length + 1) -replace '\\', '/'
    foreach ($m in [regex]::Matches($text, '(?im)^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:public\.)?([a-zA-Z_][a-zA-Z0-9_]*)')) {
        $t = $m.Groups[1].Value.ToLowerInvariant()
        if (-not $codeTables.ContainsKey($t)) { $codeTables[$t] = $relPath }
    }
    foreach ($m in [regex]::Matches($text, '(?im)^\s*CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+(?:public\.)?([a-zA-Z_][a-zA-Z0-9_]*)')) {
        $v = $m.Groups[1].Value.ToLowerInvariant()
        $codeViews[$v] = $relPath
    }
    foreach ($m in [regex]::Matches($text, '(?im)^\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:FUNCTION|PROCEDURE)\s+(?:public\.)?([a-zA-Z_][a-zA-Z0-9_]*)')) {
        $p = $m.Groups[1].Value.ToLowerInvariant()
        $codeProcs[$p] = $relPath
    }
}

$sbDb = New-Object System.Text.StringBuilder
[void]$sbDb.AppendLine("## 8. تقرير المطابقة الآلية لقاعدة البيانات (Auto-Generated DB Sync Check)")
[void]$sbDb.AppendLine("")
[void]$sbDb.AppendLine("> **آخر تحديث آلي:** ``$NowStr`` | **جداول الكود/التهجير:** ``$($codeTables.Count)`` | **العروض (Views):** ``$($codeViews.Count)`` | **الدوال والإجراءات:** ``$($codeProcs.Count)``")
[void]$sbDb.AppendLine("")

$dockerRunning = $false
try {
    $runningName = docker ps --filter "name=^${DbContainer}$" --format "{{.Names}}" 2>$null
    if ($LASTEXITCODE -eq 0 -and ($runningName -match "^${DbContainer}$")) {
        $dockerRunning = $true
    }
} catch {
    $dockerRunning = $false
}

if ($dockerRunning) {
    Write-Host "   -> Connected to live local container '$DbContainer' ($DbName)." -ForegroundColor Green
    $liveTablesRaw = docker exec $DbContainer psql -U $DbUser -d $DbName -tAc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename;" 2>$null
    $liveViewsRaw  = docker exec $DbContainer psql -U $DbUser -d $DbName -tAc "SELECT viewname FROM pg_views WHERE schemaname='public' ORDER BY viewname;" 2>$null
    $liveMigRaw    = docker exec $DbContainer psql -U $DbUser -d $DbName -tAc "SELECT filename FROM schema_migrations ORDER BY id;" 2>$null
    $liveCountsRaw = docker exec $DbContainer psql -U $DbUser -d $DbName -tAc "SELECT relname || '|' || n_live_tup FROM pg_stat_user_tables ORDER BY relname;" 2>$null

    $liveTables = @($liveTablesRaw | Where-Object { $_.Trim() -ne "" } | ForEach-Object { $_.Trim().ToLowerInvariant() })
    $liveViews  = @($liveViewsRaw  | Where-Object { $_.Trim() -ne "" } | ForEach-Object { $_.Trim().ToLowerInvariant() })
    $appliedMigs = @($liveMigRaw   | Where-Object { $_.Trim() -ne "" } | ForEach-Object { $_.Trim() })

    $missingInDb   = @($codeTables.Keys | Where-Object { $liveTables -notcontains $_ })
    $extraInDb     = @($liveTables      | Where-Object { -not $codeTables.ContainsKey($_) })
    $allMigNames   = @($migFiles | Where-Object { $_.Name -ne "000_init_migrations_table.sql" } | ForEach-Object { $_.Name })
    $pendingMigs   = @($allMigNames | Where-Object { $appliedMigs -notcontains $_ })

    [void]$sbDb.AppendLine("- **حالة الاتصال بقاعدة البيانات المحلية (``$DbContainer / $DbName``):** متصلة ومطابقة حياً.")
    [void]$sbDb.AppendLine("- **جداول القاعدة الفعلية:** ``$($liveTables.Count)`` | **العروض الفعلية:** ``$($liveViews.Count)`` | **ملفات Migration المطبقة:** ``$($appliedMigs.Count)``")
    [void]$sbDb.AppendLine("- **جداول في الكود وغير موجودة محلياً:** " + $(if ($missingInDb.Count -eq 0) { "لا يوجد (مطابق 100%)." } else { ($missingInDb | ForEach-Object { "``$_``" }) -join " ، " }))
    [void]$sbDb.AppendLine("- **جداول موجودة محلياً وغير موثقة في sql/migrations:** " + $(if ($extraInDb.Count -eq 0) { "لا يوجد (مطابق 100%)." } else { ($extraInDb | ForEach-Object { "``$_``" }) -join " ، " }))
    [void]$sbDb.AppendLine("- **ملفات Migration بانتظار التطبيق محلياً:** " + $(if ($pendingMigs.Count -eq 0) { "لا يوجد (الكل مطبق)." } else { ($pendingMigs | ForEach-Object { "``$_``" }) -join " ، " }))
    [void]$sbDb.AppendLine("")
    [void]$sbDb.AppendLine("### إحصاءات الجداول الفعلية محلياً (Row Estimates)")
    [void]$sbDb.AppendLine("| الجدول | المصدر الأول في الكود | عدد الصفوف التقريبي |")
    [void]$sbDb.AppendLine("|---|---|---:|")
    $countMap = @{}
    foreach ($line in $liveCountsRaw) {
        if ($line -match '^([^|]+)\|(\d+)$') { $countMap[$Matches[1].Trim().ToLowerInvariant()] = $Matches[2].Trim() }
    }
    foreach ($t in $liveTables) {
        $src = if ($codeTables.ContainsKey($t)) { "``$($codeTables[$t])``" } else { "_غير موجود في sql/migrations_" }
        $cnt = if ($countMap.ContainsKey($t)) { $countMap[$t] } else { "0" }
        [void]$sbDb.AppendLine("| ``$t`` | $src | $cnt |")
    }
} else {
    Write-Host "   -> Local Docker container '$DbContainer' is not running. Using SQL/migrations & backup comparison." -ForegroundColor DarkYellow
    [void]$sbDb.AppendLine("- **حالة الاتصال بقاعدة البيانات المحلية (``$DbContainer``):** حاوية Docker متوقفة حالياً — تمت المطابقة مع ملفات ``sql/`` و ``migrations/``.")
    [void]$sbDb.AppendLine("- لتفعيل المطابقة الحية مع PostgreSQL المحلية، شغّل Docker ثم نفّذ: ``powershell -ExecutionPolicy Bypass -File .\scripts\update_docs.ps1``.")
    [void]$sbDb.AppendLine("")
    [void]$sbDb.AppendLine("### فهرس الجداول المستخرج آلياً من ``sql/`` و ``migrations/`` ($($codeTables.Count) جدولاً)")
    [void]$sbDb.AppendLine("| الجدول | ملف التعريف |")
    [void]$sbDb.AppendLine("|---|---|")
    foreach ($t in $codeTables.Keys) {
        [void]$sbDb.AppendLine("| ``$t`` | ``$($codeTables[$t])`` |")
    }
}

Update-AutoGenSection -FilePath (Join-Path $RepoRoot "docs\DATABASE_SCHEMA.md") -Tag "DB_SYNC" -NewBody $sbDb.ToString().TrimEnd()

# -----------------------------------------------------------------------------
# 3. Scan Routes & Templates -> docs/UI_SCREENS.md
# -----------------------------------------------------------------------------
Write-Host "[3/4] Scanning FastAPI routes and HTML templates..." -ForegroundColor Yellow

$mainLines = [System.IO.File]::ReadAllLines((Join-Path $RepoRoot "app\main.py"), [System.Text.Encoding]::UTF8)
$htmlRoutes = @()
$apiRoutes  = @()
$referencedTemplates = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)

for ($i = 0; $i -lt $mainLines.Length; $i++) {
    $line = $mainLines[$i]
    if ($line -match '^\s*@app\.(get|post|put|delete|patch)\(\s*"([^"]+)"(.*)$') {
        $method = $Matches[1].ToUpperInvariant()
        $route  = $Matches[2]
        $extra  = $Matches[3]
        $tpl = ""
        for ($j = $i + 1; $j -lt [Math]::Min($i + 15, $mainLines.Length); $j++) {
            if ($mainLines[$j] -match '^\s*@app\.') { break }
            if ($mainLines[$j] -match 'TemplateResponse\(\s*"([^"]+)"') {
                $tpl = $Matches[1]
                [void]$referencedTemplates.Add($tpl)
                break
            }
        }
        if ($extra -match 'HTMLResponse' -or $tpl -ne "" -or $route -eq "/logout") {
            $htmlRoutes += [PSCustomObject]@{ Line = ($i + 1); Method = $method; Route = $route; Template = $tpl }
        } else {
            $apiRoutes += [PSCustomObject]@{ Line = ($i + 1); Method = $method; Route = $route }
        }
    }
}

$diskTemplates = Get-ChildItem (Join-Path $RepoRoot "app\templates\*.html") | Select-Object -ExpandProperty Name | Sort-Object
$missingTemplates = @($referencedTemplates | Where-Object { $diskTemplates -notcontains $_ } | Sort-Object)
$unreferencedTemplates = @($diskTemplates | Where-Object { -not $referencedTemplates.Contains($_) } | Sort-Object)

$sbUi = New-Object System.Text.StringBuilder
[void]$sbUi.AppendLine("## 8. الجرد الآلي لمسارات التطبيق والقوالب (Auto-Generated Routes & Templates)")
[void]$sbUi.AppendLine("")
[void]$sbUi.AppendLine("> **آخر تحديث آلي:** ``$NowStr`` | **مسارات الشاشات (HTML):** ``$($htmlRoutes.Count)`` | **مسارات الـ API/Health:** ``$($apiRoutes.Count)`` | **قوالب HTML على القرص:** ``$($diskTemplates.Count)``")
[void]$sbUi.AppendLine("")
if ($missingTemplates.Count -gt 0) {
    [void]$sbUi.AppendLine("- ⚠️ **قوالب مشار إليها في ``app/main.py`` وغير موجودة على القرص:** " + (($missingTemplates | ForEach-Object { "``$_``" }) -join " ، "))
}
if ($unreferencedTemplates.Count -gt 0) {
    [void]$sbUi.AppendLine("- ℹ️ **قوالب فرعية/مضمنة (Partials) لا تُستدعى مباشرة كمسار مستقل:** " + (($unreferencedTemplates | ForEach-Object { "``$_``" }) -join " ، "))
}
[void]$sbUi.AppendLine("")
[void]$sbUi.AppendLine("### مسارات الشاشات المرصودة في ``app/main.py``")
[void]$sbUi.AppendLine("| Method | Route | القالب المستخدم | السطر |")
[void]$sbUi.AppendLine("|---|---|---|---:|")
foreach ($hr in $htmlRoutes) {
    $tDisp = if ($hr.Template) { "``$($hr.Template)``" } else { "—" }
    [void]$sbUi.AppendLine("| ``$($hr.Method)`` | ``$($hr.Route)`` | $tDisp | $($hr.Line) |")
}
[void]$sbUi.AppendLine("")
[void]$sbUi.AppendLine("### فهرس نقاط النهاية البرمجية (API Endpoints — $($apiRoutes.Count) مساراً)")
[void]$sbUi.AppendLine("| Method | Endpoint | السطر |")
[void]$sbUi.AppendLine("|---|---|---:|")
foreach ($ar in $apiRoutes) {
    [void]$sbUi.AppendLine("| ``$($ar.Method)`` | ``$($ar.Route)`` | $($ar.Line) |")
}

Update-AutoGenSection -FilePath (Join-Path $RepoRoot "docs\UI_SCREENS.md") -Tag "UI_ROUTES" -NewBody $sbUi.ToString().TrimEnd()

# -----------------------------------------------------------------------------
# 4. Update Metadata Footer in docs/TERMINAL_COMMANDS.md
# -----------------------------------------------------------------------------
Write-Host "[4/4] Updating terminal commands metadata..." -ForegroundColor Yellow

$curBranch = (git rev-parse --abbrev-ref HEAD 2>$null)
if (-not $curBranch) { $curBranch = "unknown" } else { $curBranch = $curBranch.Trim() }
$lastCommit = (git log -n 1 --oneline 2>$null)
if (-not $lastCommit) { $lastCommit = "unknown" } else { $lastCommit = $lastCommit.Trim() }
$latestMig = if ($migFiles.Count -gt 0) { $migFiles[-1].Name } else { "none" }
$scriptsList = (Get-ChildItem (Join-Path $RepoRoot "scripts\*") -File | Select-Object -ExpandProperty Name | Sort-Object | ForEach-Object { "``scripts/$_``" }) -join " ، "

$sbCmd = New-Object System.Text.StringBuilder
[void]$sbCmd.AppendLine("## 7. ملخص الحالة الحالية للبيئة والسكربتات (Auto-Generated Metadata)")
[void]$sbCmd.AppendLine("")
[void]$sbCmd.AppendLine("> **آخر تحديث آلي:** ``$NowStr``")
[void]$sbCmd.AppendLine("")
[void]$sbCmd.AppendLine("- **الفرع الحالي في Git:** ``$curBranch`` | **آخر Commit:** ``$lastCommit``")
[void]$sbCmd.AppendLine("- **أحدث ملف Migration في المشروع:** ``migrations/$latestMig``")
[void]$sbCmd.AppendLine("- **السكربتات المتاحة في ``scripts/``:** $scriptsList")
[void]$sbCmd.AppendLine("- **حالة قاعدة البيانات المحلية (``$DbContainer``):** " + $(if ($dockerRunning) { "متصلة" } else { "غير متصلة (Docker متوقف)" }))

Update-AutoGenSection -FilePath (Join-Path $RepoRoot "docs\TERMINAL_COMMANDS.md") -Tag "CMD_META" -NewBody $sbCmd.ToString().TrimEnd()

Write-Host "`nDone! All 4 reference files in docs/ updated successfully." -ForegroundColor Green
