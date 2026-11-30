# Activates ESP-IDF v4.3 in the current PowerShell terminal.
# Usage (from the EdgeSense-LLM folder):   . .\idf-env.ps1
# Then: cd ESP32-CSI-Tool\active_sta ; idf.py build

$env:IDF_PATH = "C:\esp\esp-idf"
$env:IDF_TOOLS_PATH = "$env:USERPROFILE\.espressif"
# Force the IDF Python 3.9 venv; otherwise export.ps1 picks the system Python 3.14, which lacks IDF packages
$env:IDF_PYTHON_ENV_PATH = "$env:IDF_TOOLS_PATH\python_env\idf4.3_py3.9_env"
$env:PATH = "$env:IDF_PYTHON_ENV_PATH\Scripts;$env:PATH"

# ESP-IDF needs git; use the copy bundled with GitHub Desktop if git isn't on PATH
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    $bundledGit = Get-ChildItem "$env:LOCALAPPDATA\GitHubDesktop\app-*\resources\app\git\cmd\git.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if ($bundledGit) { $env:PATH = "$($bundledGit.DirectoryName);$env:PATH" }
}

& "$env:IDF_PATH\export.ps1"
