@echo off
chcp 65001 >nul
title 衣序 · 小队私发公网域名启动器
echo.
echo ==========================================================
echo   衣序 OOTD ATELIER — 启动小队公网 HTTPS 预览链接
echo   - 先确保本机 8000 端口后端已运行（可先双击 启动后端服务.bat）
echo   - 启动后复制下方 https://xxxx.trycloudflare.com 发给小队即可：
echo       /           -> On-the-Rack 衣架展厅 + 3D 试衣工作室
echo       /download/  -> 暗调衣柜推门软件下载官网
echo       /v1/*       -> 实时 FastAPI 后端接口
echo ==========================================================
echo.
"C:\Users\34429\cloudflared\cloudflared.exe" tunnel --url http://127.0.0.1:8000 --protocol quic --no-autoupdate
pause
