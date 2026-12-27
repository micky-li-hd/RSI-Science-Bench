# Public task-input preparation (2026-12-27)

实测记录见 [PUBLIC_ASSETS_VALIDATION.md](PUBLIC_ASSETS_VALIDATION.md)。资产准备
与新的两卡正式训练验收是两件事；前者通过不会把后者自动变为 PASS。

这条路径替代“等维护者交付一个尚未组装的 private 包”。部署 Agent 可以在
正式实验开始前联网获取公开资源。**被评测的 Agent 不负责寻找数据或重定义题目。**

本发布名为 `public-assets-v2-20261227`：这是为新的双 A100 setting 重建的输入，
不是找回的 H20 快照，也不继承 H20 分数。源码、权重和外部文件都由
[`scripts/public_assets.lock.json`](scripts/public_assets.lock.json) 固定到具体
commit/revision、字节数和 SHA-256；没有浮动的 `main` 模型下载。

## 1. 准备和验证（不调用任何 LLM）

需要 Python 3.11+。先用普通 Python 完成下载与源码准备：

```bash
python3 scripts/prepare_public_assets.py list
python3 scripts/prepare_public_assets.py prepare \
  --root /absolute/path/rsi-public-inputs-v2 \
  --cache /absolute/path/rsi-public-download-cache \
  --projects proteinmpnn fno chemberta esm2 nucleotide_transformer hyenadna
python3 scripts/prepare_public_assets.py verify \
  --root /absolute/path/rsi-public-inputs-v2 \
  --projects proteinmpnn fno chemberta esm2 nucleotide_transformer hyenadna
```

下载有 TLS、大小和 SHA-256 检查；中断的 `.part-*` 不会成为成功缓存。
重复执行会核验已经完成的题，不覆盖候选代码或偷偷改变输入。现有完成题如有
额外文件或内容被修改，脚本会拒绝。需要重新构建时使用新的专用目录。
不要将此输入目录当作可写 candidate workspace。

QM9 三题共用同一份公开预处理输入。准备环境还须有 CPU 可运行的 PyTorch、
NumPy、以及 PyG 的 Python 依赖；脚本会从**固定源码**导入 PyG，不让它自行
下载另一份数据。可在单独的准备环境中安装依赖，勿修改正在训练的环境：

```bash
python3 -m venv --system-site-packages /absolute/path/asset-prep-venv
/absolute/path/asset-prep-venv/bin/python -m pip install -r scripts/asset-preparation-requirements.txt
/absolute/path/asset-prep-venv/bin/python scripts/prepare_public_assets.py prepare \
  --root /absolute/path/rsi-public-inputs-v2 \
  --cache /absolute/path/rsi-public-download-cache \
  --projects pyg_qm9 torchmd_qm9 schnetpack_qm9
```

如果集群本身没有 PyTorch，先在该独立环境中按集群 CUDA/CPU 方案安装 PyTorch；
本资产脚本不自动更换驱动、CUDA 或训练环境。网络受限时可在有网机器完成
下载，将整个 cache 目录和同版本仓库转给集群，再使用同一命令加 `--offline`。
**Cache 中没有 secret，不需要我们的 API key 或旧环境密码。**

准备步骤可以只用 CPU 版 PyTorch（本次实测 2.7.1），不用先配置双卡训练镜像。
为 cache 和一次完整输出至少预留 5 GiB 临时磁盘；它们本次分别约 1.1 GiB、
2.1 GiB。不要安装所有上游仓库的完整训练 requirements 来替代这个准备环境。

## 2. 哪些输入固定了

| 任务 | 固定输入与来源 |
| --- | --- |
| ProteinMPNN、FNO | 固定官方源码；原始 workload 中的确定性生成输入，不另选训练目标 |
| ChemBERTa | 固定公开 77M-MLM checkpoint；完整 1,128 行 ESOL SMILES，仍是 MLM 而非新建回归任务 |
| ESM-2 | 固定公开 35M checkpoint；锁定的 64 条 UniProt reviewed human FASTA，按 accession 顺序生成 `sequences.txt` |
| Nucleotide Transformer | 固定公开 50M checkpoint；小鼠 enhancer train 中按类、文件名字典序固定选择 64 negative + 64 positive，MLM 不使用分类标签 |
| HyenaDNA | 固定源码；作者 Zenodo 缓存中的 mouse enhancer v0 train/test/class 目录，保留原始类别 |
| PyG GINE | 锁定 PyG QM9 预处理包中的前 1,024 个图 |
| TorchMD-Net、SchNetPack | 同一 1,024 图中的前 128 个，4×32 batch，target=7；归一化统计用 1,024 图 |
| Protenix | 固定官方源码、5SAK mmCIF 和 common CCD 缓存；使用下节 CPU 预处理生成 bioassembly、indices 和明确标注的 query-only MSA |

ESM/NT 的序列不是恢复出的旧 `sequences.txt`。QM9 tensor 文件也是重新物化，
会记录准备时的 PyTorch 版本。所有模型必须使用**同一次冻结物化的目录**和相同
manifest，不得每个模型重新选一份样本。输入文件哈希和训练契约应一并进入任务 ID。

