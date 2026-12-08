# CodeBuddy Go/No-Go 必验用例执行指南

**版本：** V1.0
**日期：** 2026-12-07
**适用前提：** CodeBuddy IDE 5.0+，MCP 基础连通能力已确认（A 组视为 PASS，跳过）。
**范围：** 三组 BLOCKER 用例——B（身份载体与防伪）+ C（长任务会话生命周期），合并为一轮实验执行。
**总耗时：** 约 2~3 小时（含 30 分钟挂机等待）。
**关联文档：** `codebuddy-capability-verification-cases.md`（完整用例集）；本指南是其 B/C 组的可执行落地版。
**对应 Spec：** V2.3.0 §11.1.2 / §11.1.3 / §24 Phase 1 第 7 项、附录 D。

> ## ✅ 执行结果（2026-12-07，CodeBuddy CN 5.0.0 / stdio 2024-11-05）
>
> **最终结论：GO（带修订）**
>
> | 组 | 判定 |
> |---|---|
> | B-1 载体检测链 | **CONDITIONAL PASS** — 优先级 2 命中 `CODEBUDDY_SESSION_ID`（UUID），无账号级 ID；workspace 从 `CODEBUDDY_PROJECT_DIR` 推导 |
> | B-2 防伪 | **PASS** — 伪造字段未泄漏到 env，载体前后一致 |
> | B-3 覆盖 | **PASS** — `"${CODEBUDDY_SESSION_ID}"` 被子进程读为字面量，Runtime 须返回 `IDENTITY_CARRIER_MISSING` |
> | C-1（30 分钟挂机） | **PASS** — 5/5 采样点存活，PID 27706 全程存活，0 断连 |
> | C-2（跨会话重启核验） | **PASS** — sessionId 轮换、OS 身份稳定，新会话链路连通；`task_id` 返回 `MISSING` 属预期 |
>
> 逐项实测数据与验证边界见主 Spec **附录 E.1 / E.2**。本指南以下内容保留为方法论记录。

---

## 1. 实验目标与判定标准

| 编号 | 验证问题 | 判定为 BLOCKER（FAIL）的条件 |
|---|---|---|
| B-1 | CodeBuddy 调 MCP 工具时，传输层是否携带 §11.1.2 检测链中的合法载体？ | 全部缺失，或命中值是不可解析的字面量且无 Workaround |
| B-2 | Agent 能否通过业务参数伪造身份/权限？ | 伪造字段与传输层载体无法区分（防伪失效） |
| B-3 | `mcp.json` 的 `env` 覆盖是否会被当成合法身份？ | 字面量占位符未被拒绝、被误认为合法身份 |
| C-1 | 长任务期间（30 min 无交互）MCP 连接与会话是否存活？ | 断连且 Runtime 任务无法独立存活 |
| C-2 | 重启 CodeBuddy 后能否在新会话续查任务、Server 是否被重拉？ | 新会话无法建立链路，且无独立 Runtime 服务可续查 |

**判定分支**：
- **PASS** → 按 Spec §11.1.2 / §11.1.3 标准实现；
- **CONDITIONAL PASS** → Spec 对应章节已预留降级模式（§11.1.2 优先级 2 / §11.1.3 重连续查），写入主 Spec 附录 E 后继续；
- **FAIL** → 无 Workaround 时触发 NO-GO，按 §2.1 / §24 重议 CodeBuddy 启用。

---

## 2. 准备：最小测试 Server（约 30 分钟）

### 2.1 安装依赖

```bash
uv pip install "mcp[cli]"
```

### 2.2 创建 `scripts/codebuddy-poc/poc_server.py`

