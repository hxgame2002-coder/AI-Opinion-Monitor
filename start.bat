@echo off
chcp 65001 >nul
title EventMonitor 舆情监测系统 - 一键启动

cd /d "C:\Users\hxgam\Desktop\EventMonitor"

set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

echo ================================================================
echo   EventMonitor 舆情监测系统 - 一键启动
echo ================================================================
echo.
echo  [基本信息]
echo   运行目录:  %cd%
echo   采集间隔:  每 10 分钟
echo   日报时间:  每天 09:00（上海时区）
echo   同步目录:  E:\舆情报告\
echo     +-- 日报\    日报 PDF
echo     +-- 周报\    周报 PDF（周一生成）
echo     +-- 事件池\  事件池 xlsx（按日期命名）
echo.
echo  [运行状态]
echo   调度器正在运行，请保持本窗口开启
echo   关闭本窗口 = 停止调度器
echo   实时日志请在下方查看
echo.
echo ================================================================
echo.

python scheduler.py

echo.
echo ================================================================
echo   调度器已退出，可以安全关闭本窗口
echo ================================================================
pause >nul
