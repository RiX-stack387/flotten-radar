$ErrorActionPreference = "Stop"

$BaseDir = "C:\DefconRecht"
$PythonExe = "C:\Users\mriex\AppData\Local\Python\bin\python.exe"
$DateTag = Get-Date -Format "yyyyMMdd"
$TimeStamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"

$EnterpriseMd = Join-Path $BaseDir "DEFCON_RECHT_Enterprise_Base.md"
$CoreScripts = @(
    "build_enterprise_knowledge.py",
    "14_Slots_Radar_bereinigt.py",
    "Zusatz_Leben_Radar.py",
    "Zusatz_Leben_Radar_CW_FDS.py"
)
$StateAndOptionalFiles = @(
    "radar_state_v44.json",
    "radar_state_zusatz_v44.json",
    "radar_state_cw_fds_v44.json",
    "Front_Delta_Compact.md",
    "ASB_Knowledge_Base_2026.md",
    "Master_Archiv_V23.4_AKTIV_ab_4000.md"
)

function Invoke-Checked {
    param(
        [string]$Exe,
        [string[]]$ArgsList,
        [string]$Label
    )
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Exe @ArgsList
        $exitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $oldEap
    }
    if ($exitCode -ne 0) {
        throw "KRITISCHER ABBRUCH: $Label fehlgeschlagen (Exit-Code $exitCode)!"
    }
}

function Copy-Verified {
    param(
        [string]$Source,
        [string]$Dest
    )
    if (-not (Test-Path $Source)) {
        throw "KRITISCHER ABBRUCH: Quelldatei fehlt: $Source"
    }
    $srcBytes = (Get-Item $Source).Length
    if ($srcBytes -le 0) {
        throw "KRITISCHER ABBRUCH: 0-Byte-Quelldatei erkannt: $Source"
    }
    $destDir = Split-Path $Dest -Parent
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Path $destDir -Force | Out-Null
    }
    Copy-Item -Path $Source -Destination $Dest -Force
    $dstBytes = (Get-Item $Dest).Length
    if ($dstBytes -ne $srcBytes -or $dstBytes -le 0) {
        throw "KRITISCHER ABBRUCH: Byte-Pruefung fehlgeschlagen nach Kopie: $Dest ($dstBytes vs $srcBytes Bytes)"
    }
    return $dstBytes
}

Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "  DEFCON RECHT WERFT - STUFE 3: LOKAL, DRIVE & USB-SYNC" -ForegroundColor Cyan
Write-Host "  (STRIKT OHNE GITHUB | STAND: $TimeStamp)" -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Cyan

# --- [1/5] 0-BYTE- & SYNTAX-PRUEFUNG ALLER KERN-DATEIEN ---
Write-Host "`n[1/5] Pruefe 0-Byte-Schutzschild & Python-Syntax in $BaseDir..." -ForegroundColor Yellow

if (-not (Test-Path $PythonExe)) {
    throw "KRITISCHER ABBRUCH: Python nicht gefunden unter $PythonExe"
}

if (-not (Test-Path $EnterpriseMd) -or ((Get-Item $EnterpriseMd).Length -le 0)) {
    throw "KRITISCHER ABBRUCH: DEFCON_RECHT_Enterprise_Base.md fehlt oder hat 0 Bytes!"
}
$MdBytes = (Get-Item $EnterpriseMd).Length
Write-Host "      [OK] DEFCON_RECHT_Enterprise_Base.md ($MdBytes Bytes)" -ForegroundColor Green

foreach ($s in $CoreScripts) {
    $full = Join-Path $BaseDir $s
    if (-not (Test-Path $full) -or ((Get-Item $full).Length -le 0)) {
        throw "KRITISCHER ABBRUCH: Kernskript fehlt oder hat 0 Bytes: $full"
    }
    Invoke-Checked -Exe $PythonExe -ArgsList @("-m", "py_compile", $full) -Label "py_compile $s"
    $b = (Get-Item $full).Length
    Write-Host "      [OK] $s ($b Bytes) -> py_compile Exit-Code 0" -ForegroundColor Green
}