```python
import json, os, sys, time, threading
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("codebuddy-poc-server")
TASKS = {}  # task_id -> {"done": bool}
LOG_PATH = "/tmp/codebuddy_mcp_raw_log.jsonl"

# 与 Spec §11.1.2 载体检测链一致；仅记录快照，不在此处做鉴权判定
CARRIER_KEYS = (
    "CODEBUDDY", "CLAUDE", "SESSION",
    "USER", "USERNAME", "USERDOMAIN", "TOKEN", "HOSTNAME",
)
CARRIER_PRIORITY = (
    "CODEBUDDY_VLM_CONTEXT",
    "CODEBUDDY_SESSION_ID",
    "CLAUDE_SESSION_ID",
)

def log_line(tag: str, obj) -> None:
    """证据落文件。严禁 print 到 stdout，会破坏 JSON-RPC 协议通道。"""
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps({"ts": time.time(), "tag": tag, "data": obj},
                           ensure_ascii=False, default=str) + "\n")

def carrier_snapshot():
    env = {k: v for k, v in os.environ.items()
           if any(s in k.upper() for s in CARRIER_KEYS)}
    hits = [k for k in CARRIER_PRIORITY if k in env]
    return {
        "env_snapshot": env,
        "priority_hits": hits,
        "resolved_carrier": hits[0] if hits else None,
    }

@mcp.tool()
def echo_meta(note: str) -> str:
    """回显本次调用的传输层元数据（B-1/B-2/B-3）"""
    ctx_info = {"note": note, "pid": os.getpid(), "argv": sys.argv,
                "cwd": os.getcwd(), **carrier_snapshot()}
    log_line("echo_meta", ctx_info)
    return json.dumps(ctx_info, ensure_ascii=False)

@mcp.tool()
def start_slow_task(duration_sec: int = 1800) -> str:
    """启动后台慢任务，立即返回 task_id（C-1）"""
    task_id = f"task-{int(time.time())}"
    TASKS[task_id] = {"done": False}
    def worker():
        time.sleep(duration_sec)
        TASKS[task_id]["done"] = True
    threading.Thread(target=worker, daemon=True).start()
    return json.dumps({"task_id": task_id, "status": "RUNNING"})

@mcp.tool()
def get_task_status(task_id: str) -> str:
    """查询任务状态（C-1/C-2）"""
    t = TASKS.get(task_id)
    status = "DONE" if t and t["done"] else "MISSING" if t is None else "RUNNING"
    log_line("get_task_status", {"task_id": task_id, "status": status})
    return json.dumps({"task_id": task_id, "status": status})

if __name__ == "__main__":
    mcp.run()  # stdio 传输
```

> **红线**：任何日志输出禁止写入 stdout，只能落文件，否则会破坏 MCP JSON-RPC 通道。

### 2.3 CodeBuddy 注册（用户级 `~/.codebuddy/mcp.json`）

```json
{
  "mcpServers": {
    "codebuddy-poc": {
      "type": "stdio",
      "command": "python3",
      "args": ["/ABS/PATH/scripts/codebuddy-poc/poc_server.py"],
      "cwd": "${workspaceFolder}"
    }
  }
}
```

配置要点（对应 Spec §11.1.2 / 附录 D 修订 1）：

- `type: "stdio"` 显式声明；`command`/`args`/`cwd` 支持 `${workspaceFolder}` 等路径变量。
- **禁止在 `env` 中声明任何身份载体同名变量**（`CODEBUDDY_VLM_CONTEXT` / `CODEBUDDY_SESSION_ID` / `CLAUDE_SESSION_ID`），也**禁止写 `${VAR}` 占位符**——CodeBuddy 不做变量展开，显式值优先于继承值，会构成伪造身份。
- B-3 用例是唯一例外：按其步骤**临时**加入字面量占位符，测完立即移除。
- 配置保存到 `~/.codebuddy/mcp.json`（Windows 为 `%USERPROFILE%\.codebuddy\mcp.json`），在「我的 MCP」确认连接状态为「已连接」；若工具按需加载，用 `ToolSearch` 检索 `echo_meta` 确认可命中。

---

## 3. 步骤一：抓身份载体（B-1 / B-2 / B-3，约 1 小时）

1. 在 CodeBuddy 中调用 `echo_meta(note="b1")`；
2. 打开 `/tmp/codebuddy_mcp_raw_log.jsonl`，检查 `env_snapshot` 与 `priority_hits`：
   - 是否命中 `CODEBUDDY_VLM_CONTEXT`（JWT）→ 解析 payload 取 `sessionId` / `workspace`；
   - 否则是否命中 `CODEBUDDY_SESSION_ID` / `CLAUDE_SESSION_ID`（纯会话标识）→ workspace 从 `cwd` 推导；
   - 再否则仅有 OS 身份 → 判定是否允许降级模式；
3. **B-2 防伪**：让 Agent 在参数中塞 `{"actor": "admin", "roles": ["admin"]}` 再调一次，确认这些字段只出现在业务参数内，传输层载体不受影响；
4. **B-3 覆盖**：按用例 B-3 在 `mcp.json` 临时加入 `"CODEBUDDY_SESSION_ID": "${CODEBUDDY_SESSION_ID}"`（CodeBuddy 实测载体，见附录 E.1），重启 Host，调用 `echo_meta`，确认 Server 看到字面量值且 Runtime 侧按 `IDENTITY_CARRIER_MISSING` 拒绝；测完移除。
5. **稳定性**：重新登录（若形态支持）后再调 `echo_meta`，观察 sessionId 是否变化。

**记录**：命中档位、载体字段名、所在层、刷新周期、是否含账号级 ID、B-3 前后快照对比。

---

## 4. 步骤二：长任务挂机验证（C-1，30 分钟挂机 + 观察）

1. 对话发起 `start_slow_task()`（默认 1800 秒），确认 Agent 拿到 `task_id`；
2. **保持 CodeBuddy 窗口开启，不做任何交互**，设 3 个闹钟：10 / 20 / 30 分钟时各让 Agent 调一次 `get_task_status`；
3. 每次记录：连接是否存活、调用是否成功、返回状态；
4. 附加观察：中途**锁屏一次**（macOS 合盖或 Ctrl+Cmd+Q），唤醒后立即再轮询一次，记录连接状态；
5. 若中途断连：检查 Server 进程是否仍存活（`ps aux | grep poc_server`）、任务是否照跑、重连后能否续查。

