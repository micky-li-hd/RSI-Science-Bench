# 给第一位外部复现者的交付说明与执行 Prompt

> **2026-12-27 缺文件处理：** 不再等待 `rsi-science-frozen-v1`。先按
> [PUBLIC_ASSETS.md](PUBLIC_ASSETS.md) 运行公开资产准备脚本。部署 Agent 可以
> 联网下载所锁定的官方文件；正式被评测 Agent 不负责下载、选样本或改题。
> 两卡任务放行仍是独立门槛，不因资产校验成功就变成正式 PASS。

> **2026-12-26 实际交付更新：** 已提供[题目源码下载包与说明](TASK_ASSETS.md)，
> 包含十题原始题面、workload 和 judge，以及 ProteinMPNN/FNO 的固定上游运行源码。
> 完整 `rsi-science-frozen-v1` 尚未交付；这个名字不是另一个公开资源，
> 也不是朋友漏拿的附件。请先下载实际提供的包并查看 `TASK_STATUS.json`，
> 再按缺失清单准备资产。以下正式放行条件仍适用。

> **当前交付状态：可审查、可接手开发，尚不能直接启动正式 A100-DDP-v2 计分。**
> 公开 builder 目前对 10/10 题目 fail-closed；这不是朋友集群的参数问题。
> 旧 H20 verifier 的数值逻辑可以复用，但旧命令是 9 题单卡、Protenix 8 卡，
> 不满足新要求的“每题实际两张 A100 训练”。请勿为了跑通而去掉放行门槛。

以下整段可以复制给朋友的 coding agent。将尖括号中的路径/模型 ID 换成
朋友集群上的真实值，**不要把 API token、SSH 私钥或冻结数据贴进聊天**。

