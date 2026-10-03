# ContextPack S0：内部捕获工具

这是开发者显式调用的只读工具，不是普通任务的强制步骤，也不是完整 Trace / Eval。

入口为 `scripts/pdc_context_cli.py`。参数要求 `--project-root`、`--project-id`、`--task-ref`；stdin 输入 UTF-8 JSON 选择数组。每项只含 `source_path`、`start_line`、`end_line`、`expected_sha256`。路径必须是声明根内的相对 POSIX 路径，不能包含反斜杠、冒号、空段、`.` 或 `..` 段；来源必须为 UTF-8 常规文件。行号从 1 开始且包含终止行，摘要为完整来源字节的 SHA-256 小写十六进制值。来源指纹不符时拒绝捕获，不自动改用新版本。

`project-id` 与 `task-ref` 透传调用者声明的引用，不提供业务身份认证。两者要求 1–128 个 ASCII 字符，以字母或数字开头，其余字符为字母、数字、`.`、`_`、`:` 或 `-`。

默认最多 64 项、每个来源 1 MiB、stdout 完整包 64 KiB，stdin 上限为 1 MiB。可用 `--max-source-bytes`、`--max-pack-bytes` 声明正整数字节预算。同一解析后来源路径在一包内只读取一次，各范围共享这次内容；不保证整个多文件来源树具有原子快照。工具不扫描项目、不自动补选、不改写文件、不连接模型、不写入状态数据库。请只输入已获授权且适合进入当前任务上下文的材料；工具不提供自动敏感内容识别或脱敏。

来源预算支持 `1..sys.maxsize-1`，上限取当前 Python 平台的可索引整数范围并预留 1 字节读取余量；超出范围返回 `invalid_budget`。单次读取按已观测文件大小限制请求长度，小文件不会因声明大预算而申请对应大小的缓冲区。

成功返回 `payload` 与 `payload_sha256`，退出码为 0。payload 的 `schema_version` 为 `pdc.context-pack.v0`。摘要覆盖按 UTF-8、键排序、紧凑分隔符序列化的 payload，不包含外层 JSON 或 stdout 的终止换行。entries 内保留所选文本的原始换行、选择顺序和重复选择。空选择数组返回空包，不证明知识缺失或质量合格。

捕获或输入错误时 stdout 为空，stderr 包含 `status=capture_error` 与稳定 reason，退出码为 2；参数错误由 argparse 报告，stdout 断连返回非零，可能为退出码 3。退出成功不证明模型接收或采用了内容。

`capture_origin=runtime_observed` 只表明程序捕获字节，`selection_origin=caller_declared` 表明清单由调用者声明，`observed_scope=selected_source_bytes_only` 限定捕获范围。来源摘要不证明语义正确；本工具不证明宿主全部读取顺序、全量上下文或召回质量。没有持久化的 stdout 不等于已保存的历史 Trace。

来源树应受控且不处于对抗性并发替换中。路径解析和指纹复核不能代替宿主权限或隔离。普通 query / develop / fix / finish 路由不因本工具存在而改变。

## 显式调用示例

以下 Python 片段以选定源码的 PDC 根为 cwd，选择已授权来源根内 `rules.md` 的第一行。先读取完整来源字节建立版本指纹，再用同一个解释器调用 CLI；若两次读取之间来源变化，CLI 会拒绝。调整来源根和范围属于调用者的选择。

```python
import hashlib
import json
import subprocess
import sys
from pathlib import Path

source_root = Path("/path/to/authorized-project")
raw = (source_root / "rules.md").read_bytes()
selections = [{
    "source_path": "rules.md",
    "start_line": 1,
    "end_line": 1,
    "expected_sha256": hashlib.sha256(raw).hexdigest(),
}]
result = subprocess.run(
    [sys.executable, "-B", "scripts/pdc_context_cli.py",
     "--project-root", str(source_root), "--project-id", "trial-project",
     "--task-ref", "task:trial-1"],
    input=json.dumps(selections, ensure_ascii=False).encode("utf-8"),
    capture_output=True, check=False,
)
sys.stdout.buffer.write(result.stdout)
sys.stderr.buffer.write(result.stderr)
raise SystemExit(result.returncode)
```

运行 `scripts/tests/test_context_pack.py` 与 `scripts/tests/test_context_pack_cli.py` 可验证库和无模型子进程输入输出。使用 `python -B -m unittest discover -s scripts/tests -p 'test_context_pack*.py' -v`；无法创建符号链接而跳过的测试必须单列，不能作为隔离通过证据。Python 3.11 的 Linux / Windows 支持仍需对应环境的真实测试，其他版本的本机通过结果不能代替它。
