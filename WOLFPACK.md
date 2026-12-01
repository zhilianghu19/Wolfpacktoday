# Wolfpack Today

面向 NC State 学生的 Windows 10/11 x64 桌面日程小组件，基于 OyangDer 的 [Still Today](https://github.com/OyangDer/still-today) 开发。项目保留原来的首页、任务、月历、专注计时、托盘和中英文界面，支持 Google Calendar、Moodle 和 NC State 校园活动订阅。

## 开始使用

1. 从 [GitHub](https://github.com/zhilianghu19/Wolfpacktoday/raw/refs/heads/main/downloads/WolfpackToday-Windows-x64.zip) 下载 Windows ZIP，全部解压后双击 **WolfpackToday.exe**。将整个文件夹放在一起，其中的 DLL 和 ui 目录是运行依赖。系统需要 .NET Framework 4.8 和 Microsoft Edge WebView2 Runtime。
2. 在右上角打开 **··· → Settings → Connect**。应用启用 Google 登录后，点 **Sign in with Google**，在系统浏览器中选择账号并允许读取日历。返回组件会自动显示主日历和 Google 中勾选显示的其他可读日历。
3. 日历同步范围为过去 90 天至未来 366 天，包括重复事件的各次安排。连接后会立即刷新，点日期即可查看当天的安排。
4. 在同一区域点 **Sign in to Moodle** 登录学校账号，或点 **NC State events → Search events** 搜索 Get Involved 上公开的学生活动。活动页支持日期、关键词和原始详情链接，打开时每十分钟刷新。学校总日历订阅位于 **Other subscriptions**。
5. 小组件运行期间每 10 分钟刷新，点顶栏同步图标可立即刷新。网络出错时保留上次成功的日程。右上角可隐藏窗口，点击系统托盘图标可恢复。设置可管理置顶、开机启动、语言、订阅移除。任务与专注页保留原有的个人待办和计时功能。

## 登录 Moodle

点 **··· → Settings → Connect → Sign in to Moodle**，打开 NC State 2025–27 学年课程站点。在系统浏览器完成学校登录、双因素验证，再允许浏览器打开 Wolfpack Today。这个过程使用 Moodle 移动端的官方登录回调。应用只接收配对成功的服务 token。

登录成功后，打开 **Library / 课程资料**，按课程、公告、作业、syllabus 筛选。Tasks 和月历显示同步到的作业。对有权限且截止日在前后 60 天的作业，程序查询个人提交状态、延期和已发布成绩。每个公告论坛读取最近 40 个讨论；学期内名称含 syllabus 或 course outline 的可读取 PDF、DOCX 和文本资源会进入资料库。若资料嵌在课程网页、扫描图像或外部网盘，可手动导入文本版。使用 RSS 或 iCal 连接时，读取范围由对应订阅决定。

## 使用课程助手

打开 **Moodle → Announcements** 可查看逐条通知摘要，展开 Sources 核对来源。同步会收集 Moodle 公告与未来一周的公开校园活动。设置的 **Connect → Gmail** 可单独授权只读访问，读取近 30 天来自 NC State、匹配课程代码或教学主题的邮件；摘要服务会收到相关内容。相同事项的公告和邮件可合并成一条，彼此独立的事项各有摘要。Model 页显示最近一次生成通知摘要的模型和时间。Google Cloud 发布项目还需启用 Gmail API 并配置 gmail.readonly 授权范围。

**Important dates** 展示即将到期的 Moodle 作业；连接模型后，每次同步还会分批从公告、课程大纲和重要日期资料中摘录日期原句。点资料标题可核对全文，也可按课程点 **Extract next dates** 立即处理下一批。资料更新后会重新提取。**Tasks → To do** 与首页待办只显示未到期或没有截止时间的待办。

1. 在 **Moodle → Model** 选择模型服务。初始模型地址和 ID 均为空。可通过已安装的 Codex CLI 登录 ChatGPT，在 **Claude** 填写 Anthropic API key，或在 **Custom API** 填写支持工具调用的兼容接口地址、模型 ID 和密钥。Claude 和自定义接口的密钥在本机分别加密保存。
2. 在 **Library** 导入 PDF、DOCX、TXT、Markdown、EML，或粘贴原文。填写正确的课程和发布日期，多份资料才可以按时间比较。相同课程下重新导入相同标题会更新原资料。
3. 在 **Ask** 选择课程，例如问「Project 2 原来什么时候交？最新公告有没有改期？」。展开 **Evidence & tool calls** 可以核对原文。需要记录日期时说「请为这个截止日准备日历草稿」，或从资料详情点 **Review dates**。同名事项与不明确的日期应先核对。可自动写入的日期需要有明确年份。
4. 在 **Ask** 可询问「下周校园有什么活动？」。助手能够调用 **search_campus_events**，实时读取 Get Involved 的公开活动。**Events** 标签可以直接查公开活动，无需模型密钥。仅向校内成员开放的活动以登录学校网站后看到的列表为准。
5. 在 Home 可以直接聊天。助手会在需要时查询课程、日程和待办，或者生成草稿。比如说「提醒我明天下午三点复习 PSY 400」，打开任务草稿后确认保存。课程截止日期草稿带有原文和日期，可点 **Save to widget** 保存。若生成草稿后课程资料发生变化，先重新生成。

## 保存到 Google Calendar

月历中点 **+ → Save to → Google Calendar · Wolfpack Today** 可以直接创建事件，包括全天和带起止时间的安排。首次写入先到 **Settings → Connect → Save events to Google Calendar** 单独授权。成功的日程可以在月历中重新打开并修改，也可以在同一账号的 Google Calendar 中查看。选择 **This device** 会在本机保存。

**日常使用**：在助手的日期草稿点 **Save in Google Calendar**，或在有日期的任务详情点 **G↗**。系统浏览器打开 Google 官方事件编辑页，自动带入标题与时间。选自己的账号和目标日历，然后点 **Save**。这个入口也适用于只使用 Moodle、尚未配置模型的用户。每次打开的是新的 Google 草稿，请避免重复保存同一项。

**直接保存或更新**　在 **Settings → Connect → Save events to Google Calendar** 单独授权写入。应用在你的账号中维护名为 **Wolfpack Today** 的日历。同一事项再次确认时更新原事件。你可以在设置里分别断开读取和写入，也可在 Google 账号中撤销授权。

**开发者发布配置**　在应用所属的 Google Cloud 项目启用 Calendar API、配置同意页面、创建 Desktop app 类型的 OAuth 客户端。将下载的配置命名为 `google-oauth-desktop.json`，随发布版放在 `CourseAgent.exe` 旁边。测试模式需添加测试账号，面向其他用户发布时需满足 Google 的发布与验证要求。读取使用 `calendar.readonly`，按需写入使用 `calendar.app.created`。普通用户直接点击登录即可。 [Google 桌面应用 OAuth 流程](https://developers.google.com/identity/protocols/oauth2/native-app)

课程原文与已确认记录保存在本机 SQLite 数据库。模型密钥、Moodle token、私密 RSS URL 和 Google 离线凭据使用当前 Windows 用户的 DPAPI 加密。发问时，所选提供商会收到问题和工具检索出的摘录或日程。普通同步和手工导入在模型调用之外进行。

## 源码入口

| 位置 | 用途 |
| --- | --- |
| agent/course_agent.py、library.py、connections.py | Python 检索与工具调用、本地资料、Moodle 和 Google 连接 |
| host/MoodleSignIn.cs、host/CourseAgent.cs | 学校登录回调和独立助手进程 |
| host/Program.cs、host/WidgetForm.cs | C# 程序入口、桌面窗口和 WebView2 |
| host/Bridge.cs、host/Secrets.cs | 界面与 Windows 通信、订阅链接的凭据存储 |
| ui/src/views/Sources.svelte | Moodle、校园活动、连接状态和连接错误 |
| ui/src/lib/ncsu.ts | NC State 公共订阅地址与 Moodle 链接校验 |
| ui/src/lib/state.svelte.ts、ics.ts | 定时刷新、读取订阅和保存日程 |
| ui/src/lib/agenda.ts | 将数据整理成首页和月历使用的日程 |

应用状态存放在当前 Windows 用户的 LocalAppData/WolfpackToday 目录，私人订阅链接保存在 Windows 凭据管理器的 WolfpackToday 名称空间。首次启动默认关闭开机自启。

## 从源码构建

使用 Windows x64、.NET 10 SDK、Node.js 24 LTS 和 pnpm。在 ui 目录依次运行 `pnpm install --frozen-lockfile`、`pnpm run check`、`pnpm test`、`pnpm build`。在 Windows Python 3.12+ 虚拟环境中安装 `pip install -r agent/requirements.txt pyinstaller`，再从源码根目录运行 `./agent/Build-Agent.ps1 -Python <该环境的 python.exe>`。然后运行 `dotnet build host/StillToday.csproj -c Release`。可执行程序位于 host/bin/Release/net48。Google Drive 等网络盘若在安装依赖时出错，可把源码复制到本机磁盘编译。

上游桌面代码使用 MIT 许可证，原作者版权声明保存在 LICENSE。 [Moodle 日历导出说明](https://docs.moodle.org/en/Using_Calendar) · [NC State 校园日历](https://calendar.ncsu.edu/)
