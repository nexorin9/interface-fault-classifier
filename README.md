# 接口故障工单语义归类器

> 医院信息科接口故障工单语义归类工具——用关键词+决策树规则对医院接口故障工单进行语义归类，输出结构化分类结果和排查顺序建议，供信息科快速定位故障根因。**纯规则引擎，无 LLM 幻觉风险，分类结果可解释、可审计。**

## 背景与问题

医院信息科日常需要处理大量接口故障工单：HIS 与 LIS/PACS/EMR 之间的 HL7 消息中断、REST API 调用超时、数据库约束冲突、MQ 消息队列积压等。传统方式依赖人工逐条分析日志，效率低、易疲劳、结论不一致。

本工具将接口故障归类工作**自动化**：

- 信息科值班人员粘贴日志，5 秒内获得故障类别 + 排查顺序建议
- 新入职员工可快速学习常见故障模式
- 工单归类结果统一、可审计，支持导出统计报表

## 核心价值

- **5 秒定位根因**：输入日志 → 输出类别 + 排查建议，无需人工记忆所有错误码
- **零幻觉**：纯规则引擎，分类逻辑完全透明，可逐条审计
- **开箱即用**：内置 32 条覆盖 HL7/REST/DB/MQ 的规则，医院常见接口类型全覆盖
- **可扩展**：规则 YAML 可自行增删修改，无需改代码

## 快速开始

```bash
# 1. 克隆并进入项目目录
git clone <repository-url>
cd interface-fault-classifier

# 2. 安装依赖
pip install -r requirements.txt

# 3. 单条日志归类（CLI）
python -m src.cli classify "HL7v2.3|MSH|^错误：MSH-9 为空"

# 4. 启动 Web 服务
python -m src.web
# 访问 http://127.0.0.1:5000 使用图形界面
```

## 核心功能

- **多类型接口覆盖**：支持 HL7 v2.x、REST API、数据库、MQ（消息队列）等常见医院接口错误类型
- **规则引擎**：纯规则匹配，无 LLM 幻觉风险，分类结果可解释
- **智能归类**：根据错误模式、关键词、错误码自动归类到四大故障类别
- **排查建议**：每种类别提供标准化的排查顺序和处置动作建议
- **置信度评分**：返回归类置信度，支持阈值过滤
- **冲突解决**：当一条日志命中多个类别时，综合评分给出主类别和次选类别

## 技术栈

- **Python 3.11+**：核心逻辑
- **Click**：命令行界面
- **Flask**：Web API 服务
- **PyYAML**：规则配置管理
- **pytest**：单元测试

## 四大故障类别

| 类别 | 说明 |
|------|------|
| 数据源问题 | HIS/LIS/PACS 等系统数据生成或发送异常 |
| 传输问题 | 网络中断、连接超时、协议解析失败 |
| 接收方问题 | 目标系统无法接收或处理消息 |
| 配置问题 | 接口配置错误、参数不匹配、认证失败 |

## 安装

```bash
# 克隆项目
git clone <repository-url>
cd interface-fault-classifier

# 安装依赖
pip install -r requirements.txt

# 验证安装
python -m src.cli --help
```

## CLI 使用

### 单条归类

```bash
python -m src.cli classify "HL7 parsing failed in MSH segment"

# 输出示例：
# ╔══════════════════════════════════════════════════════════╗
# ║              接口故障归类结果                              ║
# ╠══════════════════════════════════════════════════════════╣
# ║  输入: HL7 parsing failed in MSH segment                  ║
# ║  类别: 数据源问题                                         ║
# ║  置信度: 1.00 (100%)                                      ║
# ║  匹配关键词: [HL7, MSH, parsing failed]                    ║
# ║  排查顺序: #1                                             ║
# ║  处置建议: 检查HL7消息头(MSH)字段配置，                   ║
# ║           确认MSH-9消息类型、MSH-12版本号与对方系统一致   ║
# ║  次选类别: 传输问题 (得分: 0.10)                          ║
# ╚══════════════════════════════════════════════════════════╝
```

### 批量归类

```bash
# 处理日志文件，输出 JSON 格式
python -m src.cli batch data/sample_hl7_errors.txt --output-format json

# 输出 Markdown 格式报告（自动生成统计）
python -m src.cli batch data/sample_rest_errors.txt --output-format markdown -o report.md

# 详细模式（显示每条日志的匹配信息）
python -m src.cli batch data/sample_db_errors.txt --verbose

# 静默模式（仅返回结果，无日志输出）
python -m src.cli batch data/sample_mq_errors.txt --quiet
```

