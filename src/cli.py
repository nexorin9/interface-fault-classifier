"""CLI入口 - 接口故障工单语义归类器命令行工具"""

import sys
from pathlib import Path
from typing import Optional

import click

# 动态添加项目根目录到 path（必须在导入前执行）
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.classifier import (  # noqa: E402
    RuleBasedClassifier,
    RuleCategory,
    CLIFormatter,
    JSONFormatter,
    CSVFormatter,
    MarkdownFormatter,
)
from src.classifier.loader import RuleLoader  # noqa: E402
from src.classifier.report import ReportGenerator  # noqa: E402


# 全局分类器实例
_classifier: Optional[RuleBasedClassifier] = None
_rules_dir: Optional[str] = None


def get_classifier() -> RuleBasedClassifier:
    """获取或创建分类器实例"""
    global _classifier, _rules_dir
    if _classifier is None:
        _classifier = RuleBasedClassifier(rules_dir=_rules_dir)
    return _classifier


def detect_input_format(file_path: str) -> str:
    """检测输入文件格式"""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".json":
        return "json"
    elif suffix == ".jsonl":
        return "jsonl"
    elif suffix == ".csv":
        return "csv"
    elif suffix in (".txt", ".log"):
        return "text"
    else:
        # 尝试检测内容
        try:
            with open(path, "r", encoding="utf-8") as f:
                first_line = f.readline().strip()
                if first_line.startswith("{"):
                    return "json"
                elif "\t" in first_line or ("," in first_line and '"' in first_line):
                    return "csv"
        except Exception:
            pass
        return "text"


def read_input_file(file_path: str, fmt: Optional[str] = None) -> list[str]:
    """读取输入文件"""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {file_path}")

    if fmt is None:
        fmt = detect_input_format(file_path)

    with open(path, "r", encoding="utf-8", errors="replace") as f:
        if fmt == "jsonl":
            lines = f.readlines()
            texts = []
            for line in lines:
                line = line.strip()
                if line:
                    import json
                    try:
                        obj = json.loads(line)
                        text = obj.get("text") or obj.get("message") or obj.get("log", line)
                        texts.append(text)
                    except json.JSONDecodeError:
                        texts.append(line)
            return texts
        elif fmt == "csv":
            import csv
            reader = csv.DictReader(f)
            texts = []
            for row in reader:
                text = row.get("text") or row.get("message") or row.get("log") or row.get("content", "")
                texts.append(text)
            return texts
        else:
            # text格式：每行一条日志
            lines = f.readlines()
            return [line.rstrip("\n\r") for line in lines if line.strip()]


def get_formatter(fmt: str, show_secondary: bool = True):
    """获取格式化器"""
    formatters = {
        "json": JSONFormatter(pretty=True),
        "cli": CLIFormatter(show_secondary=show_secondary),
        "markdown": MarkdownFormatter(include_summary=True),
    }
    return formatters.get(fmt, CLIFormatter())


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """接口故障工单语义归类器

    对医院接口故障工单进行语义归类，输出结构化分类结果和排查顺序建议。
    纯规则引擎，无LLM幻觉风险。
    """
    pass


@cli.command("classify")
@click.argument("text", required=False)
@click.option(
    "-f",
    "--output-format",
    type=click.Choice(["json", "cli", "markdown"]),
    default="cli",
    help="输出格式",
)
@click.option(
    "-c",
    "--min-confidence",
    type=float,
    default=0.0,
    help="最低置信度阈值（0.0-1.0）",
)
def classify(text: Optional[str], output_format: str, min_confidence: float):
    """对单条日志进行归类

    示例:
        classify "HL7消息MSH字段错误"
        classify "Connection timeout" --output-format json
    """
    if not text:
        click.echo("错误: 请提供要归类的日志文本", err=True)
        click.echo("使用 --help 查看帮助")
        sys.exit(1)

    classifier = get_classifier()
    result = classifier.classify_single(text, min_confidence=min_confidence)

    formatter = get_formatter(output_format)
    click.echo(formatter.format(result))


