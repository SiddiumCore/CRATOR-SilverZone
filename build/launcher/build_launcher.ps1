param([string]$Output = (Join-Path $PSScriptRoot '../../CRATOR.exe'))
$ErrorActionPreference = 'Stop'
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$installation = & $vswhere -latest -version '[17.0,18.0)' -products * `
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $installation) { throw 'MSVC 2022 C tools were not found.' }
$vcvars = Join-Path $installation 'VC/Auxiliary/Build/vcvars64.bat'
$source = Join-Path $PSScriptRoot 'crator_launcher.c'
$resources = Join-Path $PSScriptRoot 'crator_launcher.rc'
$Output = [IO.Path]::GetFullPath($Output)
$directory = Split-Path -Parent $Output
New-Item -ItemType Directory -Force -Path $directory | Out-Null
$object = Join-Path $directory 'crator_launcher.obj'
$compiledResources = Join-Path $directory 'crator_launcher.res'
# cmd runs the compiler environment and compiler only; filesystem operations stay in PowerShell.
$command = 'call "{0}" >nul && rc /nologo /i "{4}" /fo "{5}" "{6}" && cl /nologo /W4 /WX /O1 /MT /utf-8 "{1}" "{5}" /Fo"{2}" /Fe"{3}"' -f `
    $vcvars, $source, $object, $Output, $PSScriptRoot, $compiledResources, $resources
$command += ' /link /Brepro /SUBSYSTEM:WINDOWS /DYNAMICBASE /NXCOMPAT user32.lib kernel32.lib'
$compilerPath = $env:Path
try {
    $env:Path = (Split-Path -Parent $vswhere) + ';' + $compilerPath
    & $env:ComSpec /d /s /c $command
    if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed.' }
} finally {
    $env:Path = $compilerPath
}
Remove-Item -LiteralPath $object, $compiledResources
Get-Item -LiteralPath $Output | Select-Object FullName, Length
