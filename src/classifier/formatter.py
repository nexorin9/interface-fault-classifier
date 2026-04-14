"""结果输出格式化器"""

import csv
import io
import json
from abc import ABC, abstractmethod
from datetime import datetime

from src.classifier.rules import ClassificationResult


class BaseFormatter(ABC):
    """格式化器基类"""

    @abstractmethod
    def format(self, result: ClassificationResult) -> str:
        """格式化单条分类结果"""
        pass

    def format_batch(self, results: list[ClassificationResult]) -> str:
        """格式化批量分类结果（默认调用单条）"""
        return "\n".join(self.format(r) for r in results)


class JSONFormatter(BaseFormatter):
    """JSON格式化器"""

    def __init__(self, pretty: bool = True, include_timestamp: bool = True):
        """
        Args:
            pretty: 是否美化输出
            include_timestamp: 是否包含时间戳
        """
        self.pretty = pretty
        self.include_timestamp = include_timestamp

    def format(self, result: ClassificationResult) -> str:
        data = result.to_dict()
        if self.include_timestamp:
            data["_meta"] = {
                "timestamp": datetime.now().isoformat(),
                "formatter": "json",
            }
        if self.pretty:
            return json.dumps(data, ensure_ascii=False, indent=2)
        return json.dumps(data, ensure_ascii=False)

    def format_batch(self, results: list[ClassificationResult]) -> str:
        data = {
            "results": [r.to_dict() for r in results],
            "count": len(results),
            "_meta": {
                "timestamp": datetime.now().isoformat(),
                "formatter": "json",
            },
        }
        if self.pretty:
            return json.dumps(data, ensure_ascii=False, indent=2)
        return json.dumps(data, ensure_ascii=False)


class CLIFormatter(BaseFormatter):
    """CLI格式化器（人类可读的表格样式）"""

    def __init__(self, show_secondary: bool = True, show_keywords: bool = True, max_text_len: int = 60):
        """
        Args:
            show_secondary: 是否显示次选类别
            show_keywords: 是否显示匹配关键词
            max_text_len: 文本最大显示长度
        """
        self.show_secondary = show_secondary
        self.show_keywords = show_keywords
        self.max_text_len = max_text_len

    def _truncate(self, text: str, max_len: int) -> str:
        if len(text) <= max_len:
            return text
        return text[: max_len - 3] + "..."

    def format(self, result: ClassificationResult) -> str:
        lines = []
        lines.append("=" * 70)
        lines.append(f"输入文本: {self._truncate(result.input_text, self.max_text_len)}")
        lines.append(f"故障类别: [{result.category.display_name}]")
        lines.append(f"置信度:   {result.confidence:.2%}")

        if result.all_scores and len(result.all_scores) > 1:
            lines.append("各类别得分:")
            for cat, score in sorted(result.all_scores.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"  - {cat.display_name}: {score:.4f}")

        if self.show_keywords and result.matched_keywords:
            lines.append(f"匹配关键词: {', '.join(result.matched_keywords[:5])}")

        if result.recommended_action:
            lines.append(f"建议动作: {result.recommended_action}")

        if self.show_secondary and result.secondary_category:
            lines.append(f"次选类别: [{result.secondary_category.display_name}]")

        if result.troubleshooting_order > 0:
            lines.append(f"排查顺序: #{result.troubleshooting_order}")
        lines.append("=" * 70)
        return "\n".join(lines)

    def format_batch(self, results: list[ClassificationResult]) -> str:
        if not results:
            return "无分类结果"

        lines = []
        lines.append(f"{'序号':>4} | {'类别':^12} | {'置信度':>8} | {'文本':<40}")
        lines.append("-" * 70)
        for i, r in enumerate(results, 1):
            cat_name = r.category.display_name
            text = self._truncate(r.input_text, 38)
            lines.append(f"{i:>4} | {cat_name:^12} | {r.confidence:>7.1%} | {text}")
        lines.append("-" * 70)
        lines.append(f"共 {len(results)} 条记录")
        return "\n".join(lines)