@cli.command("batch")
@click.argument("input_file")
@click.option(
    "-f",
    "--output-format",
    type=click.Choice(["json", "cli", "markdown", "csv"]),
    default="cli",
    help="输出格式",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(),
    default=None,
    help="输出文件路径（默认输出到stdout）",
)
@click.option(
    "-c",
    "--min-confidence",
    type=float,
    default=0.0,
    help="最低置信度阈值（0.0-1.0）",
)
@click.option(
    "--text-column",
    default="text",
    help="CSV格式时的文本列名",
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    help="静默模式：禁用进度条和所有输出（仅返回结果）",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="详细模式：显示每条日志的匹配规则和各类别得分",
)
def batch(
    input_file: str,
    output_format: str,
    output: Optional[str],
    min_confidence: float,
    text_column: str,
    quiet: bool,
    verbose: bool,
):
    """批量归类日志文件

    支持格式: TXT（每行一条）、JSON Lines、CSV（需指定--text-column）

    示例:
        classify batch data/sample_hl7_errors.txt
        classify batch results.jsonl --output-format json
        classify batch large_file.txt --verbose
        classify batch large_file.txt --quiet
    """
    try:
        # 检测文件格式
        fmt = detect_input_format(input_file)

        # 读取输入
        if fmt == "csv":
            import csv

            with open(input_file, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f)
                texts = []
                for row in reader:
                    text = row.get(text_column) or row.get("message") or row.get("log", "")
                    if text:
                        texts.append(text)
        elif fmt == "jsonl":
            import json

            texts = []
            with open(input_file, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            obj = json.loads(line)
                            text = obj.get("text") or obj.get("message") or obj.get("log", line)
                            texts.append(text)
                        except json.JSONDecodeError:
                            texts.append(line)
        else:
            with open(input_file, "r", encoding="utf-8", errors="replace") as f:
                texts = [line.rstrip("\n\r") for line in f if line.strip()]

        if not texts:
            click.echo("警告: 输入文件为空或无有效内容", err=True)
            sys.exit(0)

        total = len(texts)

        # 批量分类（带进度条）
        classifier = get_classifier()

        if quiet:
            # 静默模式：直接处理，不显示进度
            results = classifier.classify_batch(texts, min_confidence=min_confidence)
        else:
            # 显示统计信息
            click.echo(f"开始归类 {total} 条日志...")

            if verbose:
                # 详细模式：逐条处理并显示匹配信息
                results = []
                from tqdm import tqdm

                for i, text in enumerate(tqdm(texts, desc="归类中", disable=quiet)):
                    result = classifier.classify_single(text, min_confidence=min_confidence)
                    results.append(result)

                    # 显示详细匹配信息
                    _show_verbose_line(result, i + 1)
            else:
                # 普通模式：带进度条
                results = []
                from tqdm import tqdm

                for text in tqdm(texts, desc="归类中", disable=quiet):
                    result = classifier.classify_single(text, min_confidence=min_confidence)
                    results.append(result)

            click.echo(f"归类完成！共处理 {total} 条")

        # 格式化输出
        if output_format == "csv":
            formatter = CSVFormatter(include_header=True)
            output_text = formatter.format_batch(results)
        elif output_format == "markdown":
            formatter = MarkdownFormatter(include_summary=True)
            output_text = formatter.format_batch(results)
        elif output_format == "json":
            formatter = JSONFormatter(pretty=True)
            output_text = formatter.format_batch(results)
        else:
            formatter = CLIFormatter(show_secondary=True)
            output_text = formatter.format_batch(results)

        # 输出
        if output:
            Path(output).write_text(output_text, encoding="utf-8")
            if not quiet:
                click.echo(f"结果已保存到: {output}")
        else:
            if not quiet:
                click.echo("")
            click.echo(output_text)

    except FileNotFoundError as e:
        click.echo(f"错误: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"错误: 处理文件时发生异常: {e}", err=True)
        sys.exit(1)


def _show_verbose_line(result, line_num: int):
    """显示详细匹配信息（verbose模式）"""
    from src.classifier.rules import RuleCategory

    # 类别名称映射
    cat_names = {
        RuleCategory.DATA_SOURCE: "数据源",
        RuleCategory.TRANSMISSION: "传输",
        RuleCategory.RECEIVER: "接收方",
        RuleCategory.CONFIG: "配置",
        RuleCategory.UNKNOWN: "未知",
    }

    # 构建详细输出
    parts = [f"[{line_num}]"]

    # 输入文本（截断）
    input_text = result.input_text
    if len(input_text) > 50:
        input_text = input_text[:50] + "..."
    parts.append(f'"{input_text}"')

    # 类别
    cat_name = cat_names.get(result.category, str(result.category))
    parts.append(f"→ {cat_name}")

    # 置信度
    parts.append(f"(置信度: {result.confidence:.2f})")

    # 匹配关键词
    if result.matched_keywords:
        keywords = ", ".join(result.matched_keywords[:3])
        parts.append(f"[关键词: {keywords}]")

    # 次选类别
    if result.secondary_category:
        sec_name = cat_names.get(result.secondary_category, str(result.secondary_category))
        parts.append(f"[次选: {sec_name}]")

    # 所有得分
    if result.all_scores:
        scores_parts = []
        for cat, score in sorted(result.all_scores.items(), key=lambda x: x[1], reverse=True):
            cat_name = cat_names.get(cat, str(cat))
            scores_parts.append(f"{cat_name}:{score:.2f}")
        parts.append(f"[得分: {' | '.join(scores_parts)}]")

    click.echo(" ".join(parts))


@cli.command("rule-list")
@click.option(
    "-f",
    "--output-format",
    type=click.Choice(["json", "cli", "markdown"]),
    default="cli",
    help="输出格式",
)
@click.option(
    "-c",
    "--category",
    type=str,
    default=None,
    help="按类别筛选（如: data_source, transmission）",
)
def rule_list(output_format: str, category: Optional[str]):
    """列出所有规则

    示例:
        classify rule-list
        classify rule-list --category data_source
    """
    classifier = get_classifier()
    rules = classifier.get_rules()

    # 按类别筛选
    if category:
        try:
            cat_enum = RuleCategory(category)
            rules = classifier.get_rules_by_category(cat_enum)
        except ValueError:
            click.echo(f"错误: 无效的类别 '{category}'", err=True)
            click.echo("有效类别: data_source, transmission, receiver, config")
            sys.exit(1)

    # 格式化输出
    if output_format == "json":
        import json

        data = {
            "count": len(rules),
            "rules": [rule.to_dict() for rule in rules],
        }
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
    elif output_format == "markdown":
        lines = ["# 规则列表", "", f"**规则总数**: {len(rules)}", ""]
        lines.append("| ID | 名称 | 类别 | 权重 | 优先级 |")
        lines.append("|------|------|------|------|------|")
        for rule in rules:
            lines.append(
                f"| {rule.id} | {rule.name} | {rule.category.display_name} | "
                f"{rule.weight} | #{rule.troubleshooting_order} |"
            )
        click.echo("\n".join(lines))
    else:
        lines = [f"规则总数: {len(rules)}", ""]
        lines.append(f"{'ID':<12} | {'名称':<20} | {'类别':^12} | {'权重':>6} | {'顺序':>4} | {'启用':>4}")
        lines.append("-" * 80)
        for rule in rules:
            lines.append(
                f"{rule.id:<12} | {rule.name:<20} | "
                f"{rule.category.display_name:^12} | {rule.weight:>6.2f} | "
                f"#{rule.troubleshooting_order:<3} | {'是' if rule.enabled else '否':>4}"
            )
        click.echo("\n".join(lines))


@cli.command("rule-export")
@click.argument("output_file", required=False)
@click.option(
    "--format",
    type=click.Choice(["yaml", "json"]),
    default="yaml",
    help="导出格式",
)
def rule_export(output_file: Optional[str], format: str):
    """导出规则模板

    示例:
        classify rule-export
        classify rule-export custom_rules.yaml --format yaml
    """
    import yaml
    import json

    classifier = get_classifier()
    rules = classifier.get_rules()

    # 生成规则模板
    template_rules = []
    for rule in rules:
        template_rules.append(
            {
                "id": rule.id,
                "category": rule.category.value,
                "name": rule.name,
                "patterns": rule.patterns,
                "weight": rule.weight,
                "troubleshooting_order": rule.troubleshooting_order,
                "action": rule.action,
                "enabled": rule.enabled,
                "description": rule.description,
            }
        )

    data = {"rules": template_rules}

    if format == "json":
        content = json.dumps(data, ensure_ascii=False, indent=2)
    else:
        content = yaml.dump(data, allow_unicode=True, default_flow_style=False)

    if output_file:
        Path(output_file).write_text(content, encoding="utf-8")
        click.echo(f"规则已导出到: {output_file}")
    else:
        click.echo(content)


@cli.command("rule-add")
@click.argument("category")
@click.argument("pattern")
@click.option(
    "--name",
    "-n",
    type=str,
    default=None,
    help="规则名称",
)
@click.option(
    "--weight",
    "-w",
    type=float,
    default=1.0,
    help="规则权重（0.0-1.0），默认1.0",
)
@click.option(
    "--order",
    "-o",
    type=int,
    default=1,
    help="排查顺序（数字越小优先级越高），默认1",
)
@click.option(
    "--action",
    "-a",
    type=str,
    default="",
    help="建议动作",
)
@click.option(
    "--description",
    "-d",
    type=str,
    default="",
    help="规则描述",
)
@click.option(
    "--save",
    "-s",
    is_flag=True,
    help="保存到规则文件（默认 rules/default_rules.yaml）",
)
def rule_add(
    category: str,
    pattern: str,
    name: Optional[str],
    weight: float,
    order: int,
    action: str,
    description: str,
    save: bool,
):
    """添加新规则

    示例:
        classify rule-add data_source "HL7.*MSH.*error" --weight 0.9
        classify rule-add transmission "timeout" -w 0.8 -a "检查网络连接"
    """
    # 验证类别
    try:
        cat_enum = RuleCategory(category)
    except ValueError:
        click.echo(f"错误: 无效的类别 '{category}'", err=True)
        click.echo("有效类别: data_source, transmission, receiver, config, unknown")
        sys.exit(1)

    # 验证权重
    if not 0.0 <= weight <= 1.0:
        click.echo(f"错误: 权重必须在 0.0-1.0 之间，当前值: {weight}", err=True)
        sys.exit(1)

    # 生成规则ID
    classifier = get_classifier()
    existing_ids = [r.id for r in classifier.get_rules()]
    rule_id = f"custom_{len(existing_ids):03d}"
    while rule_id in existing_ids:
        rule_id = f"custom_{int(rule_id.split('_')[1]) + 1:03d}"

    # 生成规则名称
    if not name:
        name = f"自定义规则_{rule_id}"

    # 创建规则
    from src.classifier.rules import ClassificationRule

    new_rule = ClassificationRule(
        id=rule_id,
        category=cat_enum,
        name=name,
        patterns=[pattern],
        weight=weight,
        troubleshooting_order=order,
        action=action,
        enabled=True,
        description=description,
    )

    # 添加到分类器
    classifier.add_rule(new_rule)

    click.echo(click.style("✓ 规则添加成功", fg="green"))
    click.echo(f"  ID: {rule_id}")
    click.echo(f"  名称: {name}")
    click.echo(f"  类别: {cat_enum.display_name}")
    click.echo(f"  模式: {pattern}")
    click.echo(f"  权重: {weight}")

    # 保存到文件
    if save:
        rules_file = Path("rules") / "default_rules.yaml"
        classifier.loader.save_rules(classifier.get_rules(), str(rules_file))
        click.echo(click.style(f"✓ 已保存到 {rules_file}", fg="green"))


@cli.command("rule-remove")
@click.argument("rule_id")
@click.option(
    "--force",
    "-f",
    is_flag=True,
    help="跳过确认直接删除",
)
@click.option(
    "--save",
    "-s",
    is_flag=True,
    help="同时从规则文件删除（默认 rules/default_rules.yaml）",
)
def rule_remove(rule_id: str, force: bool, save: bool):
    """删除规则

    示例:
        classify rule-remove custom_001
        classify rule-remove custom_001 --save
    """
    classifier = get_classifier()
    rules = classifier.get_rules()

    # 查找规则
    rule_to_remove = None
    for rule in rules:
        if rule.id == rule_id:
            rule_to_remove = rule
            break

    if not rule_to_remove:
        click.echo(f"错误: 未找到ID为 '{rule_id}' 的规则", err=True)
        sys.exit(1)

    # 确认删除
    if not force:
        click.echo("即将删除规则:")
        click.echo(f"  ID: {rule_to_remove.id}")
        click.echo(f"  名称: {rule_to_remove.name}")
        click.echo(f"  类别: {rule_to_remove.category.display_name}")
        if not click.confirm("\n确认删除?"):
            click.echo("已取消")
            sys.exit(0)

    # 删除规则
    success = classifier.remove_rule(rule_id)
    if success:
        click.echo(click.style(f"✓ 规则 {rule_id} 已删除", fg="green"))

        # 从文件删除
        if save:
            rules_file = Path("rules") / "default_rules.yaml"
            classifier.loader.save_rules(classifier.get_rules(), str(rules_file))
            click.echo(click.style(f"✓ 已从 {rules_file} 删除", fg="green"))
    else:
        click.echo("错误: 删除规则失败", err=True)
        sys.exit(1)


@cli.command("rule-update")
@click.argument("rule_id")
@click.option(
    "--name",
    "-n",
    type=str,
    default=None,
    help="规则名称",
)
@click.option(
    "--weight",
    "-w",
    type=float,
    default=None,
    help="规则权重（0.0-1.0）",
)
@click.option(
    "--order",
    "-o",
    type=int,
    default=None,
    help="排查顺序",
)
@click.option(
    "--action",
    "-a",
    type=str,
    default=None,
    help="建议动作",
)
@click.option(
    "--enabled",
    "-e",
    type=bool,
    default=None,
    help="是否启用（true/false）",
)
@click.option(
    "--save",
    "-s",
    is_flag=True,
    help="保存到规则文件",
)
def rule_update(
    rule_id: str,
    name: Optional[str],
    weight: Optional[float],
    order: Optional[int],
    action: Optional[str],
    enabled: Optional[bool],
    save: bool,
):
    """更新现有规则

    示例:
        classify rule-update custom_001 --weight 0.8
        classify rule-update custom_001 --enabled false
    """
    classifier = get_classifier()
    rules = classifier.get_rules()

    # 查找规则
    rule_to_update = None
    rule_index = None
    for i, rule in enumerate(rules):
        if rule.id == rule_id:
            rule_to_update = rule
            rule_index = i
            break

    if not rule_to_update:
        click.echo(f"错误: 未找到ID为 '{rule_id}' 的规则", err=True)
        sys.exit(1)

    # 更新字段
    if name is not None:
        rule_to_update.name = name
    if weight is not None:
        if not 0.0 <= weight <= 1.0:
            click.echo("错误: 权重必须在 0.0-1.0 之间", err=True)
            sys.exit(1)
        rule_to_update.weight = weight
    if order is not None:
        rule_to_update.troubleshooting_order = order
    if action is not None:
        rule_to_update.action = action
    if enabled is not None:
        rule_to_update.enabled = enabled

    # 重新添加到列表（更新引用）
    rules[rule_index] = rule_to_update

    click.echo(click.style(f"✓ 规则 {rule_id} 已更新", fg="green"))
    click.echo(f"  名称: {rule_to_update.name}")
    click.echo(f"  权重: {rule_to_update.weight}")
    click.echo(f"  启用: {rule_to_update.enabled}")

    # 保存到文件
    if save:
        rules_file = Path("rules") / "default_rules.yaml"
        classifier.loader.save_rules(classifier.get_rules(), str(rules_file))
        click.echo(click.style(f"✓ 已保存到 {rules_file}", fg="green"))


@cli.command("rule-validate")
@click.argument("rule_file")
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="显示详细信息",
)
def rule_validate(rule_file: str, verbose: bool):
    """验证规则文件语法

    示例:
        classify rule-validate rules/default_rules.yaml
    """
    loader = RuleLoader(rules_dir=str(Path(rule_file).parent))

    is_valid, error_msg = loader.validate_rule_file(rule_file)

    if is_valid:
        click.echo(click.style("✓ 规则文件语法正确", fg="green"))

        if verbose:
            # 加载并显示规则统计
            if rule_file.endswith(".yaml") or rule_file.endswith(".yml"):
                rules = loader.load_yaml(rule_file)
            else:
                rules = loader.load_json(rule_file)

            click.echo(f"共加载 {len(rules)} 条规则")

            # 按类别统计
            cat_counts: dict[str, int] = {}
            for rule in rules:
                cat_name = rule.category.display_name
                cat_counts[cat_name] = cat_counts.get(cat_name, 0) + 1

            if cat_counts:
                click.echo("")
                click.echo("按类别统计:")
                for cat, count in sorted(cat_counts.items(), key=lambda x: x[1], reverse=True):
                    click.echo(f"  {cat}: {count}")
    else:
        click.echo(click.style("✗ 规则文件无效", fg="red"), err=True)
        click.echo(f"错误: {error_msg}", err=True)
        sys.exit(1)


@cli.command("interactive")
@click.option(
    "-c",
    "--min-confidence",
    type=float,
    default=0.0,
    help="最低置信度阈值（0.0-1.0）",
)
@click.option(
    "-f",
    "--output-format",
    type=click.Choice(["json", "cli", "markdown"]),
    default="cli",
    help="输出格式",
)
def interactive(min_confidence: float, output_format: str):
    """进入交互式问答模式

    输入日志实时归类，输入 help 显示帮助，输入 quit 退出。

    示例:
        classify interactive
        classify interactive --min-confidence 0.5
    """
    import signal

    classifier = get_classifier()
    formatter = get_formatter(output_format, show_secondary=True)

    # 交互模式提示
    click.echo(click.style("=" * 60, fg="cyan"))
    click.echo(click.style("  接口故障工单语义归类器 - 交互模式", fg="cyan", bold=True))
    click.echo(click.style("=" * 60, fg="cyan"))
    click.echo("")
    click.echo("输入日志文本进行归类，输入 ", nl=False)
    click.echo(click.style("help", fg="yellow"), nl=False)
    click.echo(" 显示帮助，输入 ", nl=False)
    click.echo(click.style("quit", fg="yellow"), nl=False)
    click.echo(" 退出")
    click.echo("")
    click.echo(f"置信度阈值: {min_confidence}，输出格式: {output_format}")
    click.echo("")
    click.echo(click.style("-" * 60, fg="cyan"))

    # 设置 Ctrl+C 处理
    def handle_interrupt(signum, frame):
        click.echo("")
        click.echo(click.style("\n感谢使用，再见！", fg="green"))
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_interrupt)

    while True:
        try:
            # 读取用户输入
            user_input = input(click.style(">>> ", fg="green")).strip()

            # 处理空输入
            if not user_input:
                continue

            # 处理 quit 命令
            if user_input.lower() in ("quit", "exit", "q"):
                click.echo(click.style("感谢使用，再见！", fg="green"))
                break

            # 处理 help 命令
            if user_input.lower() in ("help", "h", "?"):
                _show_interactive_help()
                continue

            # 处理未知命令
            if user_input.startswith("/"):
                # 可能是调试命令，直接当作日志归类
                pass

            # 执行归类
            result = classifier.classify_single(user_input, min_confidence=min_confidence)
            output = formatter.format(result)
            click.echo(output)
            click.echo("")

        except EOFError:
            # Ctrl+D 处理
            click.echo("")
            click.echo(click.style("感谢使用，再见！", fg="green"))
            break
        except Exception as e:
            click.echo(click.style(f"错误: {e}", fg="red"), err=True)


