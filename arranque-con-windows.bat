@echo off
REM Crea un acceso directo en Inicio para que Piko arranque y salude
REM al encender el PC. Para quitarlo: borra Piko.lnk de la carpeta Inicio.
cd /d %~dp0
powershell -NoProfile -Command "$w = New-Object -ComObject WScript.Shell; $s = $w.CreateShortcut([Environment]::GetFolderPath('Startup') + '\Piko.lnk'); $s.TargetPath = '%~dp0run.bat'; $s.WorkingDirectory = '%~dp0'; $s.Save()"
echo Listo: Piko arrancara con Windows y te saludara al abrirse.
pause
