# HPE Power Advisor 与 DL380a Gen11 补查

2026-12-20 UTC。对应 GL18 和线索 L16。目标为 2 卡或 4 卡 L40 / L40S PCIe 风冷服务器的厂商整机空闲输入估计。

1. 使用独立无登录 Edge 会话访问 [Power Advisor](https://poweradvisorext.it.hpe.com/?Page=Index)，HTTP 200。页面显示 Revision 17.1.0，日期 7.Dec.2026。截图和交互记录仅留本地。
2. 入口列出 HPE ProLiant Servers 和 Idle Input Power、Utilization Power、Max Load Input Power 等栏位，尚无配置结果。首次使用先显示 HPE Power Advisor License Agreement。第 3 条要求代表他人接受许可者具备相应权限。本次未代为同意，也未绕过页面进入配置，停止于此处。不能将空白输出视为零，亦未证实选择器支持本次目标卡型。
3. 继续检索公开配置示例、厂商环境声明、EPA 和 SPECpower。Power Advisor 旧示例为 Gen9，105.2 W 不属于本机型。EPA 2667933、HPE 环境声明、SPECpower 两次测试均有同系列主机参考，但不具备目标 L40 或 L40S 的实装证明。不同文档使用的配置和协议不同，也不能将 DL380a Gen12 的单项 APA 差额按卡数添加给 Gen11。
4. 对 GL18 仍需向厂商索取经确认的机型和实际 CPU、内存、GPU 数量及料号、输入电压、电源模块与冗余、散热与运行策略、开机空闲定义和 Idle Input Power 报表。取得后单列厂商估算，禁止当作同条件整机实测或非 GPU 基准。

[复核条目](results.csv)列出各来源和可核实的上下文。未附第三方报告原文。
