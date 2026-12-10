# WorkBuddy WebFetch

> 在 WorkBuddy 客户端之外，用本机**已登录账号**调用其「网页读取」与「联网深度搜索」。
> Call WorkBuddy's web-fetch & agentic web-search from outside the desktop client, using the locally logged-in account.

![platform](https://img.shields.io/badge/platform-Windows-blue)
![python](https://img.shields.io/badge/python-3.8%2B-blue)
![deps](https://img.shields.io/badge/runtime%20deps-none-brightgreen)
![license](https://img.shields.io/badge/license-MIT-green)

## About

一个带搜索框的极简桌面小工具：

- 第一个框填**网址** → 返回该网页清洗后的 Markdown 正文；
- 第一个框直接填一个**问题** → 调用 WorkBuddy 的联网深度搜索，返回带参考来源的综合答案。

工具**不内置任何凭证**，运行时从本机**已登录的 WorkBuddy** 现场读取当前账号的 token，因此可以直接分发：
对方装了并登录 WorkBuddy 即可使用，取到的是他自己账号的凭证。

## Demo

![GUI 演示](docs/images/05.png)

## Features

- 🔀 **两种模式自动判别**：像网址就读网页，否则走联网搜索
- 🔑 **零内置凭证**，运行时现取当前登录账号的 token，可安全分发
- 🧩 **旁路、无侵入**：不开调试端口、不注入运行中的 WorkBuddy、不触发其反调试
- ♻️ 自动定位 WorkBuddy、自动获取与过期重取 token
- 📦 纯标准库实现（仅需 Python + Tk），无第三方运行时依赖

## How it works

> 纯技术说明，面向**自己拥有或已授权**的账号与环境。

1. **RunAsNode** — WorkBuddy 是 Electron 应用且 `RunAsNode` fuse 开启，可用
   `ELECTRON_RUN_AS_NODE=1 WorkBuddy-app.exe <script>.js` 以纯 Node 的**独立进程**运行；
2. **取设备密钥** — 在该进程里
   `process._linkedBinding("electron_browser_workbuddy_storage").loggerGet()`
   拿到本机设备密钥 `atRestSecretKey`（由原生模块经 Windows DPAPI 保管）；
3. **离线解 token** — 用 `SHA256(utf8(atRestSecretKey))` 作密钥，解开本机
   `auth/workbuddy-desktop.info` 中以 AES-256-GCM 加密的 `accessToken`；
4. **调用接口** — 带 token 请求
   `POST /agenttool/v1/webfetch` 或 `POST /agenttool/v1/agentic_search`（SSE 流式）。

整个取密钥过程不附加调试器、不开调试端口，因此不触发反调试，也不影响 WorkBuddy 的积分等功能。

<details>
<summary>原生模块定位（x64dbg）</summary>

![原生凭据模块字符串](docs/images/06.png)

![CryptUnprotectData 调用](docs/images/07.png)

</details>

## Usage

### 方式一：可执行文件

1. 本机已安装并登录 WorkBuddy（建议保持运行）；
2. 从 [Releases](../../releases) 下载 `WorkBuddyWebFetch.exe` 并双击；
3. 第一个框输入网址或问题，回车或点「读取 / 搜索」。

### 方式二：从源码运行

```bash
python wb_search_gui.py
```

> 需要 Python 3.8+（标准库 `tkinter`，无需额外安装）。

## Build

```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name WorkBuddyWebFetch --add-data "wb_extract.js;." wb_search_gui.py
```

## Project layout

```
wb_search_gui.py   GUI 主程序（定位 WorkBuddy + 取 token + 调接口）
wb_extract.js      在 WorkBuddy 进程内取 token 的脚本（打包时并入 EXE）
docs/images/       演示与原理截图
```

## Requirements

- Windows
- 已安装并登录 WorkBuddy 桌面端
- Python 3.8+（仅从源码运行时需要）

## 使用边界与免责声明

本工具是为了方便在客户端之外使用自己账号的联网搜索 / 网页读取而写，**不是**为批量运营、代刷或商业牟利设计的。

**可以用来做：**

- 操作你本人的、或他人明确授权给你的 WorkBuddy / 腾讯 CodeBuddy 账号；
- 在自己的设备或内网里学习、研究与自用。

**请不要用来做：**

- 批量注册 / 代注册 / 接码，或买卖、出租、交易账号；
- 盗号、撞库，或绕过实名、风控、地域限制等平台安全机制；
- 对外收费、转售、引流等任何盈利性用途；
- 其他违反 WorkBuddy / 腾讯服务条款、当地法律法规或侵犯他人权益的行为。

是否取得账号授权、使用是否合规，由使用者自行确认。因滥用、误用或越过上述边界导致的封号、数据丢失、服务中断或法律责任，均由使用者自行承担；作者与贡献者对使用者的行为不负责，也不提供任何形式的担保。

本项目与腾讯、WorkBuddy / CodeBuddy 官方无隶属或合作关系，相关商标归各自权利人所有。软件按 [MIT](LICENSE) 许可「按现状」提供。