class CSVFormatter(BaseFormatter):
    """CSV格式化器"""

    def __init__(self, include_header: bool = True, delimiter: str = ","):
        """
        Args:
            include_header: 是否包含表头
            delimiter: 分隔符
        """
        self.include_header = include_header
        self.delimiter = delimiter

    def format(self, result: ClassificationResult) -> str:
        """返回CSV格式的单个结果"""
        row = [
            self._escape_csv(result.input_text),
            result.category.value,
            result.category.display_name,
            f"{result.confidence:.4f}",
            self._escape_csv(",".join(result.matched_keywords)),
            result.matched_rule_id or "",
            str(result.troubleshooting_order),
            self._escape_csv(result.recommended_action),
            result.secondary_category.value if result.secondary_category else "",
            result.secondary_category.display_name if result.secondary_category else "",
        ]
        return self.delimiter.join(row)

    def _escape_csv(self, text: str) -> str:
        """转义CSV特殊字符"""
        if self.delimiter in text or '"' in text or "\n" in text:
            return '"' + text.replace('"', '""') + '"'
        return text

    def format_batch(self, results: list[ClassificationResult]) -> str:
        """返回CSV格式的批量结果"""
        output = io.StringIO()
        writer = csv.writer(output, delimiter=self.delimiter)

        if self.include_header:
            writer.writerow([
                "input_text",
                "category",
                "category_display",
                "confidence",
                "matched_keywords",
                "matched_rule_id",
                "troubleshooting_order",
                "recommended_action",
                "secondary_category",
                "secondary_category_display",
            ])

        for result in results:
            writer.writerow([
                result.input_text,
                result.category.value,
                result.category.display_name,
                f"{result.confidence:.4f}",
                ",".join(result.matched_keywords),
                result.matched_rule_id or "",
                str(result.troubleshooting_order),
                result.recommended_action,
                result.secondary_category.value if result.secondary_category else "",
                result.secondary_category.display_name if result.secondary_category else "",
            ])

        return output.getvalue()


class MarkdownFormatter(BaseFormatter):
    """Markdown格式化器"""

    def __init__(self, include_summary: bool = True):
        """
        Args:
            include_summary: 是否包含统计摘要
        """
        self.include_summary = include_summary

    def format(self, result: ClassificationResult) -> str:
        lines = []
        lines.append("## 分类结果")
        lines.append("")
        lines.append(f"**输入文本**: {result.input_text}")
        lines.append("")
        lines.append("| 属性 | 值 |")
        lines.append("|------|-----|")
        lines.append(f"| 故障类别 | {result.category.display_name} |")
        lines.append(f"| 置信度 | {result.confidence:.2%} |")

        if result.matched_keywords:
            lines.append(f"| 匹配关键词 | {', '.join(result.matched_keywords[:5])} |")

        if result.recommended_action:
            lines.append(f"| 建议动作 | {result.recommended_action} |")

        if result.secondary_category:
            lines.append(f"| 次选类别 | {result.secondary_category.display_name} |")

        if result.troubleshooting_order > 0:
            lines.append(f"| 排查顺序 | #{result.troubleshooting_order} |")

        if result.all_scores and len(result.all_scores) > 1:
            lines.append("")
            lines.append("### 各类别得分")
            lines.append("")
            for cat, score in sorted(result.all_scores.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"- **{cat.display_name}**: {score:.4f}")

        return "\n".join(lines)

    def format_batch(self, results: list[ClassificationResult]) -> str:
        if not results:
            return "无分类结果"

        lines = []
        lines.append("# 批量分类报告")
        lines.append("")
        lines.append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append(f"**记录总数**: {len(results)}")
        lines.append("")

        if self.include_summary:
            lines.append("## 统计摘要")
            lines.append("")

            # 按类别统计
            category_count: dict[str, int] = {}
            for r in results:
                cat_name = r.category.display_name
                category_count[cat_name] = category_count.get(cat_name, 0) + 1

            lines.append("### 按类别统计")
            lines.append("")
            lines.append("| 类别 | 数量 | 占比 |")
            lines.append("|------|------|------|")
            for cat_name, count in sorted(category_count.items(), key=lambda x: x[1], reverse=True):
                pct = count / len(results) * 100
                lines.append(f"| {cat_name} | {count} | {pct:.1f}% |")

            lines.append("")

            # 置信度分布
            confidence_buckets = {"< 0.5": 0, "0.5-0.7": 0, "0.7-0.9": 0, "> 0.9": 0}
            for r in results:
                if r.confidence < 0.5:
                    confidence_buckets["< 0.5"] += 1
                elif r.confidence < 0.7:
                    confidence_buckets["0.5-0.7"] += 1
                elif r.confidence < 0.9:
                    confidence_buckets["0.7-0.9"] += 1
                else:
                    confidence_buckets["> 0.9"] += 1

            lines.append("### 置信度分布")
            lines.append("")
            lines.append("| 区间 | 数量 |")
            lines.append("|------|------|")
            for bucket, count in confidence_buckets.items():
                lines.append(f"| {bucket} | {count} |")

            lines.append("")

        lines.append("## 详细结果")
        lines.append("")

        for i, r in enumerate(results, 1):
            lines.append(f"### {i}. [{r.category.display_name}]")
            lines.append("")
            lines.append(f"**输入**: {r.input_text[:100]}{'...' if len(r.input_text) > 100 else ''}")
            lines.append("")
            lines.append(f"- 置信度: {r.confidence:.2%}")
            if r.matched_keywords:
                lines.append(f"- 关键词: {', '.join(r.matched_keywords[:5])}")
            if r.recommended_action:
                lines.append(f"- 建议: {r.recommended_action}")
            if r.secondary_category:
                lines.append(f"- 次选: {r.secondary_category.display_name}")
            lines.append("")

        return "\n".join(lines)


__all__ = ["BaseFormatter", "JSONFormatter", "CLIFormatter", "CSVFormatter", "MarkdownFormatter"]