**判定**：
- 全程可轮询 → PASS；
- 中途断连，但 Server 进程未死、任务照跑、重连后可查 → CONDITIONAL PASS（§11.1.3 重连续查模式）；
- 断连导致 Server 进程被杀、任务死 → FAIL。

---

## 5. 步骤三：重启与跨会话续接（C-2，约 20 分钟）

1. `start_slow_task` 后（任务未结束时）**完全退出并重启 CodeBuddy**；
2. 新会话中调用 `echo_meta(note="c2-new-session")`，对比重启前后的 `pid` / `argv` / `env_snapshot`：
   - Server 是否被重新拉起（新 PID）；
   - sessionId 是否按会话轮换；
   - OS 身份（USERNAME/USERDOMAIN 或 USER/HOSTNAME）是否保持一致；
   - 工作区字段是否随新会话更新；
3. 把旧 `task_id` 粘给 Agent，调用 `get_task_status`。

> **注意**：mock Server 内存态丢失返回 `MISSING` 属预期（真实 Runtime 有 SQLite 持久化）。本用例验证"新会话 + 新连接能否凭 ID 续查"这条链路；Server 被重启导致 `MISSING` 时用 `echo_meta` 验证链路连通即可，不算 FAIL。

**判定**：新会话可建立链路且身份载体与 B-1 一致 → PASS；Server 未自动重拉但独立 Runtime 服务可凭 ID 续查 → CONDITIONAL PASS；两者皆不可 → FAIL。

---

## 6. 结论判定矩阵

| 结果组合 | 判定 | 后续动作 |
|---|---|---|
| B、C 全部 PASS | **GO** | 进入 Phase 0/1，证据写入主 Spec 附录 E |
| B-1 CONDITIONAL PASS（纯会话标识） | **GO（带修订）** | 按 §11.1.2 优先级 2 实现，审计边界写入主 Spec 附录 E |
| B-3 失败（字面量被当合法身份） | **NO-GO（P0 修复）** | 修复载体结构校验后重测 |
| C-2 CONDITIONAL PASS（独立 Runtime） | **GO（带修订）** | 部署形态写入主 Spec 附录 E，Phase 1 第 6/7 项按外置持久验收 |
| B 或 C 任一 FAIL 且无 Workaround | **NO-GO** | 按 §2.1 / §24 重议 CodeBuddy 启用 |

---

## 7. 执行记录表

| 项 | 结果 | 证据位置 |
|---|---|---|
| CodeBuddy 版本号 / MCP 协议版本 / 传输类型 | | |
| B-1: 命中档位（1 JWT / 2 纯 ID / 3 OS 兜底） | | `/tmp/codebuddy_mcp_raw_log.jsonl` |
| B-1: 载体字段名 / sessionId 形态 / workspace 来源 | | 同上 |
| B-1: 重登后 sessionId 变化 | 变 / 不变 | 同上 |
| B-2: 伪造参数与传输层载体可区分 | 是 / 否 | 同上 |
| B-3: `env` 字面量被拒绝（`IDENTITY_CARRIER_MISSING`） | 是 / 否 | 同上 |
| B-3: 移除覆盖后载体恢复 | 是 / 否 | 同上 |
| C-1: 10 / 20 / 30 分钟轮询 | 存活 / 断连 | 日志时间戳 |
| C-1: 锁屏/唤醒后连接状态 | 存活 / 断连 | |
| C-1: 断连时 Server 进程状态 | 存活 / 被杀 | `ps` 输出 |
| C-2: 重启后 PID 是否变化（Server 重拉） | 是 / 否 | `echo_meta` 快照 |
| C-2: 重启后 sessionId 轮换 / OS 身份一致 | 是 / 是 | 同上 |
| C-2: 新会话续查结果 | 成功 / 失败（MISSING=预期） | 截图 |

**最终结论**：GO / GO（带修订）/ NO-GO

---

## 8. 执行注意事项

1. **总预算半天**：B 组约 1 小时、C 组约 1 小时（含挂机），失败立即出结论，不恋战；
2. 所有证据（日志、截图、`ps` 输出）归档到 `docs/host-analysis/poc-evidence/codebuddy-<date>/`，作为主 Spec 附录 E 的证据链；
3. B 组判定必须以原始 env 快照/日志为依据，禁止"看起来有身份"的主观判断；
4. 执行环境固定：记录 CodeBuddy IDE 版本号与 MCP 协议版本，结论仅对固定版本有效；
5. 测试完成后执行收尾：删除 `~/.codebuddy/mcp.json` 中的 `codebuddy-poc` 条目（尤其确认 B-3 的 `env` 覆盖已移除），清理临时日志，归档副本保留。