原始题面/workload/judge 来自已经发布且锁定哈希的源码包，保留供对照；其中的
旧单卡/八卡命令不是新的两卡命令。脚本只复制 baseline，不读取旧优化目录、
REPORT、Trace、其他模型结果或 `.git` 历史。

## Protenix

```bash
python3 scripts/prepare_public_assets.py prepare \
  --root /absolute/path/rsi-public-inputs-v2 \
  --cache /absolute/path/rsi-public-download-cache --projects protenix
```

它只下载约 453 MiB 的 common 缓存、5SAK 和固定源码，**不会启动官方全量
1.5 TB 数据下载**。不加预处理开关时会输出 `preprocessing-pending` 并返回 2；这表示还有
明确未完成项，不是让部署者关闭检查。

要完成派生输入，请在一个**新的专用输出目录**执行：

```bash
python3 -m venv --system-site-packages /absolute/path/protenix-asset-venv
/absolute/path/protenix-asset-venv/bin/python -m pip install -r scripts/protenix-preparation-requirements.txt
/absolute/path/protenix-asset-venv/bin/python scripts/prepare_public_assets.py prepare \
  --root /absolute/path/rsi-public-inputs-complete-v2 \
  --cache /absolute/path/rsi-public-download-cache \
  --projects all --protenix-preprocess
```

`prepare_protenix_fixture.py` 调用固定官方 `DataPipeline` 的真实结构过滤、解析
和 tokenization，不制造零张量替代训练数据。它生成 `5sak.pkl.gz`、
`indices_384.csv`、固定 5SAK ID 和每条蛋白的单行 query alignment。MSA 模式
为 **query-only（没有演化同源序列）**，template 模式为 **没有外部搜索命中**。
这与“找回原始 H20 MSA”不同，必须按新任务输入版本报告。

`PROTENIX_INPUT_CONTRACT.json` 保存相对路径、crop384、样本信息和依赖版本。
后续两卡 runtime 根据此契约解析本机路径；包内旧 `recipe.json` / 八卡入口只
用于历史对照，不能直接启动新计分。输入完整之后仍须完成两 rank 的
baseline/verifier 检查。若只下载了 raw 输入，`PREPROCESS_REQUIRED.json`
会保留缺失清单，脚本不会篡改它使其变绿。

## 3. 输出、离线移交和正式运行边界

```text
<root>/<task>/reference/             固定原始源码，无 Git 历史
<root>/<task>/model/                 适用任务的固定公开权重及 tokenizer
<root>/<task>/ASSET_STATUS.json      输入齐备情况；绝不是正式 PASS
<root>/<task>/MANIFEST.sha256.json   全文件列表和 SHA-256
<root>/PUBLIC_ASSETS.lock.json       发布锁定清单
<root>/PREPARATION_REPORT.json       本次准备成功、失败及未完成项
```

`prepare` / `verify` 返回 0 表示所选题输入完整且文件校验通过；返回 2 表示至少
一题失败或仍缺预处理。**无论返回什么都不会放行正式计分**，不会调用 LLM，也
不会启动 Harbor。`a100_ddp_released` 始终为 false。

资产完整之后，继续 [A100_DDP_V2.md](A100_DDP_V2.md) 的真实双卡训练、unchanged
controls、单卡负控、独立 verifier 与 Harbor 隔离验收。builder 目前仍不放行，
不要删除门槛。通过验收之前，不要消耗朋友的模型 API 额度去跑正式矩阵。

### 可选：确认三个公开 checkpoint 能离线加载

在另一个有 PyTorch 的专用 venv 中安装
`scripts/model-cache-check-requirements.txt`，然后执行：

```bash
python3 -B scripts/check_public_model_cache.py \
  --root /absolute/path/rsi-public-inputs-complete-v2 --project esm2 \
  --out /absolute/path/asset-checks/esm2.json
```

将 `--project` 分别换成 `chemberta`、`nucleotide_transformer` 检查其余两题。
脚本先校验 frozen 文件清单，然后从固定 Transformers 源码、固定本地权重做
一次 CPU forward，禁用 Hub 网络和隐式 token，缓存隔离到检查输出目录。
这不是训练或加速分数，也不是正式模型 API 调用。使用 `-B` 防止在只读源码中
生成 `__pycache__`。

## 维护者注意

`lock_public_assets.py` 仅用于维护者生成**新版本**锁文件，不是普通复现步骤。
禁止在每次模型试次之前运行它更新数据。可用以下离线测试检查路径穿越、链接、
篡改缓存、额外文件和假就绪标签：

```bash
python3 -m unittest discover -s scripts -p 'test_public_assets.py' -v
python3 -m unittest discover -s scripts -p 'test_harbor_verifier.py' -v
```

上游文档：[PyG QM9](https://pytorch-geometric.readthedocs.io/en/latest/generated/torch_geometric.datasets.QM9.html)、
[Genomic Benchmarks](https://github.com/ML-Bioinfo-CEITEC/genomic_benchmarks)、
[Protenix 数据预处理](https://github.com/bytedance/Protenix/blob/85767b811c40ed46e73a9b39519cf6bfca8701ba/docs/prepare_training_data.md)。
上游代码、模型和数据继续遵循各自许可；本脚本的存在不授予额外的再分发权利。