# --- [2/5] SPIEGELUNG IN LOKALE SKILLS\...\references ---
Write-Host "`n[2/5] Aktualisiere DEFCON_RECHT_Enterprise_Base.md in lokalen SKILLS-Ordnern..." -ForegroundColor Yellow
$SkillsRoot = Join-Path $BaseDir "SKILLS"
$SkillsUpdated = 0
if (Test-Path $SkillsRoot) {
    $existingRefs = Get-ChildItem -Path $SkillsRoot -Filter "DEFCON_RECHT_Enterprise_Base.md" -Recurse -File -ErrorAction SilentlyContinue
    foreach ($rf in $existingRefs) {
        $copied = Copy-Verified -Source $EnterpriseMd -Dest $rf.FullName
        $SkillsUpdated++
    }
    Write-Host "      [OK] $SkillsUpdated Skill-Referenzdateien in $SkillsRoot aktualisiert ($MdBytes Bytes)." -ForegroundColor Green
}
else {
    Write-Host "      [HINWEIS] Ordner $SkillsRoot nicht gefunden -> uebersprungen." -ForegroundColor Yellow
}

# --- [3/5] SPIEGELUNG IN TAG_X_BACKUP ---
Write-Host "`n[3/5] Aktualisiere lokales TAG_X_BACKUP..." -ForegroundColor Yellow
$TagXCandidates = @(
    (Join-Path $BaseDir "TAG_X_BACKUP"),
    "D:\TAG_X_BACKUP",
    "C:\TAG_X_BACKUP"
)
$TagXTargets = @()
foreach ($cand in $TagXCandidates) {
    if (Test-Path $cand) {
        $TagXTargets += $cand
    }
}
if ($TagXTargets.Count -eq 0) {
    $fallbackTagX = Join-Path $BaseDir "TAG_X_BACKUP"
    New-Item -ItemType Directory -Path $fallbackTagX -Force | Out-Null
    $TagXTargets += $fallbackTagX
}

foreach ($tx in $TagXTargets) {
    $null = Copy-Verified -Source $EnterpriseMd -Dest (Join-Path $tx "DEFCON_RECHT_Enterprise_Base.md")
    foreach ($s in $CoreScripts) {
        $null = Copy-Verified -Source (Join-Path $BaseDir $s) -Dest (Join-Path $tx $s)
    }
    foreach ($opt in $StateAndOptionalFiles) {
        $optSrc = Join-Path $BaseDir $opt
        if ((Test-Path $optSrc) -and ((Get-Item $optSrc).Length -gt 0)) {
            $null = Copy-Verified -Source $optSrc -Dest (Join-Path $tx $opt)
        }
    }
    Write-Host "      [OK] TAG_X_BACKUP aktualisiert: $tx" -ForegroundColor Green
}

# --- [4/5] IN-PLACE SPIEGELUNG NACH GOOGLE DRIVE (FUER 28 SKILLS) ---
Write-Host "`n[4/5] Aktualisiere Google Drive (In-Place fuer .gdrive-Skill-Verknuepfungen)..." -ForegroundColor Yellow
$DriveCandidates = @(
    "G:\Meine Ablage\DefconRecht",
    "G:\My Drive\DefconRecht"
)
$DriveTarget = $null
foreach ($dc in $DriveCandidates) {
    if (Test-Path $dc) {
        $DriveTarget = $dc
        break
    }
}

