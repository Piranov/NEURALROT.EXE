param(
    [string]$Python = "python.exe",
    [string]$OutputDirectory = (Join-Path $PSScriptRoot "..\dist")
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$destination = Join-Path $OutputDirectory "NEURALROT"
if (Test-Path -LiteralPath $destination) {
    throw "Build destination already exists: $destination. Choose a new -OutputDirectory."
}

# Build on the Windows filesystem even when the checkout is on a WSL share.
$stage = Join-Path ([IO.Path]::GetTempPath()) ("neuralrot-build-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    $examples = @("config.example.toml", "config.fast.toml", "config.channel-pack.toml")
    foreach ($item in @("neuralrot", "themes") + $examples) {
        Copy-Item -LiteralPath (Join-Path $root $item) -Destination $stage -Recurse
    }
    $entry = Join-Path $stage "windows_entry.py"
    Set-Content -LiteralPath $entry -Encoding ASCII -Value @(
        "from neuralrot.__main__ import main",
        "raise SystemExit(main())"
    )

    $dist = Join-Path $stage "dist"
    $bundleArgs = @(
        "--noconfirm", "--onedir", "--console", "--name", "NEURALROT",
        "--paths", $stage, "--distpath", $dist, "--workpath", (Join-Path $stage "work"),
        "--specpath", $stage, "--add-data", ((Join-Path $stage "themes") + ":themes")
    )
    foreach ($file in $examples) {
        $bundleArgs += @("--add-data", ((Join-Path $stage $file) + ":."))
    }

    Push-Location -LiteralPath $stage
    try {
        & $Python -m PyInstaller @bundleArgs $entry
    }
    finally {
        Pop-Location
    }
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller failed with exit code $LASTEXITCODE."
    }

    $bundle = Join-Path $dist "NEURALROT"
    foreach ($file in @("README.md", "LICENSE") + $examples) {
        Copy-Item -LiteralPath (Join-Path $root $file) -Destination $bundle
    }

    $notices = Join-Path $bundle "third-party"
    New-Item -ItemType Directory -Path $notices | Out-Null
    $base = & $Python -c "import sys; print(sys.base_prefix)"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not locate the Python license."
    }
    Copy-Item -LiteralPath (Join-Path $base "LICENSE.txt") -Destination (Join-Path $notices "python-LICENSE.txt")
    $licenseScript = Join-Path $stage "licenses.py"
    Set-Content -LiteralPath $licenseScript -Encoding ASCII -Value @'
from importlib.metadata import distribution
for name in ("windows-curses", "pyinstaller"):
    package = distribution(name)
    for entry in package.files or ():
        if ".dist-info" in str(entry) and entry.name.lower().startswith(("license", "copying", "notice")):
            print(f"{name}|{package.locate_file(entry)}")
'@
    $licensePaths = & $Python $licenseScript
    if ($LASTEXITCODE -ne 0) {
        throw "Could not collect dependency licenses."
    }
    foreach ($line in $licensePaths) {
        $name, $file = $line -split "\|", 2
        $noticeName = "$name-" + (Split-Path $file -Leaf)
        Copy-Item -LiteralPath $file -Destination (Join-Path $notices $noticeName)
    }

    New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
    Copy-Item -LiteralPath $bundle -Destination $destination -Recurse
    Write-Output (Join-Path $destination "NEURALROT.exe")
}
finally {
    Remove-Item -LiteralPath $stage -Recurse -Force
}
