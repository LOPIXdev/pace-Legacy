# Run PACE in an isolated environment

Use a trusted Python 3.12 or newer supported installation. Set up a new virtual environment outside the repository with system site-packages disabled.

```powershell
$paceRuntime = Join-Path $env:LOCALAPPDATA 'PACE-runtime'
if (Test-Path -LiteralPath $paceRuntime) { throw 'Choose a new directory for the PACE runtime' }
py -3.12 -I -m venv $paceRuntime
$pacePython = Join-Path $paceRuntime 'Scripts\python.exe'
& $pacePython -I -m pip install -r .\requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'PACE dependency installation failed' }
& $pacePython -I -S -B .\pace_runtime.py
```

Set the owner ID and enabled service credentials in the repository's untracked `.env` or the launching process environment. Keep Notion access scoped to the intended resources. DeepSeek stays disabled until its own key is set. The checked-in `venv` is a historical artifact.
