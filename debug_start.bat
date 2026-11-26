@echo off
setlocal
cd /d "%~dp0"
set POE2_WEBVIEW_DEBUG=1
start "PoE2 Trade Search Debug" "PoE2TradeSearch.exe"
