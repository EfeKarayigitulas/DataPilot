@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ==============================================
echo  DataPilot - tek tikla kurulum ve degerlendirme
echo ==============================================
set PY=python
where python >nul 2>nul || set PY=py -3
%PY% --version || (echo Python bulunamadi. python.org adresinden kurun ve "Add Python to PATH" kutusunu isaretleyin. & pause & exit /b 1)

echo.
echo [1/5] Paketler kuruluyor (birkac dakika surebilir)...
%PY% -m pip install -r requirements.txt || (echo Paket kurulumu basarisiz. & pause & exit /b 1)

echo.
echo [2/5] Veri setleri olusturuluyor...
%PY% -m eval.make_datasets || (echo Veri seti olusturulamadi. & pause & exit /b 1)

echo.
if defined OPENAI_API_KEY (
  echo OPENAI_API_KEY ortam degiskeninde bulundu: Google Gemini kullanilacak.
  set CHOICE=1
  goto :gemini
)
echo Hangi LLM kullanilacak?
echo   1 = Google Gemini (ucretsiz anahtar: aistudio.google.com/apikey)
echo   2 = Anthropic Claude (ucretli anahtar)
set /p CHOICE=Seciminiz (1 veya 2):
set /p KEY=API anahtarinizi yapistirin ve Enter'a basin:
if "%CHOICE%"=="2" (
  set ANTHROPIC_API_KEY=%KEY%
  set DATAPILOT_PROVIDER=anthropic
  set DATAPILOT_MODEL=claude-sonnet-5-5
  goto :run
)
set OPENAI_API_KEY=%KEY%
:gemini
rem Rapordaki sonuclar bu modelle olculdu (gemini-2.5 modelleri bu uc noktada 404 donuyor).
set OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
set DATAPILOT_PROVIDER=openai
if not defined DATAPILOT_MODEL set DATAPILOT_MODEL=gemini-3.5-flash-lite
:run
set PYTHONIOENCODING=utf-8

echo.
echo [3/5] Hizli deneme (3 soru)...
%PY% -m eval.run_eval --limit 3 || (echo Deneme basarisiz. Hata mesajini Claude'a yapistirin. & pause & exit /b 1)

echo.
echo [4/5] Tam degerlendirme (30 soru, 10-30 dakika surebilir)...
%PY% -m eval.run_eval || (echo Degerlendirme basarisiz. & pause & exit /b 1)

echo.
echo [5/5] Rapora sonuclar yaziliyor...
%PY% report\fill_report.py || (echo Rapor doldurulamadi. Yukaridaki mesaji okuyun. & pause & exit /b 1)

echo.
echo BITTI. Rapor: report\Final_Project_Report_DataPilot_filled.docx
echo Sonuc tablosu: results\ klasoru
start "" report
pause