if ($DriveTarget) {
    $driveMd = Join-Path $DriveTarget "DEFCON_RECHT_Enterprise_Base.md"
    $null = Copy-Verified -Source $EnterpriseMd -Dest $driveMd
    Write-Host "      [OK] In-Place aktualisiert: $driveMd ($MdBytes Bytes)" -ForegroundColor Green

    $drivePyUpdated = 0
    foreach ($s in $CoreScripts) {
        $drivePy = Join-Path $DriveTarget $s
        if (Test-Path $drivePy) {
            $null = Copy-Verified -Source (Join-Path $BaseDir $s) -Dest $drivePy
            $drivePyUpdated++
        }
    }
    if ($drivePyUpdated -gt 0) {
        Write-Host "      [OK] $drivePyUpdated bestehende Python-Skripte auf Drive ebenfalls aktualisiert." -ForegroundColor Green
    }
}
else {
    Write-Host "      [WARNUNG] Google Drive Pfad (G:\Meine Ablage\DefconRecht) nicht gefunden! Ist Google Drive gestartet?" -ForegroundColor Yellow
}

# --- [5/5] OFFLINE USB-STICK SICHERUNG (OPTIONAL / OHNE ABBRUCH WENN KEIN STICK) ---
Write-Host "`n[5/5] Pruefe angeschlossene USB-Wechseldatentraeger..." -ForegroundColor Yellow
$UsbDrives = [System.IO.DriveInfo]::GetDrives() | Where-Object {
    $_.DriveType -eq [System.IO.DriveType]::Removable -and $_.IsReady
}

if (-not $UsbDrives -or $UsbDrives.Count -eq 0) {
    Write-Host "      [INFO] Aktuell kein USB-Stick angeschlossen -> USB-Sicherung uebersprungen." -ForegroundColor Cyan
    Write-Host "             Nach dem Arzttermin einfach USB-Stick einstecken und dasselbe Skript erneut starten!" -ForegroundColor Cyan
}
else {
    foreach ($drv in $UsbDrives) {
        $usbRoot = $drv.RootDirectory.FullName
        $usbBackupDir = Join-Path $usbRoot "DefconRecht_Offline_Backup_$DateTag"
        if (-not (Test-Path $usbBackupDir)) {
            New-Item -ItemType Directory -Path $usbBackupDir -Force | Out-Null
        }
        $usbCount = 0
        $null = Copy-Verified -Source $EnterpriseMd -Dest (Join-Path $usbBackupDir "DEFCON_RECHT_Enterprise_Base.md")
        $usbCount++
        foreach ($s in $CoreScripts) {
            $null = Copy-Verified -Source (Join-Path $BaseDir $s) -Dest (Join-Path $usbBackupDir $s)
            $usbCount++
        }
        foreach ($opt in $StateAndOptionalFiles) {
            $optSrc = Join-Path $BaseDir $opt
            if ((Test-Path $optSrc) -and ((Get-Item $optSrc).Length -gt 0)) {
                $null = Copy-Verified -Source $optSrc -Dest (Join-Path $usbBackupDir $opt)
                $usbCount++
            }
        }
        # Auch das Sync-Skript selbst mit auf den Stick sichern
        $selfPath = Join-Path $BaseDir "Sync_Lokal_Drive_USB.ps1"
        if (Test-Path $selfPath) {
            $null = Copy-Verified -Source $selfPath -Dest (Join-Path $usbBackupDir "Sync_Lokal_Drive_USB.ps1")
            $usbCount++
        }
        Write-Host "      [OK] USB-Offline-Backup erstellt: $usbBackupDir ($usbCount Dateien geprueft & kopiert)" -ForegroundColor Green
    }
}

Write-Host "`n==============================================================" -ForegroundColor Green
Write-Host "  [OK] STUFE 3 ERFOLGREICH ABGESCHLOSSEN! (OHNE GITHUB)" -ForegroundColor Green
Write-Host "  Enterprise-Base: $MdBytes Bytes | Skills aktualisiert: $SkillsUpdated" -ForegroundColor Green
Write-Host "  Dieses Skript bleibt in C:\DefconRecht\Sync_Lokal_Drive_USB.ps1" -ForegroundColor Cyan
Write-Host "  fuer deinen spaeteren USB-Stick-Abzug dauerhaft griffbereit." -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Green
