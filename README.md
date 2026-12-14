# BoardLink · 多板系统与线束智能验证工具

#嘉立创EDA AI生态热身赛

**相机板换版后，原来的排线还能用吗？** 下面的例子中，10 条连接有 8 条保持正确。BoardLink 将另外两条追溯到 F01 的第 2、3 针，显示 SDA 和 SCL 在新子板上互换的位置。点击「定制线序」可预览转接方案，并保留原始结果供比较。

[演示视频与可操作报告](https://mrtian.github.io/BoardLink/) · [下载 MP4](https://raw.githubusercontent.com/mrtian/BoardLink/main/docs/BoardLink.mp4) · [测试记录](evidence/test-run.txt)

![三板系统中相机 B 版的两条异常路径](docs/preview.png)

## 安装与第一次运行

使用 Python 3.9 或更新版本的标准库，无需服务器、账号、模型密钥或 pip 安装。下载仓库 ZIP 后解压，在项目根目录打开终端，或执行下列命令。Windows 可把 python3 换成 py -3。

```sh
git clone https://github.com/mrtian/BoardLink.git
cd BoardLink
python3 boardlink.py examples/straight.json --html local.html --csv wiring.csv --json result.json
python3 -m unittest discover -s tests -v
```

用浏览器打开 local.html。选中一行或一条彩线查看两端的位号、针脚、网络、约束和 PCB 源行号。顶部计数覆盖全部线束，表格跟随当前分支。候选方案在生成报告时计算，切换线束即恢复原始输入。更改源数据后需重新运行命令。

## 目标验收表

所有示例从 examples/ 读取 PCB，预期结果由独立的逐针断言核对。命令在仓库根目录运行，预期发现冲突或信息缺失时有意返回非零退出码。

|测试与命令|预期|实测记录|
|---|---|---|
|直连　`python3 boardlink.py examples/straight.json --html a.html`|1 至 6 针依次连接 VCC / SDA / SCL / CLK / RESET / GND|[6 通过](evidence/straight.txt)|
|反序　`python3 boardlink.py examples/reverse.json --html b.html`|针序 6 至 1，首末电源与地错接。点击同面排线恢复|[6 冲突](evidence/reverse.txt)，复验 6 通过|
|基线　`python3 boardlink.py examples/baseline.json --html c.html`|F01 六芯加 W02 四芯|[10 通过](evidence/baseline.txt)|
|改版　`python3 boardlink.py examples/revision.json --before examples/baseline.json --html d.html --csv pins.csv --json diff.json`|仅 F01 的 2、3 针受影响，W02 不变。候选顺序 1、3、2、4、5、6|[8 通过、2 冲突](evidence/revision.txt)，定制线序 10 通过。[CSV](evidence/revision.csv) / [差异 JSON](evidence/revision.json)|
|缺少基准　`python3 boardlink.py examples/missing.json --html e.html`|不给出猜测的目标针号。将副本中的 b1 从 null 改为 left 后重跑|[6 待确认](evidence/missing.txt)，补齐后 6 通过|

退出码 0 表示已声明的检查均通过，1 表示有冲突，2 表示无冲突但存在待确认项，3 表示输入或运行环境出错。可用于 CI。测试另覆盖断线、重复线芯、双输出、电压超界、缺失约束、日志更新与删除。

## 接入自己的嘉立创工程

1. 先用 `python3 boardlink.py --list MyProject/MyProject.eprj3` 或 `python3 boardlink.py --list MyProject/pcb/Base.epcb2` 列出可用位号和针脚。工具按[官方目录结构](https://github.com/easyeda/easyeda-eprj3-format)定位同级 pcb/ 下的文件。多 PCB 工程在配置的板对象中加入 `"pcb": "Base"` 来选择文件。
2. 复制 examples/straight.json，修改 boards。每个 file 是相对于该配置的文件路径。工程目录索引用于定位，网络直接取自 PCB 源记录。支持 COMPONENT、ATTR 的 Designator 与 PAD_NET 复合键关联，也支持按 J1.1 命名的独立 PAD。接口针号须从 1 连续编号。以源文件行为证据，按 ticket 和 client 选取更新记录。
3. 逐板填写 roles，将本板网络名映射到 rules 的角色名。未写别名的网络按同名规则查找。function 是跨板功能标识，如发送端 TX 与对侧 RX 都指向 UP。io 可选 out、in、io，v 为伏特区间。输出范围须落在输入容许区间内。两个双向口保守要求同区间。GND 单独处理。缺少网络或约束时显示待确认。
4. cables 每项有唯一 id 和两端 a、b，格式为 板名/位号。wire 的 map 按源针 1 至 N 列出目标针号，0 表示断线。当前要求等针数、点对点、每个端口仅用一次。
5. ffc 使用显式约定。把未扭转的排线展平，设 A 端标记面为基准。将两端图纸对齐到共同左右方向，a1、b1 表示各自观察图中的 1 脚位置 left 或 right。观察图与约定正视图相反时将 aView 或 bView 设为 back，默认示例为 front。contacts 为 same 或 opposite，表示接触面相对同面基准的翻转。每次 right、back 或 opposite 各反转一次，奇数次反序，偶数次直连。已经归一化的映射请直接用 wire，避免重复翻转。缺少任何一项时不猜测。装配定义需依据实物与手册核对，不能仅凭排线商品名称确定针序。
6. 执行检查。若本机安装了嘉立创专业版，可增加 `--eda "/path/to/LCEDA-Pro"`，分析前逐份调用 `format validate --file`。四份演示板在专业版 4.1.128.eafc08c8 下的校验摘要及 SHA-256 见 [format.json](evidence/format.json)。请为输出指定独立文件名，已有同名报告会被覆盖。

## 算法与边界

- 主程序只读 PCB。每个检查项以线束 ID 和源针号定位，比较端点、网络、角色及电气约束。差异不计文件名和行号的单独变化。仅当每个源针均有唯一兼容终点且终点互不重复时才展示定制方案。此方案可能需要转接板，不能直接当作可采购的排线。
- 演示工程是本项目新建的四份接口转接板 PCB 源文件，采用独立通孔焊盘、丝印和走线。相机和面板是接口应用场景。普通器件实例及 .eprj3 目录选择另有最小合成单测，尚未覆盖各种厂商工程和多分区、非数字针号、并脚或多节点总线。未进行生产打样或实板验证。
- 规则检查基于设计网名和用户提供的约束，无法证明物理铜箔连续、连接器机械匹配、时序、信号完整性或整机上电安全。只使用可信的本地输入，分享报告前检查所含网络名称和路径信息。
- 本次提交为离线工具生态版。开发时使用 Codex 辅助编程与测试。运行时没有接入大模型，不申报模型厂商验证。视频展示实际命令和界面测试录屏帧，附中文步骤说明。

## 许可

Copyright © 2026 mrtian. [GNU GPL v3.0 only](LICENSE) · SPDX-License-Identifier: GPL-3.0-only
