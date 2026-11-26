# Prepara la versión web de LITHIO (la que abren los iPhone y las computadoras).
#
# Compila la app en modo producción (más liviana y rápida que la de Expo en
# desarrollo) en lithio_mobile\dist-web. El servidor la sirve en /app, en la
# misma dirección que la API: un solo link para todos, sin depender de Expo.
#
# Lo llama publicar_actualizacion.bat después de cada cambio de la app (1-2 minutos).

$ErrorActionPreference = 'Continue'
Set-Location (Join-Path (Split-Path -Parent $PSScriptRoot) 'lithio_mobile')

Write-Host '==> Compilando la version web (1-2 minutos)' -ForegroundColor Cyan
$env:EXPO_WEB_BASE_URL = '/app'
& npx expo export --platform web --output-dir dist-web --clear
$code = $LASTEXITCODE
Remove-Item Env:EXPO_WEB_BASE_URL
if ($code -ne 0) { Write-Host 'ERROR: no se pudo compilar la version web.' -ForegroundColor Red; exit 1 }
Get-ChildItem -Path 'dist-web' -Recurse -Filter '*.map' -File -ErrorAction SilentlyContinue | Remove-Item -Force
# Expo deja las fuentes en dist-web\assets\node_modules, y Railway nunca sube carpetas
# llamadas node_modules (la web quedaba en blanco). Se renombra a "vendor" y se
# actualizan las rutas dentro del código generado.
$nm = Join-Path 'dist-web' 'assets\node_modules'
if (Test-Path $nm) {
  Rename-Item -Path $nm -NewName 'vendor'
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  Get-ChildItem -Path 'dist-web' -Recurse -File -Include '*.js','*.html','*.json' | ForEach-Object {
    $t = [IO.File]::ReadAllText($_.FullName)
    if ($t.Contains('assets/node_modules/')) { [IO.File]::WriteAllText($_.FullName, $t.Replace('assets/node_modules/', 'assets/vendor/'), $utf8) }
  }
}
Write-Host 'Version web lista: el servidor la muestra en /app.' -ForegroundColor Green