### 交互模式

```bash
# 进入交互式归类，输入日志实时得到结果
python -m src.cli interactive

# 示例会话：
# > HL7 parsing failed in MSH segment
#   -> [数据源问题] 置信度: 1.00  排查: #1
# > connection timed out
#   -> [传输问题] 置信度: 1.00  排查: #2
# > help
#   (显示帮助信息)
# > quit
```

### 规则管理

```bash
# 列出所有规则（可按类别筛选）
python -m src.cli rule-list
python -m src.cli rule-list --category data_source

# 验证规则文件语法
python -m src.cli rule-validate rules/default_rules.yaml

# 导出规则模板
python -m src.cli rule-export > my_rules.yaml

# 添加新规则
python -m src.cli rule-add data_source "CUSTOM.*ERROR" --weight 0.9 --action "检查自定义组件日志"

# 删除规则
python -m src.cli rule-remove custom_001 --force --save

# 更新规则
python -m src.cli rule-update custom_002 --weight 0.8 --save
```

### 统计报告

```bash
# 从归类结果生成 Markdown 统计报告
python -m src.cli report output.jsonl --output-format markdown -o stats.md

# 生成 JSON 格式统计
python -m src.cli report output.jsonl --output-format json
```

### 完整命令列表

| 命令 | 说明 |
|------|------|
| `classify <文本>` | 单条日志归类 |
| `batch <文件>` | 批量归类（日志/JSON Lines/CSV） |
| `interactive` | 交互式归类模式 |
| `rule-list [--category <类型>]` | 列出规则 |
| `rule-add <类型> <模式> [--weight N]` | 添加规则 |
| `rule-remove <规则ID>` | 删除规则 |
| `rule-update <规则ID>` | 更新规则 |
| `rule-validate <文件>` | 验证规则文件 |
| `rule-export` | 导出规则模板 |
| `report <文件>` | 生成统计报告 |

## Web 服务

### 启动服务

```bash
python -m src.web
# 服务地址：http://127.0.0.1:5000
```

访问 `http://127.0.0.1:5000` 打开图形界面：

- 粘贴日志文本（支持多条，每行一条）
- 点击「归类」按钮，5 秒内显示结果
- 支持查看历史记录（localStorage 存储最近 10 条）
- 支持一键复制 JSON/Markdown 格式结果

### API 接口详情

#### 单条归类

```bash
curl -X POST http://127.0.0.1:5000/api/classify \
  -H "Content-Type: application/json" \
  -d '{"text": "HL7 parsing failed in MSH segment", "min_confidence": 0}'

# 响应：
{
  "input": "HL7 parsing failed in MSH segment",
  "category": "data_source",
  "category_display": "数据源问题",
  "confidence": 1.0,
  "matched_keywords": ["HL7", "MSH", "parsing failed"],
  "troubleshooting_order": 1,
  "action": "检查HL7消息头(MSH)字段配置，确认MSH-9消息类型、MSH-12版本号与对方系统一致",
  "secondary_category": "transmission",
  "secondary_display": "传输问题",
  "all_scores": {"data_source": 1.0, "transmission": 0.1, "receiver": 0.0, "config": 0.0}
}
```

#### 批量归类

```bash
curl -X POST http://127.0.0.1:5000/api/classify/batch \
  -H "Content-Type: application/json" \
  -d '{"logs": ["HL7 parsing failed", "connection timed out", "ORA-00001"], "min_confidence": 0}'
```

#### 规则管理

```bash
# 获取规则列表
curl http://127.0.0.1:5000/api/rules

# 导出规则库
curl http://127.0.0.1:5000/api/rules/export

# 添加规则
curl -X POST http://127.0.0.1:5000/api/rules \
  -H "Content-Type: application/json" \
  -d '{"category": "data_source", "patterns": ["CUSTOM.*ERROR"], "weight": 0.9, "action": "检查自定义组件"}'

# 删除规则
curl -X DELETE http://127.0.0.1:5000/api/rules/custom_001

# 更新规则
curl -X PUT http://127.0.0.1:5000/api/rules/custom_002 \
  -H "Content-Type: application/json" \
  -d '{"weight": 0.8, "enabled": true}'

# 健康检查
curl http://127.0.0.1:5000/api/health
```

