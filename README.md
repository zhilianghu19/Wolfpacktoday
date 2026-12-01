# Wolfpack Today

NC State 学生的 Windows 桌面小组件。首页并排显示日程和任务，可以查看 Moodle 公告，也可以问课程助手最近有哪些截止日期。

**[下载 Windows x64 版（ZIP）](https://github.com/zhilianghu19/Wolfpacktoday/raw/refs/heads/main/downloads/WolfpackToday-Windows-x64.zip)** · [English](README.en.md)

## 下载和运行

1. 下载 **WolfpackToday-Windows-x64.zip**，在文件资源管理器里右键选择 **全部解压**。
2. 打开解压后的文件夹，双击 **WolfpackToday.exe**。移动程序时请移动整个文件夹，保留旁边的助手程序、DLL 和 `ui` 目录。
3. 点 **··· → Settings → Connect → Sign in to Moodle** 连接学校账号。要使用课程助手，到 **Moodle → Model** 选择模型。

支持 Windows 10/11 x64，需要 .NET Framework 4.8 和 [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。普通用户无需安装 Python、Node.js 或 Git。

## Google Calendar 和 Gmail

公开下载包含 Google 集成代码。要启用登录按钮，需要为自己的部署启用 Calendar API（读取邮件还需要 Gmail API），创建 Google OAuth **Desktop app** 客户端，将下载的文件命名为 `google-oauth-desktop.json`，放在 **CourseAgent.exe** 旁边，再重新启动组件。读取日历、写入日历和读取邮件分别授权。压缩包不含用户账号或令牌。

[功能与源码构建指南](WOLFPACK.md) · 本项目基于 [OyangDer 的 Still Today](https://github.com/OyangDer/still-today)，沿用 [MIT 许可证](LICENSE)。
