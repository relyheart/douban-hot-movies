@echo off
REM ============================================================
REM  豆瓣热映 - Windows 打包脚本
REM  双击运行或在命令行执行：build.bat
REM  产物：dist\DoubanHotMovies.exe
REM ============================================================
setlocal
cd /d %~dp0

echo [1/3] 安装依赖（含 PyInstaller）...
python -m pip install -r requirements.txt pyinstaller --quiet --disable-pip-version-check
if errorlevel 1 goto :fail

echo [2/3] 清理旧产物...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [3/3] 打包 exe（约 1~3 分钟）...
set ICON_ARGS=
if exist assets\app.ico set ICON_ARGS=--icon assets\app.ico
pyinstaller --noconfirm --clean --windowed --onefile --name DoubanHotMovies %ICON_ARGS% src\main.py
if errorlevel 1 goto :fail

echo.
echo ==========================================
echo  打包完成：dist\DoubanHotMovies.exe
echo  上传到 GitHub Releases 的即为此文件
echo ==========================================
exit /b 0

:fail
echo.
echo [失败] 请检查上方错误信息（网络 / Python 环境）。
exit /b 1