#### Web API 完整端点列表

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/` | Web 界面 |
| POST | `/api/classify` | 单条日志归类 |
| POST | `/api/classify/batch` | 批量归类 |
| GET | `/api/rules` | 规则列表（?category=xxx 筛选） |
| GET | `/api/rules/export` | 导出规则库（?format=yaml/json） |
| POST | `/api/rules` | 添加规则 |
| PUT | `/api/rules/<id>` | 更新规则 |
| DELETE | `/api/rules/<id>` | 删除规则 |
| GET | `/api/health` | 健康检查 |

## 规则编写指南

规则库位于 `rules/default_rules.yaml`（32 条内置规则），用户可自行扩展。

### 规则结构

每条规则是一个 YAML 对象：

```yaml
- id: "custom_001"          # 规则唯一标识（可选，自动生成）
  name: "HL7 MSH字段为空"   # 规则名称（可选）
  category: "data_source"   # 必填：data_source | transmission | receiver | config
  patterns:                 # 必填：正则表达式列表，匹配任一模式即命中
    - "MSH-9.*为空"
    - "OBX.*数据类型错误"
    - "HL7.*parsing.*failed"
  weight: 0.8               # 权重 0.0-1.0，命中时累加到类别得分
  priority: 10              # 优先级 1-10，用于同类冲突时的排序
  troubleshooting_order: 1  # 排查顺序号，数字越小越靠前
  action: >-                # 处置建议（支持多行字符串）
    检查数据源系统（ HIS/LIS/PACS/EMR ）：
    1. 确认 HL7 消息头(MSH)字段配置正确
    2. 检查 MSH-9 消息类型、MSH-12 版本号是否与对方系统一致
    3. 如使用自定义字段，确认字段映射关系
  enabled: true             # 是否启用（可选，默认 true）
  description: "HL7 消息结构错误，通常为 HIS 发送端配置问题"  # 说明
```

### 四大类别说明

| 类别值 | 显示名 | 适用场景 |
|--------|--------|----------|
| `data_source` | 数据源问题 | HIS/LIS/PACS 等系统数据生成或发送异常 |
| `transmission` | 传输问题 | 网络中断、连接超时、协议解析失败 |
| `receiver` | 接收方问题 | 目标系统无法接收或处理消息 |
| `config` | 配置问题 | 接口配置错误、参数不匹配、认证失败 |

### 扩展规则示例

```bash
# 通过 CLI 快速添加规则
python -m src.cli rule-add data_source "HIS.*timeout" --weight 0.9 \
  --action "检查 HIS 系统状态，确认数据发送超时配置" --save

# 或直接编辑 rules/default_rules.yaml
# 添加后验证语法
python -m src.cli rule-validate rules/default_rules.yaml
```

### 规则编写注意事项

- **patterns 支持正则表达式**：使用 Python `re.search()` 匹配（不区分大小写），如 `ORA-\d+` 匹配所有 Oracle 错误码
- **权重建议**：`1.0` 用于高度确定的模式，`0.5-0.8` 用于中等确定，`0.1-0.3` 用于辅助判断
- **同类冲突时**：取 `weight × priority` 乘积最高的规则决定类别
- **跨类冲突时**（一条日志命中多类）：按各类别总得分排序，给出主类别和次选类别（见「冲突解决」）

### 排查顺序参考

内置规则的 troubleshooting_order 参照以下原则：

| 顺序 | 类别 | 排查思路 |
|------|------|----------|
| #1 | 数据源问题 | 先查日志产生方（HIS/LIS/PACS），确认数据格式正确 |
| #2 | 配置问题 | 查接口配置参数、认证信息、版本号是否匹配 |
| #3 | 传输问题 | 查网络连通性、防火墙、中间件状态 |
| #4 | 接收方问题 | 最后查目标系统是否可用，是否在维护 |

## 输出示例

```json
{
  "input": "HL7v2.3|MSH|^错误：MSH-9 为空",
  "category": "data_source",
  "confidence": 0.85,
  "matched_keywords": ["MSH-9", "为空"],
  "troubleshooting_order": 1,
  "action": "检查数据源系统，确认HL7消息头字段配置"
}
```

## 测试

```bash
# 运行所有测试
pytest

# 运行测试并检查覆盖率
pytest --cov=src --cov-report=term-missing
```

## 项目结构

```
interface-fault-classifier/
├── src/
│   ├── classifier/      # 分类器核心模块
│   ├── cli.py           # CLI 入口
│   └── web.py           # Web 服务入口
├── rules/               # 规则库
├── data/                # 测试数据
├── tests/               # 单元测试
├── static/             # Web 静态资源
├── templates/           # Web 模板
└── README.md
```

## 适用场景

- 医院信息科日常接口故障排查
- 集成平台（ESB）日志分析
- 医保对账差异归因分析
- 质控数据异常溯源
- 等级评审接口合规检查

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
