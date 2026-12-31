# 参数清点文件约定

独立核验文件为 REV/audit/parameter_index.json。顶层是 JSON 数组，每行表示一个语义参数，不是每条业务数据各写一份。可以由正式注册表无损导出。正式登记应保留主任务书要求的适用范围、值域、单位、缺失与覆盖规则、实际消费者、默认来源等。本文件只核对字段路径覆盖和所指测试编号存在于行内的情况。

- 每条含非空字符串 id（唯一）、kind、owner、unit、consumer、policy、test_ref，以及字符串数组 before、after。无量纲可写 1。无运行消费者的说明项写明档案用途，移除字段在 policy 和 consumer 中说明原位置与替代方案。test_ref 指实际证据索引。
- kind 可取 input、recommended、derived、upstream、model、experiment、metadata、contract、retired。input 和 recommended 另有 tests 对象，键 baseline、change、omitted、invalid 各指向实测用例 ID。其他类别仍需按主任务书给出适配的保护、拒绝或回归证据。
- before 收录原 14 个配置文件中本语义参数的所有叶路径，取 prior/pa_core/fields.json 中 file 与 path，用 # 连接，如 hosts_A.json#limit_W。after 收录 REV/configs 目录所有 JSON 生效配置和试验模板的相应叶路径，目录分隔符用 /。数组按 0 起编号，嵌套用点连接，未展开的 null、空对象和空数组算一个叶节点。字段名含点或井号时须先通过不含歧义的配置投影导出并保留映射。
- 每个 before 或 after 路径在各自集合中恰好出现一次。合并、分拆或替换用唯一主条目归口，在额外映射表保存所有依赖关系。新增或删除时另一侧可为空数组。两侧都为空时补非空 non_file，注明 API、CLI、代码默认、模型内部档案或上游文件字段等来源。
- 配置目录放 JSON 情景和模板，运行结果放 results，描述接口结构的文件放 contracts。若本地工程使用其他配置存储形式，可另建只读同义投影目录，完整留存来源和实际文件。不要落下项目外部可用的配置路径。

检查脚本不会判定某个分类是否合理，也不会替代实际测试或代码扫描。R6 必须再查每个用例 ID、输入、运行回执、断言、计数和证据摘要。禁止把所有字段并成一个条目以满足覆盖计数。
