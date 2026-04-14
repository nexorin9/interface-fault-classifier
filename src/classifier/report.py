"""统计报告生成器 - 归类结果统计分析"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.classifier.rules import ClassificationResult, RuleCategory


@dataclass
class CategoryStats:
    """按类别统计结果"""

    category: str
    category_display: str
    count: int
    percentage: float


@dataclass
class ConfidenceDistribution:
    """置信度分布统计"""

    bucket: str
    count: int
    percentage: float


@dataclass
class ErrorCodeStat:
    """高频错误码统计"""

    error_code: str
    count: int
    percentage: float
    categories: list[str]


class ReportGenerator:
    """归类结果统计报告生成器"""

    # 常见错误码模式（用于提取错误码）
    ERROR_CODE_PATTERNS = [
        # 数据库错误码
        r"ORA-\d+",  # Oracle
        r"SQLSTATE\[\d{5}\]",  # PostgreSQL/SQLServer
        r"SQL Error: \d+",  # MySQL/SQLServer
        r"Error \d+:.*",  # 通用错误码
        r"\[SQLServer\]\d+",  # SQLServer
        r"Duplicate entry.*",  # MySQL唯一键冲突
        r"主键冲突|PRIMARY.*key.*duplicate",  # 主键冲突中文
        # HL7错误
        r"HL7.*(?:error|failed|exception)",
        r"MSH-\d+",
        r"ACK-\d+",
        r"OBX-\d+",
        # HTTP状态码
        r"\b4\d{2}\b",  # 4xx
        r"\b5\d{2}\b",  # 5xx
        # MQ错误码
        r"AMQ\d{4,}",
        r"MQCC=\d+",
        r"MQRC=\d+",
        # 网络相关
        r"timeout",
        r"connection refused|connection reset|connection.*fail",
        r"ECONNREFUSED|ECONNRESET|ETIMEDOUT",
        # SSL/TLS
        r"SSL|TLS|certificate|ssl.*error",
        # 通用错误关键词
        r"(?:^|\s)error(?:$|\s|[;:,.])",
        r"(?:^|\s)failed(?:$|\s|[;:,.])",
        r"(?:^|\s)exception(?:$|\s|[;:,.])",
    ]

    def __init__(self, results: Optional[list[ClassificationResult]] = None):
        """
        初始化报告生成器

        Args:
            results: 分类结果列表（可选，稍后通过 load_results 加载）
        """
        self.results: list[ClassificationResult] = results or []

    def load_results(self, results: list[ClassificationResult]) -> None:
        """加载分类结果"""
        self.results = results

    def load_from_file(self, file_path: str) -> list[ClassificationResult]:
        """
        从文件加载分类结果

        Args:
            file_path: 结果文件路径（支持 JSON/JSONL/CSV/TXT）

        Returns:
            ClassificationResult列表
        """
        import csv
        import json
        from pathlib import Path

        path = Path(file_path)

        # 自动检测编码
        encoding = "utf-8"
        try:
            with open(path, "r", encoding="utf-8") as f:
                f.read(1)
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="gbk") as f:
                    f.read(1)
                encoding = "gbk"
            except UnicodeDecodeError:
                encoding = "gb18030"

        # 读取文件内容用于格式检测
        with open(path, "r", encoding=encoding, errors="replace") as f:
            content = f.read()

        # 检测实际格式（不依赖文件扩展名）
        content = content.strip()
        suffix = path.suffix.lower()

        # 判断是否为 JSON Lines（每行一个JSON对象）
        is_jsonl = False
        parsed_results = []

        if content.startswith("{"):
            # 可能是JSON，尝试解析整文件
            try:
                data = json.loads(content)
                if isinstance(data, dict) and "results" in data:
                    # 标准批量归类格式
                    parsed_results = [self._parse_result_dict(r) for r in data["results"]]
                    self.results = parsed_results
                    return parsed_results
                elif isinstance(data, list):
                    parsed_results = [self._parse_result_dict(r) for r in data]
                    self.results = parsed_results
                    return parsed_results
                elif isinstance(data, dict):
                    # 单个结果对象
                    result = self._parse_result_dict(data)
                    if result:
                        parsed_results.append(result)
                    self.results = parsed_results
                    return parsed_results
            except (json.JSONDecodeError, TypeError):
                pass
        elif "\n" in content:
            # 多行文件，检查是否为JSONL
            lines = content.split("\n")
            first_line = lines[0].strip()
            if first_line.startswith("{"):
                try:
                    json.loads(first_line)
                    # 第一行是有效JSON，假设是JSONL
                    is_jsonl = True
                except json.JSONDecodeError:
                    is_jsonl = False

        if is_jsonl:
            # JSON Lines 格式
            for line in content.split("\n"):
                line = line.strip()
                if line:
                    try:
                        obj = json.loads(line)
                        result = self._parse_result_dict(obj)
                        if result:
                            parsed_results.append(result)
                    except json.JSONDecodeError:
                        pass
        elif suffix == ".csv":
            # CSV 格式
            import io

            for line in csv.DictReader(io.StringIO(content)):
                result = self._parse_result_dict(dict(line))
                if result:
                    parsed_results.append(result)
        else:
            # 纯文本格式：每行一个JSON
            for line in content.split("\n"):
                line = line.strip()
                if line:
                    try:
                        obj = json.loads(line)
                        result = self._parse_result_dict(obj)
                        if result:
                            parsed_results.append(result)
                    except json.JSONDecodeError:
                        pass

        self.results = parsed_results
        return parsed_results

    def _parse_result_dict(self, d: dict) -> Optional[ClassificationResult]:
        """将字典解析为 ClassificationResult"""
        try:
            category_str = d.get("category", "unknown")
            if isinstance(category_str, str):
                try:
                    category = RuleCategory(category_str)
                except ValueError:
                    category = RuleCategory.UNKNOWN
            else:
                category = RuleCategory.UNKNOWN

            secondary_cat = d.get("secondary_category")
            if secondary_cat:
                try:
                    secondary_category = RuleCategory(secondary_cat)
                except ValueError:
                    secondary_category = None
            else:
                secondary_category = None

            # 解析 all_scores
            all_scores = {}
            scores_data = d.get("all_scores", {})
            if isinstance(scores_data, dict):
                for k, v in scores_data.items():
                    try:
                        cat = RuleCategory(k) if isinstance(k, str) else k
                        all_scores[cat] = float(v)
                    except (ValueError, TypeError):
                        pass

            return ClassificationResult(
                input_text=d.get("input_text", ""),
                category=category,
                confidence=float(d.get("confidence", 0.0)),
                matched_keywords=d.get("matched_keywords", []),
                matched_rule_id=d.get("matched_rule_id"),
                troubleshooting_order=int(d.get("troubleshooting_order", 0)),
                recommended_action=d.get("recommended_action", ""),
                secondary_category=secondary_category,
                all_scores=all_scores,
            )
        except Exception:
            return None

    def count_by_category(self) -> list[CategoryStats]:
        """
        统计各类别数量和占比

        Returns:
            CategoryStats列表，按数量降序排列
        """
        if not self.results:
            return []

        counter = Counter(r.category for r in self.results)
        total = len(self.results)

        stats = []
        for cat, count in counter.most_common():
            stats.append(
                CategoryStats(
                    category=cat.value,
                    category_display=cat.display_name,
                    count=count,
                    percentage=count / total * 100 if total > 0 else 0,
                )
            )

        return stats

    def confidence_distribution(self) -> list[ConfidenceDistribution]:
        """
        统计置信度分布

        分布区间: < 0.5 / 0.5-0.7 / 0.7-0.9 / > 0.9

        Returns:
            ConfidenceDistribution列表
        """
        if not self.results:
            return []

        buckets = {"< 0.5": 0, "0.5-0.7": 0, "0.7-0.9": 0, "> 0.9": 0}

        for r in self.results:
            conf = r.confidence
            if conf < 0.5:
                buckets["< 0.5"] += 1
            elif conf < 0.7:
                buckets["0.5-0.7"] += 1
            elif conf < 0.9:
                buckets["0.7-0.9"] += 1
            else:
                buckets["> 0.9"] += 1

        total = len(self.results)
        distributions = []

        for bucket, count in buckets.items():
            distributions.append(
                ConfidenceDistribution(
                    bucket=bucket,
                    count=count,
                    percentage=count / total * 100 if total > 0 else 0,
                )
            )

        return distributions

    def top_error_codes(self, top_n: int = 10) -> list[ErrorCodeStat]:
        """
        统计高频错误码 TOP N

        Args:
            top_n: 返回前N个高频错误码

        Returns:
            ErrorCodeStat列表，按频次降序排列
        """
        if not self.results:
            return []

        error_counter: Counter[str] = Counter()
        error_categories: dict[str, list[str]] = {}

        for r in self.results:
            error_codes = self._extract_error_codes(r.input_text)
            for code in error_codes:
                error_counter[code] += 1
                if code not in error_categories:
                    error_categories[code] = []
                if r.category.display_name not in error_categories[code]:
                    error_categories[code].append(r.category.display_name)

        total = sum(error_counter.values())
        stats = []

        for code, count in error_counter.most_common(top_n):
            stats.append(
                ErrorCodeStat(
                    error_code=code,
                    count=count,
                    percentage=count / total * 100 if total > 0 else 0,
                    categories=error_categories.get(code, []),
                )
            )

        return stats

    def _extract_error_codes(self, text: str) -> list[str]:
        """从文本中提取错误码"""
        error_codes = []

        for pattern in self.ERROR_CODE_PATTERNS:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                # 规范化错误码
                code = match.upper() if match.upper().startswith(("ORA", "SQL", "AMQ", "MQ", "HL7")) else match
                if code not in error_codes:
                    error_codes.append(code)

        return error_codes

    def generate_summary(self) -> dict:
        """
        生成统计摘要

        Returns:
            包含各类统计数据的字典
        """
        if not self.results:
            return {
                "total_count": 0,
                "category_stats": [],
                "confidence_distribution": [],
                "top_error_codes": [],
                "timestamp": datetime.now().isoformat(),
            }

        return {
            "total_count": len(self.results),
            "category_stats": [
                {
                    "category": s.category,
                    "category_display": s.category_display,
                    "count": s.count,
                    "percentage": round(s.percentage, 2),
                }
                for s in self.count_by_category()
            ],
            "confidence_distribution": [
                {
                    "bucket": d.bucket,
                    "count": d.count,
                    "percentage": round(d.percentage, 2),
                }
                for d in self.confidence_distribution()
            ],
            "top_error_codes": [
                {
                    "error_code": e.error_code,
                    "count": e.count,
                    "percentage": round(e.percentage, 2),
                    "categories": e.categories,
                }
                for e in self.top_error_codes(10)
            ],
            "timestamp": datetime.now().isoformat(),
        }

    def generate_markdown_report(self) -> str:
        """
        生成 Markdown 格式统计报告

        Returns:
            Markdown 格式报告文本
        """
        if not self.results:
            return "# 归类结果统计报告\n\n**无分类结果**\n"

        lines = []
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 标题
        lines.append("# 归类结果统计报告")
        lines.append("")
        lines.append(f"**生成时间**: {timestamp}")
        lines.append(f"**记录总数**: {len(self.results)}")
        lines.append("")

        # ===== 按类别统计 =====
        lines.append("## 按类别统计")
        lines.append("")
        lines.append("| 类别 | 数量 | 占比 |")
        lines.append("|------|------:|------:|")

        cat_stats = self.count_by_category()
        for stat in cat_stats:
            lines.append(f"| {stat.category_display} | {stat.count} | {stat.percentage:.1f}% |")

        lines.append("")

        # 类别分布条形图（文本版）
        lines.append("### 类别分布")
        lines.append("")
        for stat in cat_stats:
            bar_len = int(stat.percentage / 2)  # 每2%一个字符
            bar = "█" * bar_len
            lines.append(f"`{stat.category_display:<8}` {bar} {stat.count} ({stat.percentage:.1f}%)")

        lines.append("")

        # ===== 置信度分布 =====
        lines.append("## 置信度分布")
        lines.append("")
        lines.append("| 置信度区间 | 数量 | 占比 |")
        lines.append("|------------|------:|------:|")

        conf_dist = self.confidence_distribution()
        for dist in conf_dist:
            lines.append(f"| {dist.bucket} | {dist.count} | {dist.percentage:.1f}% |")

        lines.append("")

        # 置信度分布条形图
        lines.append("### 置信度分布")
        lines.append("")
        for dist in conf_dist:
            bar_len = int(dist.percentage / 2)
            bar = "█" * bar_len
            lines.append(f"`{dist.bucket:<8}` {bar} {dist.count} ({dist.percentage:.1f}%)")

        lines.append("")

        # ===== 高频错误码 TOP 10 =====
        lines.append("## 高频错误码 TOP 10")
        lines.append("")

        top_errors = self.top_error_codes(10)
        if top_errors:
            lines.append("| 排名 | 错误码 | 出现次数 | 占比 | 相关类别 |")
            lines.append("|------:|---------|--------:|------:|----------|")
            for i, stat in enumerate(top_errors, 1):
                cats = ", ".join(stat.categories[:3])  # 最多显示3个类别
                lines.append(f"| {i} | `{stat.error_code}` | {stat.count} | {stat.percentage:.1f}% | {cats} |")
        else:
            lines.append("*未检测到常见错误码模式*")

        lines.append("")

        # ===== 次选类别分析 =====
        lines.append("## 次选类别分析")
        lines.append("")

        secondary_stats: dict[str, int] = {}
        conflict_count = 0
        for r in self.results:
            if r.secondary_category:
                conflict_count += 1
                name = r.secondary_category.display_name
                secondary_stats[name] = secondary_stats.get(name, 0) + 1

        if conflict_count > 0:
            lines.append(f"存在 **{conflict_count}** 条记录有次选类别建议（多类别得分相近，存在归类冲突）：")
            lines.append("")
            lines.append("| 次选类别 | 数量 |")
            lines.append("|----------|-----:|")
            for cat_name, count in sorted(secondary_stats.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"| {cat_name} | {count} |")
        else:
            lines.append("*所有记录归类结果唯一，无明显冲突*")

        lines.append("")

        # ===== 未知类别分析 =====
        lines.append("## 未知类别分析")
        lines.append("")

        unknown_count = sum(1 for r in self.results if r.category == RuleCategory.UNKNOWN)
        unknown_pct = unknown_count / len(self.results) * 100 if self.results else 0

        if unknown_count > 0:
            lines.append(f"存在 **{unknown_count}** 条记录无法归类（{unknown_pct:.1f}%），建议：")
            lines.append("")
            lines.append("1. 检查是否有新的接口故障类型")
            lines.append("2. 考虑添加新的分类规则")
            lines.append("3. 人工复核这些记录，确定合适的归类")

            # 显示部分未知记录
            unknown_records = [r for r in self.results if r.category == RuleCategory.UNKNOWN][:5]
            if unknown_records:
                lines.append("")
                lines.append("### 部分未知记录示例")
                lines.append("")
                for i, r in enumerate(unknown_records, 1):
                    text = r.input_text[:80] + "..." if len(r.input_text) > 80 else r.input_text
                    lines.append(f"{i}. `{text}`")
        else:
            lines.append("*所有记录均可正确归类*")

        lines.append("")

        # ===== 排查优先级建议 =====
        lines.append("## 排查优先级建议")
        lines.append("")
        lines.append("基于归类结果，建议按以下优先级排查：")
        lines.append("")

        priority_stats: dict[int, list[str]] = {}
        for r in self.results:
            if r.troubleshooting_order > 0:
                if r.troubleshooting_order not in priority_stats:
                    priority_stats[r.troubleshooting_order] = []
                text = r.input_text[:50] + "..." if len(r.input_text) > 50 else r.input_text
                if text not in priority_stats[r.troubleshooting_order]:
                    priority_stats[r.troubleshooting_order].append(text)

        for order in sorted(priority_stats.keys()):
            lines.append(f"### 优先级 #{order}")
            lines.append("")
            count = len(priority_stats[order])
            lines.append(f"共 {count} 条记录")
            lines.append("")

        lines.append("")
        lines.append("---")
        lines.append("*报告生成时间: " + timestamp + "*")

        return "\n".join(lines)

    def generate_json_report(self) -> dict:
        """
        生成 JSON 格式报告

        Returns:
            报告字典
        """
        return self.generate_summary()

    def generate_csv_report(self) -> str:
        """
        生成 CSV 格式汇总报告

        Returns:
            CSV格式报告文本
        """
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)

        # 标题行
        writer.writerow(["指标", "类别/区间", "数值", "占比"])

        # 类别统计
        for stat in self.count_by_category():
            writer.writerow(["类别", stat.category_display, stat.count, f"{stat.percentage:.2f}%"])

        # 置信度分布
        for dist in self.confidence_distribution():
            writer.writerow(["置信度", dist.bucket, dist.count, f"{dist.percentage:.2f}%"])

        # 高频错误码
        for stat in self.top_error_codes(10):
            writer.writerow(["错误码", stat.error_code, stat.count, f"{stat.percentage:.2f}%"])

        return output.getvalue()


__all__ = ["ReportGenerator", "CategoryStats", "ConfidenceDistribution", "ErrorCodeStat"]