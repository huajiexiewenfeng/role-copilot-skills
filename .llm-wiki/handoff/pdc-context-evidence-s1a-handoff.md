# S1-A 项目绑定与冻结证据底座交接

- flow_id: `pdc-context-evidence-s1a`
- 状态来源：[需求 Flow Record](../requirements/pdc-context-evidence-s1a.md)；本页为交接摘要，不是第二份状态台账。
- 已验收本地代码：`ae08a4936813bcee412834ad2764be2eb4275e0f`，实现提交 `96fa34e`，保持原分支。
- 团队任务：`pdc-s1a-evidence-v0`；轮次 `pdc-s1a-evidence-20261004`。原 Worker 第二次提交 v26，Manager 接收 v27、验收 v28、关轮 v29。

## 实际交付

3 个模块提供不可变记录、S0 包字节校验、显式项目/checkout 绑定及 SQLite 元数据与独立正文存储。支持幂等重试、冲突拒绝、冻结历史读取与缺失/损坏校验；非 bool 的 read_only 在任何 IO 前拒绝。S0 原接口和测试未修改。

存储只证明包字节已保存并可校验；input_origin 固定 caller_supplied，observed_scope 固定 stored_pack_bytes_only，不证明实际查询、宿主接收或模型采用。

## 验证与原始证据定位

- trust_level: manager-reviewed-agent-local；不是外部审计或 CI 认证。
- Worker：产品根下 `python -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`，89 项中 88 通过、1 原 S0 symlink skip，exit 0；text/doc checker exit 0。
- Manager：原样 read-mode 探针 exit 0；两项新增 unittest 独立执行 2/2 通过，含 18 个子案例。原测试未削弱，真实文件/SQLite/跨进程路径与故障注入证据已审查。
- 20 个任务/受保护文件、3 份首轮审查材料与 14 份返工原始日志哈希一致；commit diff 和审查目标相对 HEAD 的检查 exit 0。
- 原始证据归属 Manager 任务 `01a06518-df3a-7651-9538-e5cb9c7bc2e8` 的 S1-A 交付目录：`worker-rework1-context-all.stderr.log`、`worker-rework1-delivery.json`、`manager-review1-read-mode-probe.py`、`manager-review2-verification.json`、`manager-review-2.md`、`manager-review2-closure-receipt.json`。不把工作站绝对路径写入项目知识。
- 项目没有启用独立 Wiki artifact registry、dashboard 或 Wiki Doctor，本次通过需求/计划/根索引登记，不创建额外系统。

## 边界与下一步

实际执行仅 Windows / Python 3.12.14；Python 3.11 执行、CI、网络盘与物理断电未验证，symlink 跳过不算隔离认证。没有安装、push 或发布；本次 Wiki 验收回写属于本地协调文档。

Worker 原生通知未发送，Manager 从授权台账接收；验收不补授报告许可，不重试旧 S0 拒绝通知。

S1-B/S1-C、查询接入、TraceEvent/ContextRun、Eval/Loop、业务试点及 RSI 收益均未完成。本段为后续采集与评估提供可复核证据底座；下一步先收敛 S1-B 查询采集任务书，确认后再派发。
