# 本地复审交付和版本锁

当前状态为独立审查候选。无发布、上传、标签或冻结操作。本说明用于本地交付与重新制包。

## 版本与入口

- 原始成果位于同级 revision。对照提交为 ff4f08b95282c2dfe53ac4f0777d85ad9cff0a60，原始 manifest.json 的 SHA-256 为 8053c2ef047776bc61c1c461de5cdc40bccb8c359606bd28d7a2d225d4a39b2b。上轮固定提交与研究工作树 HEAD 分开保存。未切换或覆盖现有工作树。
- 专项任务包 ZIP 原件和解压全文随附。版本为 JointPower-step2-revision-1.1。运行协议 JP2R-state-3，专业依赖原件的实际摘要见 [dependencies.json](contracts/dependencies.json)。原件和环境保护记录见 audit/protect。
- 复审 ZIP 为 review/JointPower_step2_revision_1_1_review.zip。review/receipt.json 为外层实读回执，review/offline_receipt.json 含逐命令退出、耗时和标准输出，review/SHA256SUMS.txt 分别列出三者的摘要。外层文件与 ZIP 同级独立提供。压缩包自身、外部回执、外部摘要不进入包内清单，manifest.json 不登记自身。外部摘要供传输校验，不能证明来源身份。
- 打开 [研究报告](reports/report.md)、[验收矩阵](acceptance_matrix.csv)和[原始验收索引](audit/tests.json)。各阶段的临时故障副本、缓存、解释器、私有权重均未纳入。

## 重建、解压和复验

在包含授权模型、业务和各历史基线的完整项目工作副本中，进入本版目录。确认已有目标 ZIP 在独立位置保留，使用下列命令。脚本将已存在的同名 ZIP 留在 local 的独立工作目录，重新构造清单、压缩包，空目录解压并逐件核对。再于解压副本做同长度篡改、还原验证，使用完整工程调用四场景查询和 450 秒续算。最后以解压副本自身代码在隔离标准库解释器运行完整离线核验，成功后生成包外回执及摘要。历史重建时 ZIP 时间信息和新进程计时可异，内容以逐件清单为准。

```powershell
python -B -X utf8 review/archive.py --final
```

独立审查方只需收到 ZIP 及上述包外文件。先在它们所在目录核对摘要，再解压到新目录。命令示例使用 PowerShell，最后一条只读核验在解压根目录内执行。无需另建业务、安装私有权重或重新生成回执。

```powershell
Get-Content -LiteralPath SHA256SUMS.txt | ForEach-Object {
  $hash,$file = $_ -split '  ',2
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file).Hash -ne $hash) { throw $file }
}
python -m zipfile -e JointPower_step2_revision_1_1_review.zip review_unpacked
Set-Location -LiteralPath review_unpacked
python -I -S -B -X utf8 review/offline.py
```

独立实算、只读验算与历史对照的区别见 [README](README.md)。清单之前的语义故障测试不依赖清单。不要在独立审查原件上运行 --record。人工扰动和重新预测请在副本内实施。