```text
你是 RSI-Science-Bench A100-DDP-v2 的第一位外部复现者。目标是在你自己的
集群用每题 2×A100 实际训练，完成 Harbor 隔离、独立 verifier 和 ATIF
轨迹，然后才运行正式 Model×Harness 试次。项目仓库：
https://github.com/micky-li-hd/RSI-Science-Bench

先阅读 README.md、A100_DDP_V2.md、HARBOR_FIRST_USER.md、
FRIEND_HANDOFF_PROMPT.md 和 scripts/a100_models.json。不要使用 H20 结果、
旧 A100 direct-host 命令或 a100-rerun-kit 来填新榜单。当前 builder 对全部
题目拒绝是预期行为；不允许只把 CUDA_VISIBLE_DEVICES 改成 0,1 或删除
READY_TWO_GPU_TASKS 检查来绕过。

第一阶段：先读 PUBLIC_ASSETS.md，用 scripts/prepare_public_assets.py 的
prepare/verify 准备公开输入。不要寻找额外的 private 包，也不要仅凭题目名
自行重新选数据和训练目标。下载、CPU 预处理和缺失依赖修复属于部署工作，
不启动付费 LLM，不计入 36,000 秒 Agent 优化试次。所有模型共用同一份物化目录、
PUBLIC_ASSETS.lock.json 和每题 MANIFEST.sha256.json。Protenix 先按指南准备
独立的预处理环境，再使用 --protenix-preprocess；未完成项必须保留，不得用
空目录或随机构造的张量冒充完整训练输入。

接着做环境预检并报告。确认同一节点 2×A100 的型号/显存、驱动、
NCCL、Docker+NVIDIA runtime、固定的 Harbor 版本、可到达的推理 endpoint、
镜像 digest。对这次新物化的输入运行 prepare_public_assets.py verify，
核验全部文件列表与哈希。缺一项就明确列出，不启动付费 agent 试次。

第二阶段（仍需维护者实现/验收，不是要求第一位用户自行猜规则）：逐题把训练
入口和独立 judge 改成真正的 2-rank DDP。冻结每题的
global/per-rank batch、累积步数、更新次数、种子、数据顺序、精度、loss 归约、
优化器/调度器；reference 和 candidate 必须完全同约。Protenix 必须重新
设计 2-rank recipe、分片和 checkpoint 校验，不能沿用 8-rank 命令。
每个 R-C-R arm 输出 world_size=2、global_batch、steps、mean_step_seconds、
rank_proofs[0/1]（rank、local_rank、device_index、A100 型号、GPU 峰值显存、
最终模型+优化器状态 SHA-256）；judge 还须记录每 rank 的 loss/状态/异常。
不能用“容器预留 2 卡”代替两卡实际运算。

第三阶段：在一个 Harbor task 上证明隔离和 verifier。agent 只可写候选代码；
独立 verifier image 有冻结 reference/fixture/judge，禁止网络。检查 Docker
socket、宿主 home、其他试次、verifier 私有文件和 API secret 对 agent 不可见。
对每题做两次 unchanged-candidate R-C-R 控制：exact=true、accepted=false、
reward=0；做一次单 rank/单 GPU 负控，必须拒绝且 reward=0。保留完整
final.json、evidence-check.json、rank 日志和失败输出。只有通过全部门槛后，
才把该题加入 READY_TWO_GPU_TASKS。不得修改 verifier 来放宽 exact 或阈值。

第四阶段：只对已放行的题运行正式模型。每格一次新容器、一次 36,000 秒
agent ceiling、--n-concurrent 1、--max-retries 0。使用
scripts/a100_models.json 中的精确 Model×Harness 版本与 route；不支持的
模型/自定义 Harness 标为 pending，不能悄悄换 alias。推理 key 只放集群
secret manager，agent 的网络仅放通推理端点，verifier 无网络。每格交付
Harbor job config、镜像 digest、ATIF trajectory、候选 diff、R-C-R final.json、
evidence-check.json、reward、两卡显存/利用率和失败日志。不要因慢或错误
反复试到 PASS；保留该单次结果。

每完成一题先给我一份简短状态：①环境/fixture 哈希；②双卡 rank 证据；
③两次 unchanged 控制；④单卡负控；⑤隔离探针；⑥Harbor ATIF；⑦可否放行。
任何一项缺失就停止该题正式计分并说明阻塞。不要发布私有 fixture、token、
未脱敏原始轨迹；不要把旧 H20 分数写入新 A100 榜单。
```

## 朋友需要准备的东西

1. 按 PUBLIC_ASSETS.md 生成并统一冻结的公开输入目录与 SHA-256 manifest；
   可以在部署阶段联网获取，也可以转移同版本离线 cache，不需要私有包权限。
2. 与两张 A100 兼容、含科学依赖的镜像 digest 和构建配方。
3. 他自己的推理 endpoint 和 secret 配置；不使用我们的旧 AIHub key。
4. 具体要跑的 Model×Harness 路由可用性确认。DSH/Antigravity 需要自定义
   Harbor adapter；不能用内置 Codex/Claude Code 代替。

## 最小预检（不启动 agent）

```bash
git clone https://github.com/micky-li-hd/RSI-Science-Bench.git
cd RSI-Science-Bench
nvidia-smi --query-gpu=index,name,memory.total,driver_version --format=csv,noheader
docker info
harbor --version
python3 -m unittest -v scripts/test_harbor_verifier.py
python3 scripts/prepare_public_assets.py prepare \
  --root /absolute/path/rsi-public-inputs-v2 --projects proteinmpnn fno
python3 scripts/prepare_public_assets.py verify \
  --root /absolute/path/rsi-public-inputs-v2 --projects proteinmpnn fno
```

`/absolute/path/rsi-public-inputs-v2` 替换为朋友集群的专用绝对路径。上述测试
只验证 verifier 的结构检查；不能替代真实两卡 R-C-R、Harbor lint、隔离探针
和 unchanged controls。当前版本运行 `build_harbor_task.py --task proteinmpnn`
会拒绝，这表示新 setting 尚未放行，不是需要在朋友集群上关掉的错误。
