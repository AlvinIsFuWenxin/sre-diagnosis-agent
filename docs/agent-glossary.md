# 本 agent 的组件与术语（中英对照）

这份说明用中文解释本项目各部分怎么工作，并给出英文名和代码位置，方便用中文提问、用英文读代码。事实以代码为准；数字来自 `docs/progress.md` 记录的实测。

## 相关度闸门 (relevance gate)
代码：`retrieval/hybrid.py` 的 `HybridRetriever(min_vector_score=...)`。检索时先取向量检索的最高余弦分数；如果连最好的一条都低于阈值，就返回“没有结果”，而不是把弱相关的片段交给模型。SRE 话题的阈值是 0.67，`agent` 话题是 0.59，都是针对 `nomic-embed-text` 和各自语料校准的，换嵌入模型或语料就要重新校准。代价是偶尔把答得出的问题也挡掉（SRE 留出集上约保留 79%）。

## 混合检索 (hybrid retrieval, BM25 + 向量 + RRF)
代码：`retrieval/`。同时用关键词检索（BM25，中文按相邻两个字切分）和向量检索（pgvector，Ollama 的 `nomic-embed-text` 生成 768 维向量），再用 RRF（倒数排名融合）把两份排名合并。关键词擅长专有名词和报错字符串，向量擅长换一种说法的问题，合并后两边的漏检会互相补上。

## 护栏与回答来源标签 (GuardedAgent, answer source)
代码：`guardrails/guarded_agent.py`。它包在 agent 外面。输入侧：先判断是不是寒暄（是就用话题里的固定介绍回答，状态 `small_talk`，不调用模型），再检查提示注入（命中就拒绝，状态 `refused`），再给邮箱等个人信息打码。输出侧有两种策略，由话题文件的 `ungrounded` 决定：

- **`label`（目前两个话题的默认，开放策略）**：模型可以用自己的知识回答，但每条回答都标注来源，字段是 `source`：`docs`（引用了检索到的文档，且引用的片段确实被检索到过）、`tools`（来自集群或指标工具的结果）、`model`（模型自己的知识，未经核实，回答前面会加一行提示“【模型直接回答，未经文档或工具核实】”）。检索到了文档但回答没引用时，会提醒模型补引用并重试一次；引用了没检索到的片段会被删掉并改标为 `model`；空结果（`no results`、`no output`）不算依据。
- **`refuse`（严格策略）**：回答必须基于至少一次非空工具结果，否则换成固定的“找不到依据，所以不瞎猜”（状态 `no_evidence`）；检索到了片段却没引用，或引用了不存在的片段，就替换成“无法用检索到的依据支持回答”（状态 `declined`）。

选开放策略是用户的决定：严格策略让本地模型“什么都答不了”（17 题里 5 个有文档依据的问题被拒答）。开放策略的代价是 `docs` 标签只证明“引用的片段被检索到过”，不证明它真的支持答案：在不相关的问题上，模型偶尔引用一篇弱相关的页面并被标成 `docs`。

## 提示注入防护与个人信息打码 (prompt-injection guard, PII redaction)
代码：`guardrails/checks.py`、`guardrails/screen.py`。检查用的是正则规则，不是模型，所以快但不全面。用户输入里的注入话术会被拒绝；工具返回的内容（例如 Pod 日志）也会被扫描，因为日志是不可信数据，不能当作指令。

## 步数与 token 预算 (step and token budget, LoopAgent)
代码：`agent/loop.py`、`agent/types.py` 的 `Budget`。默认 agent 最多 6 步、20000 个 token。每一步是一次模型调用，模型可以一次要求调用多个工具；完全相同的工具调用只执行一次。预算用完而没有最终答案时，状态是 `budget_exhausted`，并附上已收集的证据摘要。7B 本地模型偶尔会反复调用工具直到预算耗尽。

## 对话记忆与会话 (conversation memory, sessions)
代码：`agent/memory.py`、`sessions.py`。请求带 `session_id` 才有记忆；会话存在 Redis，键形如 `session:<话题>:<id>`，默认保留 24 小时。最近 4 轮原文保留，超过 10 轮后更早的内容由模型压缩成摘要。不带 `session_id` 就是无状态的。

## 费曼导师与间隔复习 (Feynman tutor, spaced review)
代码：`tutor/`。流程是：你选一个概念，用自己的话解释，导师对照检索到的资料给出反馈：哪些说对了、缺了什么、哪里不对，并附出处。对每个“说对了的点”，导师还会单独核对资料是否真的支持，不被支持的点不会被表扬。评价结果写入进度，按 1、3、7、14、30 天的间隔安排复习（Leitner 方法）；资料里找不到的概念会被记为“资料缺口”，而不是硬评。导师评判质量在 12 条解释的小测试集上只有 58% 完全一致，不会把错的评成好，但只识别出 4 条错误里的 2 条。