def _show_interactive_help():
    """显示交互模式帮助"""
    click.echo(click.style("=" * 60, fg="cyan"))
    click.echo(click.style("  帮助 - 交互模式", fg="cyan", bold=True))
    click.echo(click.style("=" * 60, fg="cyan"))
    click.echo("")
    click.echo("  输入日志文本，系统将进行语义归类")
    click.echo("")
    click.echo(click.style("  命令:", fg="yellow"))
    click.echo("    help, h, ?    - 显示本帮助")
    click.echo("    quit, exit, q - 退出交互模式")
    click.echo("")
    click.echo(click.style("  示例:", fg="yellow"))
    click.echo("    HL7消息MSH字段错误")
    click.echo("    Connection timeout")
    click.echo("    ERROR 1045: Access denied for user")
    click.echo("")
    click.echo(click.style("  退出: Ctrl+C 或 Ctrl+D", fg="yellow"))
    click.echo("")
    click.echo(click.style("-" * 60, fg="cyan"))


@cli.command("report")
@click.argument("result_file")
@click.option(
    "-f",
    "--output-format",
    type=click.Choice(["markdown", "json", "csv"]),
    default="markdown",
    help="输出格式",
)
@click.option(
    "-o",
    "--output",
    type=click.Path(),
    default=None,
    help="输出文件路径（默认输出到stdout）",
)
@click.option(
    "--top-n",
    type=int,
    default=10,
    help="高频错误码显示数量，默认10",
)
def report(result_file: str, output_format: str, output: Optional[str], top_n: int):
    """生成归类结果统计报告

    从批量归类的结果文件（JSON/JSONL/CSV/TXT）读取归类结果，
    生成统计报告（类别分布、置信度分布、高频错误码等）。

    支持格式: JSON、JSON Lines、CSV、TXT（每行一个JSON）

    示例:
        classify report results.jsonl
        classify report results.jsonl --output-format markdown -o report.md
        classify report results.csv --output-format json
    """
    try:
        # 创建报告生成器
        generator = ReportGenerator()

        # 加载结果文件
        results = generator.load_from_file(result_file)

        if not results:
            click.echo(click.style("警告: 结果文件为空或无有效数据", fg="yellow"), err=True)
            sys.exit(0)

        click.echo(f"已加载 {len(results)} 条归类结果，正在生成报告...")

        # 根据格式生成报告
        if output_format == "json":
            report_content = generator.generate_json_report()
            # JSON格式化输出
            import json

            report_text = json.dumps(report_content, ensure_ascii=False, indent=2)
        elif output_format == "csv":
            report_text = generator.generate_csv_report()
        else:
            # markdown 默认
            report_text = generator.generate_markdown_report()

        # 输出
        if output:
            Path(output).write_text(report_text, encoding="utf-8")
            click.echo(click.style(f"✓ 报告已保存到: {output}", fg="green"))
        else:
            click.echo("")
            click.echo(report_text)

    except FileNotFoundError as e:
        click.echo(click.style(f"错误: 文件不存在 - {e}", fg="red"), err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(click.style(f"错误: 生成报告时发生异常 - {e}", fg="red"), err=True)
        sys.exit(1)


def main():
    """CLI入口点"""
    cli()


if __name__ == "__main__":
    main()
