# Charge les variables du fichier .env dans la session PowerShell courante.
# Usage (depuis la racine du projet) :  . .\scripts\load-env.ps1
Get-Content .env | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]*)=(.*)$') {
        $name = $matches[1].Trim()
        $value = $matches[2].Trim()
        [Environment]::SetEnvironmentVariable($name, $value, 'Process')
        Write-Host "Variable chargee : $name"
    }
}
