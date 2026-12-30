@echo off
rem SPDX-License-Identifier: MIT
setlocal
title Blue Lagoon hybrid run
rem Scans a database on this computer and a file in Azure together, then removes
rem everything it made. It never touches any Linux or Azure resource you already have.

set "SELF=%~f0"
set "HERE=%~dp0"
set "WSL_UTF8=1"
set "LINUX=blue-lagoon-hybrid"
if not defined LOCALAPPDATA echo Windows did not say where your app data folder is. & pause & exit /b 1
set "WORK=%LOCALAPPDATA%\blue-lagoon-hybrid"
set "REPO=%USERPROFILE%\Documents\blue-lagoon-metadata-lab"
set "PROBLEM="
set "GROUP="
rem Some programs set this, and pass it on to whatever they open. It names a file for
rem logging secure connections. If that file cannot be opened, the Azure CLI fails with
rem "Permission denied". It is only cleared for this window.
if defined SSLKEYLOGFILE echo Note: SSLKEYLOGFILE was set to %SSLKEYLOGFILE%. It is ignored in this window.
set "SSLKEYLOGFILE="

echo Blue Lagoon hybrid run
echo.
echo This will, for about 10 to 20 minutes:
echo   - create a separate temporary Linux called %LINUX%
echo   - create one small storage account in your Azure subscription
echo   - scan both sides and write a report
echo   - delete the temporary Linux, the Azure storage and all working files
echo.
echo Your own Ubuntu and your other Azure resources are not touched.
echo The Azure storage exists for a few minutes and should cost very little.
echo.
choice /c YN /n /m "Start? Y = yes, N = no: "
if errorlevel 2 exit /b 0

where wsl >nul 2>nul
if errorlevel 1 set "PROBLEM=WSL is not installed. Run: wsl --install   then restart and try again." & goto stop
where az >nul 2>nul
if errorlevel 1 set "PROBLEM=The Azure CLI is not installed. Run: winget install Microsoft.AzureCLI   then open this file again." & goto stop
call az account show -o none 2>nul
if errorlevel 1 echo Sign in to Azure in the browser window that opens. & call az login -o none
call az account show -o none 2>nul
if errorlevel 1 set "PROBLEM=The Azure sign-in did not finish." & goto stop

rem Remove anything a run that was cut short left behind.
if exist "%WORK%\group.txt" echo Removing what the last run left behind & call :clean
if exist "%WORK%\group.txt" set "PROBLEM=The last run's Azure storage could not be deleted yet. Wait a few minutes and try again." & goto stop
wsl --unregister %LINUX% >nul 2>nul
if exist "%WORK%" rmdir /s /q "%WORK%"
mkdir "%WORK%\files"
if errorlevel 1 set "PROBLEM=Could not create %WORK%" & goto stop

echo.
echo [1 of 5] Preparing the files
if exist "%HERE%run.sh" goto fromrepo
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $t=[IO.File]::ReadAllText($env:SELF) -replace '\r',''; $p=[regex]::Split($t,'(?m)^#==FILE== (.+)\n'); for($i=1; $i -lt $p.Count; $i+=2){ $f=Join-Path (Join-Path $env:WORK 'files') $p[$i]; [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($f)); [IO.File]::WriteAllText($f,$p[$i+1],(New-Object Text.UTF8Encoding $false)) }"
if errorlevel 1 set "PROBLEM=The files could not be unpacked." & goto finish
goto linux
:fromrepo
xcopy /e /i /q "%HERE%." "%WORK%\files\hybrid" >nul
xcopy /e /i /q "%HERE%..\samples" "%WORK%\files\samples" >nul
xcopy /e /i /q "%HERE%..\docs" "%WORK%\files\docs" >nul
if not exist "%WORK%\files\samples\exports\orders.csv" set "PROBLEM=The files could not be copied." & goto finish

