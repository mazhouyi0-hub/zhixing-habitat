# 知行 · ZhiXing Habitat

**同一项目换了智能体，已经验证的经验还能用。以前的经验开始误导工作时，系统也能自己退回去。**

[English](README.md) · [接入方式](docs/integration.md) · [验收规则](docs/decisions.md) · [隐私与权限](SECURITY.md)

知行给智能体提供一套可以在本地运行的项目记忆和试验工具。它能学会团队的简称，对比两种工作方法，在这台机器上实测哪种检索更快，并记录为什么采用、为什么撤回。安装者可以换模型、换客户端，保留自己项目的知识。

核心只需要 Python 3.11 及以上版本。它不调用云端模型、不训练权重、不读取聊天记录、不在后台运行，也不会自己改代码、改权限或执行知识卡里的命令。

## 一分钟看一次完整回放

下载单文件版 [habitat.pyz](https://github.com/mazhouyi0-hub/zhixing-habitat/releases/download/v0.1.0/habitat.pyz)，放到一个可写目录，运行下面两行命令。也可以直接下载该版本的[演示网页](https://github.com/mazhouyi0-hub/zhixing-habitat/releases/download/v0.1.0/replay.html)，在浏览器里打开。

```sh
python -I habitat.pyz demo --html replay.html
python -I habitat.pyz demo --json
```

打开新生成的 `replay.html`，点击右上角切换中文。示例会在临时目录中重新执行，并核对结果。以下数据全部是演示用的。

1. 工作室用“firefly”指代一份恢复渲染的检查单。两次纠正后，系统形成假设，先不启用。
2. 两个新问题都得到正确答案，一个无关问题也正确留空。另一个客户端现在能直接找到检查单。
3. 有人用这个词询问昆虫。可信的验收结果暴露误判，系统撤掉了这个联想。
4. 另一个试验比较简版与完整版工作方法。前三组新方法通过，第四组虽然最省，却漏掉了听音检查。系统恢复原方法。

## 放进自己的项目

**只用一个文件体验。** 在下载目录里新建一个名为 `studio` 的空文件夹。单文件版内置了 10 张虚构知识卡，可直接运行下面的命令。真实项目里请省略 `--example`。

```sh
python -I habitat.pyz --project studio init --auto --example
python -I habitat.pyz --project studio recall "恢复渲染"
```

如果希望直接使用 `zhixing` 命令，在新的 Python 虚拟环境中进入源码目录并执行：

```sh
python -m pip install .
zhixing demo
```

仅使用单文件版时，把下文的 `zhixing` 替换成 `python -I /完整路径/habitat.pyz`。首次试用建议使用干净的源码副本，方便读取随附样例。

```sh
zhixing init --auto --profile studio-v1
zhixing sync-note examples/handbook.md
zhixing recall "恢复渲染"
zhixing status
```

每个项目有自己的 `.zhixing/`。程序不会向上查找其他项目，也不会自动扫描硬盘。把示例换成自己的 [Markdown 知识卡](examples/handbook.md)，保留需要共享给智能体的内容。文档变更或失踪会让相关卡片暂时失效，确认内容后重新同步。

`init` 默认只在证据合格后给出候选方案。加 `--auto` 才允许在项目内采用已通过检查的方案。自动学习分为三种。

| 能力 | 它靠什么学习 | 生效范围 |
| --- | --- | --- |
| 机器适配 | 至少 24 张可检索卡片时，比较五个不同查询的结果和耗时 | 本项目的检索方式 |
| 记忆纠偏 | 可信程序给出正确答案，用冻结候选后收到的新问题验证 | 给特定词补充或减少关联卡片 |
| 工作方法选择 | 用相同输入对比质量、人工介入与指定成本 | 为这类任务建议一份已登记的方法 |

**没有可信结果时，系统不会假装进步。** 智能体自己的反馈只进待核区。项目所有者或独立测试程序可按[五条样例](README.md#feed-the-loop-from-a-trusted-test)提供标签，也可以运行 `python examples/paired_review.py` 查看独立对照。普通检索只能说明资料匹配，作品质量仍要用实际验收来判断。

## 让其他智能体使用

- 有终端能力的智能体可以调用 `zhixing --project "项目目录" recall "任务关键词"`。只共享必要的非敏感词。
- 支持 Agent Skills 的客户端，可按其安装方式引入 [SKILL.md](skills/zhixing-habitat/SKILL.md)。安装 Python 包不会自动修改客户端配置。
- 支持 MCP 的客户端，可以使用[标准输入输出接入](docs/integration.md#stdio-mcp)。只提供检索、读取方法建议和提交待核反馈。要隔离不可信的执行者，还需限制它直接操作本机文件的权限。
- 用 Obsidian 时只需同步明确选中的 Markdown 知识卡，无需移动原资料或把整个笔记库交给模型。

## 随时检查和撤回

| 命令 | 可以看到或改变什么 |
| --- | --- |
| `zhixing triage` | 区分已获验证、需要复查、尚未验证、专用方法与退出检索的知识 |
| `zhixing engine` | 查看当前机器上的实际比较记录 |
| `zhixing policies` | 查看候选规则、失败案例和当前版本 |
| `zhixing history` | 追查决定的先后顺序与原因 |
| `zhixing rollback 1` | 仅当当前生效的规则编号为 1 时撤回它 |
| `zhixing engine --pause` | 在当前范围暂停检索加速 |
| `zhixing profile next-v2` | 模型或工具变化时，切换到新一轮验收环境 |

项目知识会保留旧版。退出检索不等于物理擦除。不要上传数据库、反馈箱或私有材料。目前没有自动接管其他软件、保证所有新旧会话都加载或直接提升基础模型智能的能力。

[设计依据与验证方法](docs/evaluation.md) · [MIT 开源许可](LICENSE)
