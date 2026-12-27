# Task source handoff — 2026-12-26

> **2026-12-27：缺文件请优先走 [公开资产重建流程](PUBLIC_ASSETS.md)。**
> 该流程提供固定 commit/revision/大小/SHA-256 的下载和统一输入物化，不再要求
> 朋友寻找一个尚未交付的 private 包。下面的小包仍保留为历史题面和源码依据；
> 新生成的输入必须作为新版本冻结，不能冒充找回的 H20 fixture。

[Download the source package](https://github.com/micky-li-hd/RSI-Science-Bench/raw/refs/heads/main/downloads/rsi-science-task-sources-20261226.tar.gz)
· [SHA-256](https://github.com/micky-li-hd/RSI-Science-Bench/blob/main/downloads/rsi-science-task-sources-20261226.sha256)

## 这次实际提供什么

这份包提供十道题保留下来的原始题面、训练入口和 verifier 源码，方便部署者
直接查看任务定义。ProteinMPNN 和 FNO 另附固定原始提交中的运行所需源码及
上游许可证；这两题的输入由脚本固定种子生成，不需要下载额外训练数据或权重。
包内没有历史 agent 优化、报告、其他模型试次、API 凭据或原始 Trace。

本包是 **task-sources-20261226**，不是完整的 `rsi-science-frozen-v1`，也不是
已校准的双 A100 正式发布。其他八题缺失的 reference、checkpoint、数据或
运行适配记录在包内 `TASK_STATUS.json`。哈希校验成功只表示文件传输完整，
不表示这些缺失项已经补齐。Python/CUDA 依赖及环境镜像不在本包中。

此前交接文档中的 `rsi-science-frozen-v1` 是计划交付的完整快照名称，尚未交付。
无需继续寻找这个名字的公开下载地址。公开源码和权重可以由部署 Agent
按固定版本下载；训练目标、样本选择和评测规则应先依据本包核对，再统一冻结。

## 包内目录

```text
tasks/<task>/instruction.md       原始题面（历史 setting）
tasks/<task>/*workload.py          固定输入和训练逻辑
tasks/<task>/*judge.py             原始独立比较、计时与收益门槛代码
tasks/<task>/MANIFEST.sha256.json  本次交付文件的校验清单
tasks/proteinmpnn/reference/      固定原始计算模块、README 和 MIT 许可证
tasks/fno/reference/              固定原始 neuralop 代码、元数据及许可证
tasks/{proteinmpnn,fno}/UPSTREAM.json  提交号和源码范围
pilots/proteinmpnn_two_rank/      已在两张 A100 验证过的功能性入口
TASK_STATUS.json                 各题现有文件和仍缺的资产
PACKAGE_MANIFEST.sha256.json      整个交付包的 SHA-256 清单
historical_commands.json         历史 verifier 参数，供迁移核对
```

## 下载与校验

以下操作不启动 LLM，也不需要 API key：

```bash
curl -fL -o rsi-science-task-sources-20261226.tar.gz \
  https://github.com/micky-li-hd/RSI-Science-Bench/raw/refs/heads/main/downloads/rsi-science-task-sources-20261226.tar.gz
curl -fL -o rsi-science-task-sources-20261226.sha256 \
  https://github.com/micky-li-hd/RSI-Science-Bench/raw/refs/heads/main/downloads/rsi-science-task-sources-20261226.sha256
sha256sum -c rsi-science-task-sources-20261226.sha256
tar -xzf rsi-science-task-sources-20261226.tar.gz
cd rsi-science-task-sources-20261226
python3 verify_frozen_bundle.py --source-root tasks --projects proteinmpnn fno
```

## 先跑 ProteinMPNN 双卡功能检查

在已配置 PyTorch/CUDA、NumPy 和 NCCL 的双卡主机上，从解压目录运行：

```bash
CUDA_VISIBLE_DEVICES=0,1 torchrun --standalone --nproc_per_node=2 \
  pilots/proteinmpnn_two_rank/a100_v2_proteinmpnn_workload.py \
  --tree tasks/proteinmpnn/reference \
  --warmup 1 --steps 2 --out runs/proteinmpnn-ddp-pilot.json
```

这是部署功能检查。默认 global batch=8、每 rank batch=4；检查结果中的
`world_size=2`、两个 `rank_proofs` 的 GPU，以及最终 state hash 一致性。
`pilots/proteinmpnn_two_rank/VALIDATION.md` 记录了此前两次相同运行的结果。
这一步不产生正式模型成绩，也没有替代 Harbor 隔离验收。

本次发布包已在 Linux 上实际解压，并通过 ProteinMPNN/FNO 文件清单校验。
2026-12-26 使用包内 ProteinMPNN 入口，在 2×A100-SXM4-40GB 上完成了上述
两 rank 功能检查：两个 rank 的状态 SHA-256 相同，loss 与此前检查一致。
原始功能检查输出见
[pilot JSON](downloads/proteinmpnn-two-rank-pilot-20261226.json)。FNO 此次只做了
源码校验和语法检查，没有声称完成其双卡训练。

历史单卡 workload 调用了 `git rev-parse HEAD`。恢复成实际工作区时，需要先
对无 `.git` 的原始源码生成仅含 baseline 的新 Git 快照，再复制为 candidate。
使用仓库 `scripts/bootstrap_clean_git.py` 配合其受限工作区要求完成；上游真实
提交由 `UPSTREAM.json` 记录，不能混入旧 agent 历史。校验应在这一步之前执行。

## 给部署 Agent 的说明

先读实际题面和 workload，不凭任务名称另选训练目标：FNO 使用脚本中的
64×64 smooth-field operator pairs；ChemBERTa 是固定采样 ESOL SMILES 的
masked language modeling；PyG 的准备脚本固定取前 1,024 个 QM9 图。
双 A100 新题的配置可以重新制定，但须先确认、版本化和冻结，并让所有模型
使用相同任务。其余八题缺少的资产不得因为当前文件哈希通过就标记齐备。
全部十题的两卡训练入口、独立 verifier 和 Harbor 放行仍按
[A100_DDP_V2.md](https://github.com/micky-li-hd/RSI-Science-Bench/blob/main/A100_DDP_V2.md) 执行。
