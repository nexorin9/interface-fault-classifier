"""格式化器单元测试"""

import json
import pytest
from src.classifier.rules import ClassificationResult, RuleCategory
from src.classifier.formatter import (
    BaseFormatter,
    JSONFormatter,
    CLIFormatter,
    CSVFormatter,
    MarkdownFormatter,
)


@pytest.fixture
def sample_result() -> ClassificationResult:
    """创建示例分类结果"""
    return ClassificationResult(
        input_text="HL7 message parsing failed: MSH-9 must not be empty",
        category=RuleCategory.DATA_SOURCE,
        confidence=0.95,
        matched_keywords=["HL7", "MSH", "parsing failed"],
        matched_rule_id="hl7_msh_error",
        troubleshooting_order=1,
        recommended_action="检查HL7消息的MSH段配置，确保字段9存在且格式正确",
        secondary_category=RuleCategory.UNKNOWN,
        all_scores={
            RuleCategory.DATA_SOURCE: 0.95,
            RuleCategory.TRANSMISSION: 0.10,
        },
    )


@pytest.fixture
def sample_result_with_secondary() -> ClassificationResult:
    """创建带次选类别的分类结果"""
    return ClassificationResult(
        input_text="Connection timeout after 30s, response code 504",
        category=RuleCategory.TRANSMISSION,
        confidence=0.72,
        matched_keywords=["timeout", "504"],
        matched_rule_id="http_504_error",
        troubleshooting_order=2,
        recommended_action="检查网络连接和目标服务状态",
        secondary_category=RuleCategory.RECEIVER,
        all_scores={
            RuleCategory.TRANSMISSION: 0.72,
            RuleCategory.RECEIVER: 0.65,
        },
    )


@pytest.fixture
def sample_batch_results(sample_result, sample_result_with_secondary) -> list[ClassificationResult]:
    """创建批量测试结果"""
    unknown_result = ClassificationResult(
        input_text="Some random error that does not match any pattern",
        category=RuleCategory.UNKNOWN,
        confidence=0.0,
        matched_keywords=[],
        matched_rule_id=None,
        troubleshooting_order=0,
        recommended_action="未能识别故障类型，建议人工处理",
    )
    return [sample_result, sample_result_with_secondary, unknown_result]


class TestJSONFormatter:
    """JSON格式化器测试"""

    def test_format_single_pretty(self, sample_result):
        formatter = JSONFormatter(pretty=True, include_timestamp=True)
        output = formatter.format(sample_result)
        data = json.loads(output)

        assert data["input_text"] == sample_result.input_text
        assert data["category"] == "data_source"
        assert data["category_display"] == "数据源问题"
        assert data["confidence"] == 0.95
        assert data["matched_keywords"] == ["HL7", "MSH", "parsing failed"]
        assert "_meta" in data
        assert "timestamp" in data["_meta"]

    def test_format_single_minified(self, sample_result):
        formatter = JSONFormatter(pretty=False, include_timestamp=False)
        output = formatter.format(sample_result)
        data = json.loads(output)

        assert "_meta" not in data
        assert "\n" not in output

    def test_format_batch(self, sample_batch_results):
        formatter = JSONFormatter(pretty=True, include_timestamp=True)
        output = formatter.format_batch(sample_batch_results)
        data = json.loads(output)

        assert "results" in data
        assert data["count"] == 3
        assert len(data["results"]) == 3
        assert "_meta" in data


class TestCLIFormatter:
    """CLI格式化器测试"""

    def test_format_single_full(self, sample_result):
        formatter = CLIFormatter(show_secondary=True, show_keywords=True)
        output = formatter.format(sample_result)

        assert "HL7 message parsing failed" in output
        assert "数据源问题" in output
        assert "95.00%" in output
        assert "HL7" in output
        assert "MSH" in output
        assert "检查HL7消息" in output

    def test_format_single_without_secondary(self, sample_result_with_secondary):
        formatter = CLIFormatter(show_secondary=False)
        output = formatter.format(sample_result_with_secondary)

        assert "传输问题" in output
        assert "次选类别" not in output

    def test_format_single_without_keywords(self, sample_result):
        formatter = CLIFormatter(show_keywords=False)
        output = formatter.format(sample_result)

        assert "匹配关键词" not in output

    def test_format_batch(self, sample_batch_results):
        formatter = CLIFormatter()
        output = formatter.format_batch(sample_batch_results)

        assert "序号" in output
        assert "共 3 条记录" in output
        assert "数据源问题" in output
        assert "传输问题" in output
        assert "未知" in output

    def test_format_batch_empty(self):
        formatter = CLIFormatter()
        output = formatter.format_batch([])

        assert "无分类结果" in output

    def test_truncate_long_text(self, sample_result):
        formatter = CLIFormatter(max_text_len=30)
        output = formatter.format(sample_result)

        assert "..." in output
        assert len(output.split("\n")[1].split(": ")[1]) <= 30


