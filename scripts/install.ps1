param(
    [string]$SourceDir = (Split-Path -Parent $PSScriptRoot),
    [string]$TargetDir = (Join-Path $env:USERPROFILE '.gemini\config\plugins\gemini-starlight-theme'),
    [string]$BackupRoot = (Join-Path ([System.IO.Path]::GetTempPath()) 'gemini-starlight-theme-backups'),
    [switch]$ValidateOnly,
    [switch]$NoBackup
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$reservedBoth = @('Default', 'Catppuccin', 'Everforest', 'Gruvbox Material')
$reservedLight = @('Default Light', 'Legacy Light', 'One Light', 'Solarized Light')
$reservedDark = @('Default Dark', 'Legacy Dark', 'Dracula', 'Monokai', 'Nord', 'One Dark Pro', 'Solarized Dark', 'Tokyo Night', 'Vesper')
$coreSeedKeys = @('background', 'foreground', 'primary', 'primaryForeground', 'codeForeground')
$extraSeedKeys = @('sidebar', 'card', 'homeGlow', 'border', 'cardBorder', 'link', 'success', 'warning', 'error', 'sidebarStrong', 'cardStrong', 'borderStrong', 'cardBorderStrong')
$allowedExt = @('.svg', '.webp', '.png', '.jpg', '.jpeg')

function Parse-HexColor {
    param([string]$Hex)
    if ($Hex -match '^#([0-9a-fA-F]{3})$') {
        $c = $Matches[1]
        return [pscustomobject]@{
            R = [Convert]::ToInt32($c[0].ToString() + $c[0].ToString(), 16)
            G = [Convert]::ToInt32($c[1].ToString() + $c[1].ToString(), 16)
            B = [Convert]::ToInt32($c[2].ToString() + $c[2].ToString(), 16)
            A = 1.0
        }
    }
    if ($Hex -match '^#([0-9a-fA-F]{6})$') {
        $c = $Matches[1]
        return [pscustomobject]@{
            R = [Convert]::ToInt32($c.Substring(0, 2), 16)
            G = [Convert]::ToInt32($c.Substring(2, 2), 16)
            B = [Convert]::ToInt32($c.Substring(4, 2), 16)
            A = 1.0
        }
    }
    if ($Hex -match '^#([0-9a-fA-F]{8})$') {
        $c = $Matches[1]
        return [pscustomobject]@{
            R = [Convert]::ToInt32($c.Substring(0, 2), 16)
            G = [Convert]::ToInt32($c.Substring(2, 2), 16)
            B = [Convert]::ToInt32($c.Substring(4, 2), 16)
            A = [Convert]::ToInt32($c.Substring(6, 2), 16) / 255.0
        }
    }
    return $null
}

function Composite-Over {
    param($Fg, $Bg)
    $a = $Fg.A
    return [pscustomobject]@{
        R = [Math]::Round($Fg.R * $a + $Bg.R * (1.0 - $a))
        G = [Math]::Round($Fg.G * $a + $Bg.G * (1.0 - $a))
        B = [Math]::Round($Fg.B * $a + $Bg.B * (1.0 - $a))
        A = 1.0
    }
}

function Get-LinearChannel {
    param([double]$Channel)
    $s = $Channel / 255.0
    if ($s -le 0.03928) { return $s / 12.92 }
    return [Math]::Pow(($s + 0.055) / 1.055, 2.4)
}

function Get-RelativeLuminance {
    param($Color)
    $r = Get-LinearChannel $Color.R
    $g = Get-LinearChannel $Color.G
    $b = Get-LinearChannel $Color.B
    return 0.2126 * $r + 0.7152 * $g + 0.0722 * $b
}

function Get-ContrastRatio {
    param($Fg, $Bg)
    $effFg = if ($Fg.A -lt 1.0) { Composite-Over $Fg $Bg } else { $Fg }
    $l1 = Get-RelativeLuminance $effFg
    $l2 = Get-RelativeLuminance $Bg
    if ($l1 -lt $l2) { $tmp = $l1; $l1 = $l2; $l2 = $tmp }
    return ($l1 + 0.05) / ($l2 + 0.05)
}

$errors = New-Object System.Collections.Generic.List[string]
$sourceFull = [System.IO.Path]::GetFullPath($SourceDir).TrimEnd('\')

$manifestPath = Join-Path $sourceFull 'plugin.json'
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "Missing plugin.json at $manifestPath"
}
$manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ([string]::IsNullOrWhiteSpace($manifest.name)) {
    $errors.Add('plugin.json missing required "name" field')
}
if ($manifest.PSObject.Properties['logo'] -and -not [string]::IsNullOrWhiteSpace([string]$manifest.logo)) {
    $logoRel = [string]$manifest.logo
    if ([System.IO.Path]::IsPathRooted($logoRel) -or $logoRel -match '^[a-zA-Z]+://') {
        $errors.Add("plugin.json: logo must be a relative path, got '$logoRel'")
    } else {
        $logoFull = [System.IO.Path]::GetFullPath((Join-Path $sourceFull ($logoRel -replace '/', '\')))
        if (-not $logoFull.StartsWith($sourceFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
            $errors.Add("plugin.json: logo escapes plugin dir: '$logoRel'")
        } elseif (-not (Test-Path -LiteralPath $logoFull -PathType Leaf)) {
            $errors.Add("plugin.json: missing logo file '$logoRel'")
        } else {
            $logoExt = [System.IO.Path]::GetExtension($logoFull).ToLowerInvariant()
            if ($logoExt -notin $allowedExt) {
                $errors.Add("plugin.json: unsupported logo format '$logoExt'")
            }
        }
    }
}

$themesDir = Join-Path $sourceFull 'themes'
if (-not (Test-Path -LiteralPath $themesDir)) {
    throw "Missing themes directory at $themesDir"
}

$themeFiles = @(Get-ChildItem -LiteralPath $themesDir -Filter '*.json' -File | Sort-Object Name)
if ($themeFiles.Count -eq 0 -or $themeFiles.Count -gt 32) {
    $errors.Add("Expected 1..32 theme files, found $($themeFiles.Count)")
}

$seenIds = @{}
$seenModeLabels = @{}
$referencedAssets = @{}

Write-Host "=== Validating $($themeFiles.Count) theme(s) in $sourceFull ==="
foreach ($tf in $themeFiles) {
    if ($tf.Length -gt 65536) {
        $errors.Add("$($tf.Name): exceeds 64 KiB limit ($($tf.Length) bytes)")
    }
    $theme = Get-Content -LiteralPath $tf.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    $id = if ($theme.PSObject.Properties['id'] -and $theme.id) { [string]$theme.id } else { [System.IO.Path]::GetFileNameWithoutExtension($tf.Name) }
    $label = if ($theme.PSObject.Properties['label'] -and $theme.label) { [string]$theme.label } else { $id }
    $mode = if ($theme.PSObject.Properties['mode'] -and $theme.mode) { ([string]$theme.mode).ToLowerInvariant() } else { 'dark' }

    if ($seenIds.ContainsKey($id)) {
        $errors.Add("$($tf.Name): duplicate theme id '$id'")
    }
    $seenIds[$id] = $true

    if ($mode -notin @('dark', 'light')) {
        $errors.Add("$($tf.Name): invalid mode '$mode'")
    }
    if ($label -in $reservedBoth -or ($mode -eq 'light' -and $label -in $reservedLight) -or ($mode -eq 'dark' -and $label -in $reservedDark)) {
        $errors.Add("$($tf.Name): label '$label' is reserved for built-in $mode theme")
    }
    $modeLabelKey = "$mode|$label"
    if ($seenModeLabels.ContainsKey($modeLabelKey)) {
        $errors.Add("$($tf.Name): duplicate mode+label '$modeLabelKey'")
    }
    $seenModeLabels[$modeLabelKey] = $true

    $seeds = $theme.seeds
    foreach ($k in $coreSeedKeys) {
        if (-not $seeds.PSObject.Properties[$k]) {
            $errors.Add("$($tf.Name): missing core seed '$k'")
            continue
        }
        $val = [string]$seeds.$k
        if ($val -notmatch '^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$') {
            $errors.Add("$($tf.Name): core seed '$k' must be opaque #rgb or #rrggbb, got '$val'")
        }
    }
    foreach ($prop in $seeds.PSObject.Properties) {
        if ($prop.Name -in $extraSeedKeys) {
            if (-not (Parse-HexColor ([string]$prop.Value))) {
                $errors.Add("$($tf.Name): extra seed '$($prop.Name)' invalid hex '$($prop.Value)'")
            }
        }
    }

    $bg = Parse-HexColor ([string]$seeds.background)
    $fg = Parse-HexColor ([string]$seeds.foreground)
    $primary = Parse-HexColor ([string]$seeds.primary)
    $primaryFg = Parse-HexColor ([string]$seeds.primaryForeground)
    $codeFg = Parse-HexColor ([string]$seeds.codeForeground)
    $cardRaw = if ($seeds.PSObject.Properties['card']) { Parse-HexColor ([string]$seeds.card) } else { $bg }
    $card = if ($cardRaw.A -lt 1.0) { Composite-Over $cardRaw $bg } else { $cardRaw }
    $sbRaw = if ($seeds.PSObject.Properties['sidebar']) { Parse-HexColor ([string]$seeds.sidebar) } else { $bg }
    $sb = if ($sbRaw.A -lt 1.0) { Composite-Over $sbRaw $bg } else { $sbRaw }
    $sbSRaw = if ($seeds.PSObject.Properties['sidebarStrong']) { Parse-HexColor ([string]$seeds.sidebarStrong) } else { $sb }
    $sbS = if ($sbSRaw.A -lt 1.0) { Composite-Over $sbSRaw $bg } else { $sbSRaw }

    $checks = @(
        @{ Name = 'foreground/background'; Fg = $fg; Bg = $bg; Min = 4.5 },
        @{ Name = 'foreground/card'; Fg = $fg; Bg = $card; Min = 4.5 },
        @{ Name = 'foreground/sidebar'; Fg = $fg; Bg = $sb; Min = 4.5 },
        @{ Name = 'foreground/sidebarStrong'; Fg = $fg; Bg = $sbS; Min = 4.5 },
        @{ Name = 'primaryFg/primary'; Fg = $primaryFg; Bg = $primary; Min = 4.5 },
        @{ Name = 'codeFg/background'; Fg = $codeFg; Bg = $bg; Min = 3.0 },
        @{ Name = 'codeFg/card'; Fg = $codeFg; Bg = $card; Min = 3.0 },
        @{ Name = 'codeFg/sidebar'; Fg = $codeFg; Bg = $sb; Min = 3.0 }
    )
    foreach ($ak in @('link', 'success', 'warning', 'error')) {
        if ($seeds.PSObject.Properties[$ak]) {
            $ac = Parse-HexColor ([string]$seeds.$ak)
            $checks += @{ Name = "$ak/background"; Fg = $ac; Bg = $bg; Min = 3.0 }
            $checks += @{ Name = "$ak/card"; Fg = $ac; Bg = $card; Min = 3.0 }
            $checks += @{ Name = "$ak/sidebar"; Fg = $ac; Bg = $sb; Min = 3.0 }
        }
    }
    if ($theme.PSObject.Properties['syntax'] -and $theme.syntax.PSObject.Properties['comment']) {
        $cm = Parse-HexColor ([string]$theme.syntax.comment)
        $checks += @{ Name = 'syntax.comment/background'; Fg = $cm; Bg = $bg; Min = 3.0 }
        $checks += @{ Name = 'syntax.comment/card'; Fg = $cm; Bg = $card; Min = 3.0 }
    }

    $minSeen = 99.0
    foreach ($c in $checks) {
        $ratio = Get-ContrastRatio $c.Fg $c.Bg
        if ($ratio -lt $minSeen) { $minSeen = $ratio }
        if ($ratio -lt $c.Min) {
            $errors.Add("$($tf.Name): contrast FAIL $($c.Name) = $([Math]::Round($ratio, 2)):1 (min $($c.Min):1)")
        }
    }
    Write-Host ("  [PASS] {0} ({1}, label='{2}', minContrast={3:N2}:1)" -f $tf.Name, $mode, $label, $minSeen)

    if ($theme.PSObject.Properties['wallpapers']) {
        foreach ($slot in @('home', 'chat', 'chatColumn')) {
            if (-not $theme.wallpapers.PSObject.Properties[$slot]) { continue }
            $wp = $theme.wallpapers.$slot
            $srcRel = [string]$wp.src
            if ([System.IO.Path]::IsPathRooted($srcRel) -or $srcRel -match '^[a-zA-Z]+://') {
                $errors.Add("$($tf.Name): wallpaper '$slot' must be relative path, got '$srcRel'")
                continue
            }
            $assetFull = [System.IO.Path]::GetFullPath((Join-Path $sourceFull ($srcRel -replace '/', '\')))
            if (-not $assetFull.StartsWith($sourceFull + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
                $errors.Add("$($tf.Name): wallpaper '$slot' escapes plugin dir: '$srcRel'")
                continue
            }
            if (-not (Test-Path -LiteralPath $assetFull -PathType Leaf)) {
                $errors.Add("$($tf.Name): missing wallpaper asset '$srcRel'")
                continue
            }
            $ext = [System.IO.Path]::GetExtension($assetFull).ToLowerInvariant()
            if ($ext -notin $allowedExt) {
                $errors.Add("$($tf.Name): unsupported wallpaper format '$ext'")
                continue
            }
            if ($wp.PSObject.Properties['opacity']) {
                $op = [double]$wp.opacity
                if ($op -le 0 -or $op -gt 1) {
                    $errors.Add("$($tf.Name): wallpaper '$slot' opacity out of (0,1]: $op")
                }
            }
            if ($wp.PSObject.Properties['rendering']) {
                $ren = [string]$wp.rendering
                if ($ren -notin @('auto', 'pixelated')) {
                    $errors.Add("$($tf.Name): wallpaper '$slot' invalid rendering: '$ren'")
                }
            }
            $referencedAssets[$assetFull] = $srcRel
        }
    }
}

$assetsDir = Join-Path $sourceFull 'assets'
$allAssets = if (Test-Path -LiteralPath $assetsDir) { @(Get-ChildItem -LiteralPath $assetsDir -File | Sort-Object Name) } else { @() }
Write-Host "=== Validating $($allAssets.Count) asset(s) ==="
foreach ($af in $allAssets) {
    $ext = $af.Extension.ToLowerInvariant()
    if ($ext -eq '.svg') {
        if ($af.Length -gt 524288) {
            $errors.Add("assets/$($af.Name): SVG exceeds 512 KiB ($($af.Length) bytes)")
        }
        $raw = Get-Content -LiteralPath $af.FullName -Raw -Encoding UTF8
        if ($raw -match '<!DOCTYPE') {
            $errors.Add("assets/$($af.Name): SVG contains forbidden DOCTYPE/DTD")
        }
        if ($raw -match '<script\b') {
            $errors.Add("assets/$($af.Name): SVG contains forbidden <script>")
        }
        $settings = New-Object System.Xml.XmlReaderSettings
        $settings.DtdProcessing = [System.Xml.DtdProcessing]::Prohibit
        $settings.XmlResolver = $null
        try {
            $sr = New-Object System.IO.StringReader($raw)
            $xr = [System.Xml.XmlReader]::Create($sr, $settings)
            $xmlDoc = New-Object System.Xml.XmlDocument
            $xmlDoc.XmlResolver = $null
            $xmlDoc.Load($xr)
            $xr.Close()
            if ($xmlDoc.DocumentElement.LocalName -ne 'svg' -or $xmlDoc.DocumentElement.NamespaceURI -ne 'http://www.w3.org/2000/svg') {
                $errors.Add("assets/$($af.Name): root must be <svg xmlns='http://www.w3.org/2000/svg'>")
            }
        } catch {
            $errors.Add("assets/$($af.Name): XML parse error - $($_.Exception.Message)")
        }
        if ($af.Name -ne 'logo.svg' -and $raw -notmatch 'prefers-reduced-motion') {
            $errors.Add("assets/$($af.Name): animated wallpaper SVG missing prefers-reduced-motion guard")
        }
        Write-Host ("  [PASS] assets/{0} ({1} bytes)" -f $af.Name, $af.Length)
    } elseif ($ext -in @('.webp', '.png', '.jpg', '.jpeg')) {
        if ($af.Length -gt 4194304) {
            $errors.Add("assets/$($af.Name): raster exceeds 4 MiB ($($af.Length) bytes)")
        }
        if ($ext -eq '.webp') {
            $hdr = New-Object byte[] 12
            $fs = [System.IO.File]::OpenRead($af.FullName)
            try { $read = $fs.Read($hdr, 0, 12) } finally { $fs.Close() }
            $riff = if ($read -ge 4) { [System.Text.Encoding]::ASCII.GetString($hdr, 0, 4) } else { '' }
            $webp = if ($read -ge 12) { [System.Text.Encoding]::ASCII.GetString($hdr, 8, 4) } else { '' }
            if ($riff -ne 'RIFF' -or $webp -ne 'WEBP') {
                $errors.Add("assets/$($af.Name): invalid WEBP magic header (got '$riff'/'$webp')")
            }
        }
        Write-Host ("  [PASS] assets/{0} ({1} bytes)" -f $af.Name, $af.Length)
    }
}

if ($errors.Count -gt 0) {
    Write-Host "=== VALIDATION FAILED ($($errors.Count) error(s)) ===" -ForegroundColor Red
    foreach ($err in $errors) { Write-Host "  - $err" -ForegroundColor Red }
    exit 1
}

Write-Host "=== All checks PASSED ===" -ForegroundColor Green

if ($ValidateOnly) {
    exit 0
}

$allowedParent = [System.IO.Path]::GetFullPath((Join-Path $env:USERPROFILE '.gemini\config\plugins')).TrimEnd('\')
$targetFull = [System.IO.Path]::GetFullPath($TargetDir).TrimEnd('\')
$targetParent = ([System.IO.Path]::GetDirectoryName($targetFull)).TrimEnd('\')
$targetLeaf = [System.IO.Path]::GetFileName($targetFull)
if (-not $targetParent.Equals($allowedParent, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to modify TargetDir outside '$allowedParent': got '$targetFull'"
}
if ($targetLeaf -notmatch '^[a-z0-9][a-z0-9_-]{1,63}$') {
    throw "Refusing to modify TargetDir with invalid leaf name: '$targetLeaf'"
}

if (-not (Test-Path -LiteralPath $allowedParent)) {
    New-Item -ItemType Directory -Path $allowedParent -Force | Out-Null
}
if (Test-Path -LiteralPath $targetFull) {
    if (-not $NoBackup) {
        if (-not (Test-Path -LiteralPath $BackupRoot)) {
            New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
        }
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backupDir = Join-Path $BackupRoot "$targetLeaf-$stamp"
        Copy-Item -LiteralPath $targetFull -Destination $backupDir -Recurse -Force
        Write-Host "Backed up existing plugin to: $backupDir" -ForegroundColor Cyan
    }
    Remove-Item -LiteralPath $targetFull -Recurse -Force
}
New-Item -ItemType Directory -Path $targetFull -Force | Out-Null

# Copy only runtime plugin files into the Antigravity plugin directory.
foreach ($fileName in @('plugin.json', 'README.md')) {
    $srcFile = Join-Path $sourceFull $fileName
    if (Test-Path -LiteralPath $srcFile -PathType Leaf) {
        Copy-Item -LiteralPath $srcFile -Destination (Join-Path $targetFull $fileName) -Force
    }
}
foreach ($dirName in @('themes', 'assets')) {
    $srcSub = Join-Path $sourceFull $dirName
    if (Test-Path -LiteralPath $srcSub -PathType Container) {
        Copy-Item -LiteralPath $srcSub -Destination (Join-Path $targetFull $dirName) -Recurse -Force
    }
}

Write-Host "Installed plugin to: $targetFull" -ForegroundColor Green
Get-ChildItem -LiteralPath $targetFull -Recurse -File | Sort-Object FullName | ForEach-Object {
    $rel = $_.FullName.Substring($targetFull.Length).TrimStart('\')
    Write-Host ("  {0} ({1} bytes)" -f $rel, $_.Length)
}
