"""测试报告生成器"""

import json
import tempfile
from pathlib import Path

import pytest

from src.classifier.report import (
    CategoryStats,
    ConfidenceDistribution,
    ErrorCodeStat,
    ReportGenerator,
)
from src.classifier.rules import ClassificationResult, RuleCategory


class TestReportGenerator:
    """ReportGenerator 测试类"""

    @pytest.fixture
    def sample_results(self):
        """创建示例分类结果"""
        return [
            ClassificationResult(
                input_text="HL7 parsing failed at MSH segment",
                category=RuleCategory.DATA_SOURCE,
                confidence=0.95,
                matched_keywords=["HL7", "MSH"],
                matched_rule_id="ds_001",
                troubleshooting_order=1,
                recommended_action="检查MSH段",
                secondary_category=None,
                all_scores={RuleCategory.DATA_SOURCE: 0.95},
            ),
            ClassificationResult(
                input_text="Connection timeout",
                category=RuleCategory.TRANSMISSION,
                confidence=0.85,
                matched_keywords=["timeout"],
                matched_rule_id="tx_001",
                troubleshooting_order=1,
                recommended_action="检查网络",
                secondary_category=RuleCategory.RECEIVER,
                all_scores={
                    RuleCategory.TRANSMISSION: 0.85,
                    RuleCategory.RECEIVER: 0.75,
                },
            ),
            ClassificationResult(
                input_text="ORA-00001: 主键冲突",
                category=RuleCategory.DATA_SOURCE,
                confidence=1.0,
                matched_keywords=["ORA-00001", "主键冲突"],
                matched_rule_id="ds_002",
                troubleshooting_order=1,
                recommended_action="检查数据",
                secondary_category=None,
                all_scores={RuleCategory.DATA_SOURCE: 1.0},
            ),
            ClassificationResult(
                input_text="503 Service Unavailable",
                category=RuleCategory.RECEIVER,
                confidence=0.90,
                matched_keywords=["503"],
                matched_rule_id="rc_001",
                troubleshooting_order=1,
                recommended_action="检查服务",
                secondary_category=RuleCategory.TRANSMISSION,
                all_scores={
                    RuleCategory.RECEIVER: 0.90,
                    RuleCategory.TRANSMISSION: 0.80,
                },
            ),
            ClassificationResult(
                input_text="Unknown error pattern xyz123",
                category=RuleCategory.UNKNOWN,
                confidence=0.0,
                matched_keywords=[],
                matched_rule_id=None,
                troubleshooting_order=0,
                recommended_action="未能识别故障类型，建议人工处理",
                secondary_category=None,
                all_scores={},
            ),
        ]

    def test_count_by_category(self, sample_results):
        """测试按类别统计"""
        generator = ReportGenerator(sample_results)
        stats = generator.count_by_category()

        assert len(stats) == 4  # 4个不同类别
        # 检查是否按数量降序排列
        counts = [s.count for s in stats]
        assert counts == sorted(counts, reverse=True)

        # 检查数据源问题有2条
        ds_stat = next((s for s in stats if s.category == "data_source"), None)
        assert ds_stat is not None
        assert ds_stat.count == 2
        assert ds_stat.category_display == "数据源问题"
        assert ds_stat.percentage == 40.0  # 2/5 = 40%

    def test_confidence_distribution(self, sample_results):
        """测试置信度分布"""
        generator = ReportGenerator(sample_results)
        dist = generator.confidence_distribution()

        assert len(dist) == 4

        # 检查各区间
        bucket_map = {d.bucket: d for d in dist}

        assert bucket_map["< 0.5"].count == 1  # confidence=0.0
        assert bucket_map["0.5-0.7"].count == 0
        # 0.85 is in [0.7, 0.9), 0.9 is in [0.9, ∞)
        assert bucket_map["0.7-0.9"].count == 1  # 0.85
        assert bucket_map["> 0.9"].count == 3  # 0.95, 1.0, 0.90

    def test_top_error_codes(self, sample_results):
        """测试高频错误码提取"""
        generator = ReportGenerator(sample_results)
        top_errors = generator.top_error_codes(10)

        assert len(top_errors) > 0

        # ORA-00001 应该被提取
        ora_codes = [e for e in top_errors if "ORA" in e.error_code]
        assert len(ora_codes) == 1
        assert ora_codes[0].count == 1

        # 503 应该被提取
        http_codes = [e for e in top_errors if "503" in e.error_code]
        assert len(http_codes) >= 1

    def test_generate_summary(self, sample_results):
        """测试摘要生成"""
        generator = ReportGenerator(sample_results)
        summary = generator.generate_summary()

        assert summary["total_count"] == 5
        assert len(summary["category_stats"]) == 4
        assert len(summary["confidence_distribution"]) == 4
        assert len(summary["top_error_codes"]) <= 10
        assert "timestamp" in summary

    def test_generate_markdown_report(self, sample_results):
        """测试Markdown报告生成"""
        generator = ReportGenerator(sample_results)
        report = generator.generate_markdown_report()

        assert "# 归类结果统计报告" in report
        assert "**记录总数**: 5" in report
        assert "## 按类别统计" in report
        assert "## 置信度分布" in report
        assert "## 高频错误码 TOP 10" in report
        assert "## 次选类别分析" in report
        assert "## 未知类别分析" in report

    def test_generate_json_report(self, sample_results):
        """测试JSON报告生成"""
        generator = ReportGenerator(sample_results)
        report = generator.generate_json_report()

        assert report["total_count"] == 5
        assert "category_stats" in report
        assert "confidence_distribution" in report
        assert "top_error_codes" in report

    def test_generate_csv_report(self, sample_results):
        """测试CSV报告生成"""
        generator = ReportGenerator(sample_results)
        report = generator.generate_csv_report()

        assert "指标,类别/区间,数值,占比" in report
        assert "类别,数据源问题" in report
        assert "置信度," in report
        assert "错误码," in report

    def test_empty_results(self):
        """测试空结果"""
        generator = ReportGenerator([])
        assert generator.count_by_category() == []
        assert generator.confidence_distribution() == []
        assert generator.top_error_codes() == []

        summary = generator.generate_summary()
        assert summary["total_count"] == 0

        report = generator.generate_markdown_report()
        assert "无分类结果" in report

    def test_load_from_file_json(self, sample_results):
        """测试从JSON文件加载"""
        generator = ReportGenerator()

        # 创建临时JSON文件
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            data = {"results": [r.to_dict() for r in sample_results]}
            json.dump(data, f, ensure_ascii=False)
            temp_path = f.name

        try:
            results = generator.load_from_file(temp_path)
            assert len(results) == 5
            assert generator.results == results
        finally:
            Path(temp_path).unlink()

    def test_load_from_file_jsonl(self, sample_results):
        """测试从JSONL文件加载"""
        generator = ReportGenerator()

        # 创建临时JSONL文件
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".jsonl", delete=False, encoding="utf-8"
        ) as f:
            for r in sample_results:
                json.dump(r.to_dict(), f, ensure_ascii=False)
                f.write("\n")
            temp_path = f.name

        try:
            results = generator.load_from_file(temp_path)
            assert len(results) == 5
        finally:
            Path(temp_path).unlink()

    def test_load_results(self, sample_results):
        """测试load_results方法"""
        generator = ReportGenerator()
        assert generator.results == []

        generator.load_results(sample_results)
        assert generator.results == sample_results

    def test_error_code_extraction(self):
        """测试错误码提取"""
        generator = ReportGenerator()

        test_cases = [
            ("ORA-00001: 主键冲突", ["ORA-00001"]),
            ("SQLSTATE[23000]: 违反约束", ["SQLSTATE[23000]"]),
            ("HTTP 503 Service Unavailable", ["503"]),
            ("AMQ4036 Permission denied", ["AMQ4036"]),
            ("MQCC=2 MQRC=2035", ["MQCC=2", "MQRC=2035"]),
            ("Connection timeout after 30s", ["timeout"]),
            ("SSL handshake failed", ["SSL"]),
            ("ERROR: invalid input syntax", ["ERROR"]),
        ]

        for text, expected_codes in test_cases:
            codes = generator._extract_error_codes(text)
            # 检查是否提取到了预期的错误码
            for expected in expected_codes:
                assert any(expected.upper() in c.upper() for c in codes), f"Failed to extract {expected} from {text}"

    def test_no_error_codes_detected(self):
        """测试无错误码模式时的报告分支"""
        # 使用没有标准错误码的结果 - 避免包含 error/failed/exception/wrong 等词
        results = [
            ClassificationResult(
                input_text="Just a plain message without any specific failure indicators",
                category=RuleCategory.UNKNOWN,
                confidence=0.0,
                matched_keywords=[],
                matched_rule_id=None,
                troubleshooting_order=0,
                recommended_action="",
                secondary_category=None,
                all_scores={},
            ),
        ]
        generator = ReportGenerator(results)
        top_errors = generator.top_error_codes(10)
        assert len(top_errors) == 0  # No error codes detected

        report = generator.generate_markdown_report()
        # 验证无错误码时的提示信息
        assert "*未检测到常见错误码模式*" in report

    def test_no_conflicts_unique_classification(self):
        """测试无冲突时的报告分支（所有结果唯一归类）"""
        results = [
            ClassificationResult(
                input_text="HL7 parsing failed",
                category=RuleCategory.DATA_SOURCE,
                confidence=1.0,
                matched_keywords=["HL7"],
                matched_rule_id="ds_001",
                troubleshooting_order=1,
                recommended_action="检查数据源",
                secondary_category=None,  # 无次选类别
                all_scores={RuleCategory.DATA_SOURCE: 1.0},
            ),
            ClassificationResult(
                input_text="Connection refused",
                category=RuleCategory.TRANSMISSION,
                confidence=1.0,
                matched_keywords=["refused"],
                matched_rule_id="tx_001",
                troubleshooting_order=1,
                recommended_action="检查网络",
                secondary_category=None,  # 无次选类别
                all_scores={RuleCategory.TRANSMISSION: 1.0},
            ),
        ]
        generator = ReportGenerator(results)
        report = generator.generate_markdown_report()
        # 验证无冲突时的提示信息
        assert "*所有记录归类结果唯一，无明显冲突*" in report

    def test_no_unknowns_all_classified(self):
        """测试全部正确归类时的报告分支"""
        results = [
            ClassificationResult(
                input_text="HL7 parsing failed",
                category=RuleCategory.DATA_SOURCE,
                confidence=1.0,
                matched_keywords=["HL7"],
                matched_rule_id="ds_001",
                troubleshooting_order=1,
                recommended_action="检查数据源",
                secondary_category=None,
                all_scores={RuleCategory.DATA_SOURCE: 1.0},
            ),
            ClassificationResult(
                input_text="ORA-00001",
                category=RuleCategory.DATA_SOURCE,
                confidence=1.0,
                matched_keywords=["ORA-00001"],
                matched_rule_id="ds_002",
                troubleshooting_order=1,
                recommended_action="检查数据",
                secondary_category=None,
                all_scores={RuleCategory.DATA_SOURCE: 1.0},
            ),
        ]
        generator = ReportGenerator(results)
        report = generator.generate_markdown_report()
        # 验证全部归类时的提示信息
        assert "*所有记录均可正确归类*" in report
