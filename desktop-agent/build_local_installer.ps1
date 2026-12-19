$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $ScriptDir
$FrontendDir = Join-Path $RepoRoot "frontend"
$FrontendDist = Join-Path $FrontendDir "dist"
$StagedDist = Join-Path $ScriptDir "frontend_dist"
$AssetsDir = Join-Path $ScriptDir "assets"
$IconPath = Join-Path $AssetsDir "printmate.ico"
$VenvDir = Join-Path $ScriptDir ".venv"
$IssPath = Join-Path $RepoRoot "installer\printmate_local.iss"

Write-Host "1. Building frontend production bundle..."
Push-Location $FrontendDir
try {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
}
finally {
    Pop-Location
}

if (Test-Path $StagedDist) {
    Remove-Item -Recurse -Force $StagedDist
}
Copy-Item -Recurse -Force $FrontendDist $StagedDist

Write-Host "2. Checking application icon..."
if (-not (Test-Path $IconPath)) {
    Write-Warning "Icon not found at $IconPath; generating placeholder icon."
    New-Item -ItemType Directory -Force -Path $AssetsDir | Out-Null
    & (Join-Path $VenvDir "Scripts\python.exe") -c "from PIL import Image, ImageDraw; img = Image.new('RGBA', (256, 256), (15, 30, 58, 255)); d = ImageDraw.Draw(img); d.rounded_rectangle([(36, 86), (220, 186)], radius=22, fill=(37, 99, 235, 255)); img.save(r'$IconPath', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64),(256,256)])"
}

Write-Host "3. Setting up build virtual environment..."
if (-not (Test-Path $VenvDir)) {
    python -m venv $VenvDir
}
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
& $VenvPy -m pip install --upgrade pip
& $VenvPy -m pip install -r (Join-Path $ScriptDir "requirements.txt")
& $VenvPy -m pip install -r (Join-Path $RepoRoot "backend\requirements.txt")

Write-Host "4. Packaging PrintMate with PyInstaller..."
Push-Location $ScriptDir
try {
    & $VenvPy -m PyInstaller --clean --noconfirm printmate_local.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }
}
finally {
    Pop-Location
}

Write-Host "5. Compiling Inno Setup installer..."
$IsccCandidates = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    throw "Inno Setup 6 (ISCC.exe) not found. Install Inno Setup 6 and re-run."
}

& $Iscc $IssPath
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }

$SetupExe = Join-Path $RepoRoot "installer\Output\PrintMate-Setup.exe"
if (-not (Test-Path $SetupExe)) {
    throw "Expected installer not found at $SetupExe"
}

$Info = Get-Item $SetupExe
Write-Host ("Built installer: {0} ({1:N2} MB)" -f $Info.FullName, ($Info.Length / 1MB))