class TestCSVFormatter:
    """CSV格式化器测试"""

    def test_format_single(self, sample_result):
        formatter = CSVFormatter(include_header=False)
        output = formatter.format(sample_result)

        assert "HL7 message parsing failed" in output
        assert "data_source" in output
        assert "0.9500" in output

    def test_format_batch(self, sample_batch_results):
        formatter = CSVFormatter(include_header=True)
        output = formatter.format_batch(sample_batch_results)
        lines = output.strip().split("\n")

        assert len(lines) == 4  # 1 header + 3 data rows
        assert "input_text" in lines[0]
        assert "category" in lines[0]
        assert "data_source" in lines[1]

    def test_format_batch_without_header(self, sample_batch_results):
        formatter = CSVFormatter(include_header=False)
        output = formatter.format_batch(sample_batch_results)
        lines = output.strip().split("\n")

        assert len(lines) == 3
        assert "input_text" not in lines[0]

    def test_escape_special_characters(self):
        result = ClassificationResult(
            input_text='Hello, "World" with\nnewlines',
            category=RuleCategory.UNKNOWN,
            confidence=0.5,
            matched_keywords=[],
        )
        formatter = CSVFormatter(include_header=False)
        output = formatter.format(result)

        # Should be properly quoted
        assert '"' in output

    def test_custom_delimiter(self, sample_result):
        formatter = CSVFormatter(include_header=False, delimiter=";")
        output = formatter.format(sample_result)

        assert ";" in output


class TestMarkdownFormatter:
    """Markdown格式化器测试"""

    def test_format_single(self, sample_result):
        formatter = MarkdownFormatter(include_summary=False)
        output = formatter.format(sample_result)

        assert "## 分类结果" in output
        assert "数据源问题" in output
        assert "95.00%" in output
        assert "HL7" in output
        assert "检查HL7消息" in output

    def test_format_single_with_all_scores(self, sample_result):
        formatter = MarkdownFormatter(include_summary=False)
        output = formatter.format(sample_result)

        assert "### 各类别得分" in output
        assert "数据源问题" in output
        assert "0.9500" in output

    def test_format_single_without_summary(self, sample_result):
        formatter = MarkdownFormatter(include_summary=False)
        output = formatter.format(sample_result)

        assert "## 统计摘要" not in output

    def test_format_batch(self, sample_batch_results):
        formatter = MarkdownFormatter(include_summary=True)
        output = formatter.format_batch(sample_batch_results)

        assert "# 批量分类报告" in output
        assert "## 统计摘要" in output
        assert "### 按类别统计" in output
        assert "### 置信度分布" in output
        assert "数据源问题" in output
        assert "传输问题" in output

    def test_format_batch_empty(self):
        formatter = MarkdownFormatter()
        output = formatter.format_batch([])

        assert "无分类结果" in output


class TestEdgeCases:
    """边界情况测试"""

    def test_result_with_no_keywords(self):
        result = ClassificationResult(
            input_text="Unknown error",
            category=RuleCategory.UNKNOWN,
            confidence=0.0,
            matched_keywords=[],
        )
        json_f = JSONFormatter()
        cli_f = CLIFormatter()
        md_f = MarkdownFormatter()

        assert json_f.format(result) is not None
        assert cli_f.format(result) is not None
        assert md_f.format(result) is not None

    def test_result_with_very_long_text(self):
        long_text = "A" * 1000
        result = ClassificationResult(
            input_text=long_text,
            category=RuleCategory.DATA_SOURCE,
            confidence=0.8,
            matched_keywords=["A"],
        )
        json_f = JSONFormatter()
        output = json_f.format(result)

        assert long_text in output

    def test_result_with_unicode(self):
        result = ClassificationResult(
            input_text="错误：HL7消息解析失败，MSH字段不能为空",
            category=RuleCategory.DATA_SOURCE,
            confidence=0.9,
            matched_keywords=["错误", "HL7", "解析失败"],
        )
        json_f = JSONFormatter()
        output = json_f.format(result)

        data = json.loads(output)
        assert data["input_text"] == result.input_text