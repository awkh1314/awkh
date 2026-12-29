# AWKH MCP Personal Edition

**0.1.0-preview | 无中心后台、个人本地版 | Source available, noncommercial**

这是 AWKH 的独立轻量个人版，保留设备侧 Action Runtime 与任务回执思想，使用 MCP 标准 stdio 在自己的电脑运行。它不是商业平台源码，也不是官方共享服务的部署包。

- 无需 VPS、公共后台、账号注册、数据库、设备认领或生产 API Key。
- 默认只通过父 MCP 客户端的 stdio 通信，不监听 HTTP/TCP 端口，不主动连接 AWKH 云端，不包含远控后台。
- 默认只读；用户可以显式配置本地固定任务，AI 只能按任务名调用，不能生成任意命令、参数或 shell 字符串。
- 有明确工作目录限制，常见隐藏文件、密钥文件、路径穿越和符号链接会被拒绝。返回真实执行回执与耗时，而不是把派发当成功。

## 本地体验

Python 3.11+。进入本目录，建议创建虚拟环境，安装锁定依赖。

Linux / macOS：

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m awkh_personal --root /absolute/path/to/dedicated-workspace
```

Windows PowerShell：

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m awkh_personal --root 'C:\Users\YourName\AWKH-Workspace'
```

最后一条命令启动 stdio MCP 后一般会等待客户端输入，这是正常现象，不是网页服务。
请先创建独立测试目录，勿以系统根目录或整个主目录作为授权范围。

### 在 MCP 客户端中配置

使用支持本地 stdio 的客户端，按其配置文件格式填入启动命令。例如常见 JSON 格式：

```json
{
  "mcpServers": {
    "awkh-personal": {
      "command": "/absolute/path/to/venv/bin/python",
      "args": ["-m", "awkh_personal", "--root", "/absolute/path/to/dedicated-workspace"]
    }
  }
}
```

Windows 将 command 和 root 替换为本机绝对路径（JSON 内反斜杠需转义）。
如果使用 Codex、Cursor 或其他支持 stdio 的 MCP 客户端，按其对应配置方式添加上述命令及参数。仅支持远程 HTTP MCP 的客户端不能直接使用此版；不要为连接而暴露本机端口。

## 工具

| 默认工具 | 用途 |
|---|---|
| system_info | 操作系统、CPU 架构、可用内存等基础状态 |
| disk_usage | 授权目录所在磁盘容量 |
| filesystem_stat | 授权目录内相对路径元数据 |
| filesystem_list | 有界目录枚举，隐藏敏感路径 |
| filesystem_hash | 有界 SHA-256 文件校验 |
| process_list | 进程名称、状态、内存；不返回命令行、环境变量、用户名 |

文件工具只接受以正斜杠分隔的相对路径；哈希最大 64 MiB，列表最大 500 条，进程最大 100 条。默认不直接读取文件正文、不写入文件、不安装服务、不进行 GUI 控制。

## 可选：本人定义的本地任务

只有本机所有者显式提供 `--tasks /path/to/tasks.local.json` 时，才额外启用 `local_tasks` 和 `run_local_task`。
任务文件无需提交 Git，建议放在授权目录外；使用真实绝对可执行文件路径及静态参数。

```json
{
  "python-version": {
    "argv": ["/usr/bin/python3", "--version"],
    "timeout_seconds": 10
  }
}
```

Windows 示例可以改为本机 Python 的绝对 .exe 路径。客户端只能传入已有任务名，无法追加参数。
仅配置自己理解并审核过的短前台命令；命令以你的普通用户权限运行，实际命令可能访问网络、文件或其他系统资源。任务脚本不要包含凭证，不要使用交互式、守护或后台服务命令。任务运行有超时及输出上限，但它不是 OS 隔离或容器沙箱。某些子进程（尤其 Windows）可能超出直接子进程的控制范围。

## 隐私与安全

- 本版不访问网络、不收集遥测、不要求密钥。第三方 AI 客户端如何处理工具结果由其自身设置决定；诊断结果仍可能让客户端获知本机信息。
- 路径检查是最小权限防护，不是对恶意并发修改文件系统、卷挂载、硬链接或沙箱逃逸的完整安全保证。不要授权含机密资料、不可信可写目录或生产环境。
- 使用普通用户，不以管理员/root 运行，不把 stdio 转接到公开网络，不让陌生客户端连接；如需远程管理使用独立审核的商业/自托管产品。
- 个人版独立于正式共享平台及客户私有化版，不含多租户后台、生产授权、远程登记、云端运行状态或凭证。
- 本版为预览；已在 Linux/Python 3.12 运行 MCP 端到端验证。Windows/macOS 跨平台写法尚需实机验证，不宣称通过验收。

## 测试

```sh
python -m unittest discover -s tests -v
```

测试包含真实 stdio 初始化、工具注册与调用，以及路径安全、输出及超时控制。

## 许可

本目录原创代码按 [PolyForm Noncommercial 1.0.0](LICENSE) 公开源码，允许该许可证规定的非商业用途及修改、分发，商业使用需另获版权人授权。此为 source-available 非商业许可，不是 OSI 定义的开源。
第三方依赖遵循其各自许可。本目录的许可不延伸到 AWKH 商业后台、官方共享服务、未公开的私有化源码或其他产品。