:linux
echo [2 of 5] Creating the temporary Linux
powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; $u='https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/'; $s=Join-Path $env:WORK 'sums.txt'; Invoke-WebRequest ($u+'SHA256SUMS') -OutFile $s -UseBasicParsing; $l=Get-Content $s | Where-Object { $_ -match 'base-amd64\.tar\.gz$' } | Sort-Object { ($_ -split '\*| +')[-1] } | Select-Object -Last 1; $h,$n=($l -split '[ *]+')[0,1]; $o=Join-Path $env:WORK 'linux.tar.gz'; Invoke-WebRequest ($u+$n) -OutFile $o -UseBasicParsing; if((Get-FileHash $o -Algorithm SHA256).Hash -ne $h){ throw 'The download does not match its checksum' }"
if errorlevel 1 set "PROBLEM=Ubuntu could not be downloaded." & goto finish
wsl --import %LINUX% "%WORK%\linux" "%WORK%\linux.tar.gz" --version 2
if errorlevel 1 set "PROBLEM=The temporary Linux could not be created." & goto finish
wsl -d %LINUX% -- touch /etc/blue-lagoon-temporary
if errorlevel 1 set "PROBLEM=The temporary Linux did not start." & goto finish
del "%WORK%\linux.tar.gz"

echo [3 of 5] Creating the Azure storage
rem Check that Azure answers before making anything.
call :online
if errorlevel 1 set "PROBLEM=Azure cannot be reached from this computer. Nothing was created there. Check your VPN or antivirus, then try again." & goto finish
set "TAG=%RANDOM%%RANDOM%"
set "GROUP=rg-blue-lagoon-hybrid-%TAG%"
set "ACCOUNT=lagoonhybrid%TAG%"
rem Write the name down first, so a run that is cut short can still be cleaned up.
>"%WORK%\group.txt" echo %GROUP%
>"%WORK%\account.txt" echo %ACCOUNT%
call az provider register --namespace Microsoft.Storage --wait -o none
if errorlevel 1 set "PROBLEM=Azure Storage could not be turned on for your subscription." & goto finish
call az group create --name %GROUP% --location canadacentral -o none
if errorlevel 1 set "PROBLEM=The Azure resource group could not be created." & goto finish
set "SCOPE="
set "ME="
for /f "delims=" %%i in ('az group show --name %GROUP% --query id -o tsv') do set "SCOPE=%%i"
for /f "delims=" %%i in ('az ad signed-in-user show --query id -o tsv') do set "ME=%%i"
if not defined ME set "PROBLEM=Azure did not say who is signed in." & goto finish
call az storage account create --name %ACCOUNT% --resource-group %GROUP% --location canadacentral --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 --https-only true --allow-blob-public-access false --allow-shared-key-access false -o none
if errorlevel 1 set "PROBLEM=The storage account could not be created." & goto finish
call az role assignment create --assignee-object-id %ME% --assignee-principal-type User --role "Storage Blob Data Contributor" --scope "%SCOPE%" -o none
if errorlevel 1 set "PROBLEM=Azure did not allow access to the new storage." & goto finish

echo Waiting for Azure to apply the permission. This can take a few minutes.
set /a TRY=0
:upload
set /a TRY+=1
call az storage container create --name exports --account-name %ACCOUNT% --auth-mode login -o none >nul 2>nul
call az storage blob upload --container-name exports --name orders.csv --file "%WORK%\files\samples\exports\orders.csv" --account-name %ACCOUNT% --auth-mode login --overwrite -o none >nul 2>nul
if not errorlevel 1 goto pass
if %TRY% geq 20 set "PROBLEM=Azure did not accept the file." & goto finish
timeout /t 20 /nobreak >nul
goto upload

:pass
set "UNTIL="
for /f "delims=" %%i in ('powershell -NoProfile -Command "[DateTime]::UtcNow.AddHours(2).ToString('yyyy-MM-ddTHH:mmZ')"') do set "UNTIL=%%i"
call az storage container generate-sas --name exports --account-name %ACCOUNT% --permissions rl --expiry %UNTIL% --https-only --auth-mode login --as-user -o tsv > "%WORK%\pass.txt"
if errorlevel 1 set "PROBLEM=Azure did not give a read-only pass." & goto finish

