# Wolfpack Today

A Windows desktop widget for NC State students. See your schedule and assignments together, read Moodle announcements, and ask the course assistant about upcoming deadlines.

**[Download Wolfpack Today for Windows x64 (ZIP)](https://github.com/zhilianghu19/Wolfpacktoday/raw/refs/heads/main/downloads/WolfpackToday-Windows-x64.zip)** · [中文](README.zh-CN.md)

## Run the app

1. Download **WolfpackToday-Windows-x64.zip** and select **Extract All** in File Explorer.
2. Open the extracted folder and double-click **WolfpackToday.exe**. Keep the helper, DLLs and `ui` folder beside it. Python, Node.js and Git are only needed for development.
3. Open **··· → Settings → Connect → Sign in to Moodle** to connect your NC State account. To use the assistant, choose a model in **Moodle → Model**.

Runs on Windows 10/11 x64 with .NET Framework 4.8 and the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

## Google Calendar and Gmail

The public ZIP includes the Google integration. To enable the sign-in buttons, supply a Google OAuth **Desktop app** client for your deployment. Enable the Calendar API (and Gmail API for mail), save the downloaded client file as `google-oauth-desktop.json` beside **CourseAgent.exe**, and restart the widget. Calendar reading, calendar writing and Gmail access have separate consent steps. The portable package contains no user account or tokens.

## Development

Build the Svelte UI with pnpm, build the Python helper with PyInstaller, then compile the C# host. [Build instructions and feature guide](WOLFPACK.md)

Based on [Still Today by OyangDer](https://github.com/OyangDer/still-today). Distributed under the [MIT license](LICENSE).
