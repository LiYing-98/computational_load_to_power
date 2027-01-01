# 原 Step2 情景迁移

本节仅转换配置，历史检查点使用[断点协议](recovery.md)所述的原版本核验。

在完整工程的 revision_1_1_1 目录下调用原项目 Python 3.12 环境。以下示例会新建一个命名目录，旧文件保持原样。

~~~powershell
python -B -X utf8 migrate.py --source ../configs/C.json --out local/我的园区 --policy preserve
python -B -X utf8 migrate.py --source ../configs/C.json --out local/我的园区额定 --policy rated
~~~

source 指旧业务绑定 JSON，站点和主机路径按绑定文件所在目录解析。out 指 revision_1_1_1 下此前不存在的目录，请放在 local 下，避免混入正式清单或执行包。已有目录即使为空也拒绝。转换器不会覆盖配置、正式结果或研究原件。输出为 scenario.json、device.json、plant.json 和最后生成的 migration.json 回执。正式运行使用 scenario.json，如下所示。

~~~powershell
python -B -X utf8 run.py resolve --config local/我的园区/scenario.json
python -B -X utf8 run.py simulate --config local/我的园区/scenario.json --hours 1 --run park --out local/园区演算
~~~

1. preserve 保留原限值键的存在状态。显式正数、null 与缺键分别回执为 explicit、null、omitted。后两者用物理卡额定回退。rated 明确删除旧限值和对应说明，记录历史取值。原限值为零、负数、布尔、非有限、向量或错误单位时，即使选择 rated 也先拒绝，避免掩盖原件问题。
2. 旧站点的 control.initial_C、control.q_initial 必须分别与 initial.T_C、initial.Q_prev_kW 一致。冲突时先修正工作副本。迁移后仅保留 initial 作为初值入口。hold_s、recovery_tol_K、recovery_tol_kWe 未参加现行专业求解，原值进入迁移记录。其余有效设置原样保留。
3. 不复制全局压力文件和精度文件。压力倍率另由新版显式试验设计启用，精度采用经核定的新版词表。恢复切点、时长、缓存、明细和运行名由运行入口给定。未识别字段、错层或重复键会报错。
4. 迁移核验绑定、业务元信息、组、库存、主机、推理档案及设施静态约束。迁移回执为 VALIDATED_TEMPLATE，未加载预测权重或执行功率预测。实际运行入口还会核验全量业务安排、可调用性及所需工件。任何中途写入失败后，缺少 migration.json 的目录都不能视作完成。

## 回归

[31 条测试记录](../audit/migration.json) 包括 A～D 各两种迁移策略与已发布模板的逐值对照、用户改值保留、850 W 目标卡的限值路径和 17 项预期拒绝。回归前后逐件核对旧模板和 revision_1_1_1 配置摘要。该测试是静态迁移验证，不能计作年度轨迹。执行前确保本地工作目录 local 已存在。从 revision_1_1_1 带日志重跑，测试在新临时目录生成输入和输出。

~~~powershell
python -B -X utf8 -c "import sys;sys.path.insert(0,'tests');from runner import N,call;call('migration',N/'tests/migration.py')"
~~~
