# S1-B 查询采集与运行关联交接

- flow_id: `pdc-query-capture-s1b`
- 状态来源：[需求 Flow Record](../requirements/pdc-query-capture-s1b.md)；本页仅为交接摘要。
- 已验收代码：`5eac6234173b36c5d35cf88845d89bd1aad28dce`；实现提交 `102e369`，返工只调整并发测试与证据页。
- 原任务 `pdc-s1b-query-v0`，轮次 `pdc-s1b-query-20261004`；第二次提交 v39、Manager 接收 v40、验收 v41、关轮 v42。

## 实际交付

独立 TraceStore、实际 S0/S1-A 捕获编排、薄 CLI，以及默认关闭的 query Skill 可选步骤。将一次调用实际选定的原包字节、冻结引用、ContextRun 和有限 TraceEvent 关联；成功记录为 pack_stored，不是业务成功或模型采用。

Trace 与 EvidenceStore 使用互不包含的外置目录，保持 S0/S1-A 原接口及 schema 不变。支持同请求幂等重放、冲突拒绝、有限锁等待与 incomplete 边界；不观察整个会话，不接入通用 Agent Runtime。

## 验证与证据

- trust_level: manager-reviewed-agent-local；不是外部审计、CI 或发布认证。
- Worker 首轮组合：Windows / Python 3.12.14，`python -B -m unittest discover -s scripts/tests -p 'test_context_*.py' -v`，实际 133 项中 132 通过、1 项原 S0 symlink 跳过，exit 0。
- Manager 在 `5eac623` 独立执行未修改的 `manager-review1-concurrency-probe.py`，1/1 通过；执行 `python -B -m unittest discover -s scripts/tests -p 'test_context_capture.py' -v`，17/17 通过，exit 0。没有声称返工后重跑完整组合。
- 原 P2 是测试依赖 200 ms 调度假设，不是已证实的重复捕获。返工以有界握手覆盖 in-flight 与 completed-replay，保留真实双进程、单次实际捕获、完整正文、引用、事件数量/顺序及来源不变断言；审查未发现以弱化断言过测。
- 独立核对 3 个返工文件与 28 个保护文件，共 31 个指纹一致。Worker 的 44 份旧证据不变声明未冒充 Manager 的独立 44 文件审计。
- SB10 纯合成 Wiki 查询的两个实际原生命令已核对：读取仓库 query Skill 与运行新 capture CLI 均 completed/exit 0。1347 字节原包 SHA-256 为 `f67bdba5629537da3fe02749dd4876239329bd8966abff81772b11728bdcfe8d`，再次核对一致；不把工具返回当成模型采用证明。
- 原始证据归属 Manager 任务 `01a06518-df3a-7651-9538-e5cb9c7bc2e8` 的 S1-B 目录：`worker-context-combined-final.stderr.log`、`worker-rework1-delivery.json`、`controlled-query/native-tool-evidence.json`、`manager-review-2.md`、`manager-review2-verification.json`、`manager-review2-closure-receipt.json`。
- 本项目未启用独立 Wiki artifact registry、dashboard 或 Wiki Doctor；本次通过需求、计划、根索引登记，不创建额外系统。

## 边界与下一步

Python 3.11 执行、CI、网络盘/物理断电、安装后 Skill、生产试点、全查询覆盖、宿主接收及模型采用未验证。没有安装、push 或发布；Manager Wiki 收口仍是本地未提交的协调文档。通知许可不因验收补授。

S1-B 提供后续测量的输入，不提供 RSI 效果分数。知识准确性与上下文召回改善仍需独立标注、可比基线、Eval 和后续 Loop 验证。下一步是 S1-C 范围与设计确认；本轮没有派发 S1-C 开发。
