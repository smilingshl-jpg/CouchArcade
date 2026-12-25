# Runs every test file at the same time and fails if any of them fails.
# powershell -ExecutionPolicy Bypass -File tools\test.ps1

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$runs = foreach ($file in Get-ChildItem (Join-Path $root "tests\test_*.py")) {
    $log = Join-Path ([IO.Path]::GetTempPath()) ("arcade-" + $file.BaseName + "-" + $PID + ".txt")
    $p = Start-Process $python -ArgumentList "-m", "unittest", "tests.$($file.BaseName)" -WorkingDirectory $root `
        -RedirectStandardError $log -RedirectStandardOutput "$log.out" -WindowStyle Hidden -PassThru
    $null = $p.Handle      # keeps the exit code readable after it ends
    [pscustomobject]@{ Name = $file.BaseName; Process = $p; Log = $log }
}
$bad = 0
foreach ($run in $runs) {
    $run.Process.WaitForExit()
    $text = Get-Content $run.Log -Raw
    if ($run.Process.ExitCode -ne 0) { $bad++; Write-Output "FAILED $($run.Name)"; Write-Output $text }
    else { Write-Output ("ok     {0}  {1}" -f $run.Name, ([regex]::Match($text, "Ran .*").Value.Trim())) }
    Remove-Item $run.Log, "$($run.Log).out" -ErrorAction SilentlyContinue
}
if ($bad) { exit 1 }
