param([string]$Python = 'python', [string]$Destination = (Join-Path $PSScriptRoot '../host/agent-bin'))
$ErrorActionPreference = 'Stop'
$build = Join-Path ([IO.Path]::GetTempPath()) ('wolfpack-agent-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force $build,$Destination | Out-Null
& $Python -m PyInstaller --noconfirm --onefile --name CourseAgent --collect-data tzdata --collect-data certifi --distpath $Destination --specpath $build --workpath (Join-Path $build 'work') (Join-Path $PSScriptRoot 'desktop.py')
if ($LASTEXITCODE -ne 0) { throw 'CourseAgent build failed.' }

