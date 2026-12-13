param([switch]$Uninstall, [string]$SkillsDir)
$script = if ($Uninstall) { "uninstall.py" } else { "install.py" }
foreach ($name in @("python", "py", "python3")) {
    $app = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $app -or $app.Extension -ne ".exe") { continue }
    $prefix = @()
    if ($name -eq "py") { $prefix = @("-3") }
    & $app.Source @prefix -c 'import sys; sys.exit(sys.version_info < (3,11))'
    if ($LASTEXITCODE -ne 0) { continue }
    $arguments = @( (Join-Path $PSScriptRoot $script) )
    if ($SkillsDir) { $arguments += @("--skills-dir", $SkillsDir) }
    & $app.Source @prefix @arguments
    exit $LASTEXITCODE
}
throw "Python 3.11 or newer is required."