## 只读集群工具 (read-only cluster tools)
代码：`tools/kube.py`。三个工具：`kube_get_pods`、`kube_describe_pod`、`kube_pod_logs`，只执行 kubectl 的 get、describe、logs，不经过 shell，资源名按 Kubernetes 命名规则校验以防注入参数，固定使用一份 kubeconfig 和一个 context（本地 kind 集群），20 秒超时，输出最多 4000 个字符。没有任何写操作工具。只有同时配置了 `SRE_AGENT_KUBE_KUBECONFIG` 和 `SRE_AGENT_KUBE_CONTEXT` 才会启用。

## Langfuse 追踪 (Langfuse tracing)
代码：`observability/`。每次请求产生一个 `agent.run` 根观测，下面挂 `retrieval.search`、`llm.complete`、`tool.run`。只记录状态、步数和 token 数，不记录问题和回答原文。自托管的 Langfuse 通过 `docker-compose.langfuse.yml` 在本机运行，只监听 127.0.0.1。

## AgentRunner：手写循环和 LangGraph (loop vs LangGraph)
代码：`agent/loop.py` 的 `LoopAgent` 和 `agent/graph.py` 的 `GraphAgent`。两者实现同一个接口 `AgentRunner.run(question, history=None)`，所以护栏、会话、评测和测试都不用改。`GraphAgent` 把同样的逻辑写成 LangGraph 状态图，并在写操作工具前多一个人工审批节点。用 `SRE_AGENT_AGENT_IMPL=graph` 切换，默认是 `loop`。在 17 题的黄金集上，两者逐题结果完全一致（都是 12/17），所以选哪个不是质量问题。

## 一次请求是怎么被处理的 (request path, POST /v1/ask)
代码：`main.py` 的 `/v1/ask`、`wiring.py` 的 `build_agent`。按顺序是：
1. **选话题和 agent**：请求里可以带 `topic`，默认是配置的话题；该话题的 agent 第一次用时才创建并缓存。没配置语料表时返回 503。
2. **取会话**：请求带 `session_id` 才从 Redis 读出这个会话的历史（键包含话题和会话号），否则无状态。
3. **输入护栏**（`GuardedAgent`）：先判断是不是寒暄（是就直接用话题里的固定介绍回答，不调用模型），再检查提示注入（命中就拒绝），再给邮箱等个人信息打码。
4. **循环**（`LoopAgent`）：把问题和历史交给模型，模型决定调用哪个工具：`search_docs` 做混合检索，集群工具读 Pod 状态和日志，`query_metrics` 读（模拟的）指标。如果模型没用工具就想直接回答，会被提醒先去查一次。工具结果先经过输出扫描，再还给模型；每一步都受 6 步、20000 token 的预算限制。
5. **输出护栏**：回答必须基于至少一次非空的工具结果，否则换成“找不到依据，所以不瞎猜”；检索到了片段就必须引用它们。
6. **保存和返回**：只有成功回答的这一轮才写回会话（问题先打码）；返回答案、状态、步数、用到的工具和 token 数。
7. **追踪**：配置了 Langfuse 时，整个过程记成一个 `agent.run` 观测，下面是每次模型调用、检索和工具调用，只记状态、步数和 token，不记原文。

## 记录与旁路评审 (interaction log, side reviewer)
代码：`interactions.py`、`reviewer.py`、`review_cli.py`。设置 `SRE_AGENT_LOG_INTERACTIONS=true` 后，每次问答和费曼对话写成 `.data/interactions.jsonl` 里的一行（git 忽略，默认关闭）：问题、回答（先打码个人信息）、来源标签、状态、用到的工具、步数、token、耗时，会话号只存哈希。聊天页面每条回答下有 👍/👎，写入同一个文件。旁路评审是一个独立进程（`uv run python -m sre_agent.review_cli --watch 300`），持续读取新记录，对每条用本地模型判断有没有帮助、有没有依据、问题类别，并建议缺什么资料，然后生成 `.data/review-report.md`：来源和状态的精确计数、耗时分位数、该补的文档（按建议主题归并）、没有来源或没答出的问题、失败、你的评分。计数是精确的；模型的逐条判断只是分流线索，不是度量。它和主 agent 共用同一个本地模型，所以每轮只评审少量记录。

## 话题 (topics)
代码：`topics.py`、`topics/*.toml`。一个话题文件决定检索哪张表、启用哪些工具、相关度阈值、找不到时的固定回答、自我介绍和费曼模式的推荐概念。目前有两个：`sre`（Kubernetes 排障、Pod 配置、Prometheus）和 `agent`（讲这个 agent 自己）。

## 语音与聊天页面 (voice, chat page)
代码：`voice/`、`voice_cli.py`、`static/chat.html`。聊天页面在 API 根路径 `/`，支持问答和费曼两种模式、朗读回答，以及可选的浏览器语音识别（默认关闭，因为 Chrome 会把录音发给 Google）。命令行语音循环用 faster-whisper 在本机识别，macOS 的 `say` 朗读。麦克风路径只在系统生成的语音上检查过。