echo [4 of 5] Running the on-site half
wsl -d %LINUX% --cd "%WORK%" -- bash files/hybrid/run.sh
if errorlevel 1 set "PROBLEM=The run did not pass. The reason is shown above."

:finish
echo.
echo [5 of 5] Cleaning up
set "REPORT="
if not defined PROBLEM if exist "%WORK%\hybrid-result.md" set "REPORT=%TEMP%\blue-lagoon-hybrid"
if defined REPORT if exist "%REPORT%" rmdir /s /q "%REPORT%"
if defined REPORT xcopy /e /i /q "%WORK%\files" "%REPORT%" >nul
if defined REPORT copy /y "%WORK%\hybrid-result.md" "%REPORT%\docs\hybrid-result.md" >nul
call :clean
if exist "%WORK%" echo NOT finished: the clean-up could not be confirmed. Run this file again in a few minutes and it will finish.
if not exist "%WORK%" echo The temporary Linux, the Azure storage and the working files are gone.
if defined PROBLEM goto stop

echo.
type "%REPORT%\docs\hybrid-result.md"
echo.
if not exist "%REPO%\.git" goto keep
choice /c YN /n /m "Add this result to your public repo? Y = yes, N = no: "
if errorlevel 2 goto keep
cd /d "%REPO%"
git pull -q --ff-only
if errorlevel 1 echo Your repo folder could not be brought up to date. & goto keep
xcopy /e /i /q /y "%REPORT%\hybrid" "%REPO%\hybrid" >nul
if exist "%REPORT%\python" xcopy /e /i /q /y "%REPORT%\python" "%REPO%\python" >nul
xcopy /e /i /q /y "%REPORT%\docs" "%REPO%\docs" >nul
rem Replace the README only if you have not changed it yourself.
for /f %%h in ('git hash-object README.md') do if "%%h"=="abd5e7ccf196d140238a87ff862b371842fff57c" if exist "%REPORT%\README.md" copy /y "%REPORT%\README.md" README.md >nul
git add hybrid python docs README.md
git commit -q -m "Add hybrid run across on-site and Azure data"
git push
if errorlevel 1 echo The push failed. Open the repo folder and run: git push & goto keep
rmdir /s /q "%REPORT%"
echo Published.
pause
exit /b 0

:keep
copy /y "%REPORT%\docs\hybrid-result.md" "%USERPROFILE%\Documents\blue-lagoon-hybrid-result.md" >nul
rmdir /s /q "%REPORT%"
echo The report is in Documents\blue-lagoon-hybrid-result.md
pause
exit /b 0

:stop
echo.
echo STOPPED: %PROBLEM%
pause
exit /b 1

:online
set /a WAIT=0
:onlineagain
call az group list -o none >nul 2>nul
if not errorlevel 1 exit /b 0
set /a WAIT+=1
if %WAIT% geq 6 call az group list -o none & exit /b 1
echo Waiting for Azure to answer
timeout /t 15 /nobreak >nul
goto onlineagain

:clean
wsl --unregister %LINUX% >nul 2>nul
if not exist "%WORK%\group.txt" goto cleanfiles
set "OLD="
set /p OLD=<"%WORK%\group.txt"
rem Only ever delete a group with this script's own name.
if not "%OLD:~0,22%"=="rg-blue-lagoon-hybrid-" goto cleanfiles
echo Deleting the Azure storage, if any was made. This can take a minute or two.
call :online
call az group delete --name %OLD% --yes -o none 2>nul
set "LEFT="
for /f %%e in ('az group exists --name %OLD% 2^>nul') do set "LEFT=%%e"
if /i not "%LEFT%"=="false" exit /b 1
:cleanfiles
rmdir /s /q "%WORK%" 2>nul
exit /b 0

