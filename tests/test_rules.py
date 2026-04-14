"""规则引擎测试"""

import pytest
from src.classifier.rules import ClassificationRule, ClassificationResult, RuleCategory


class TestRuleCategory:
    """RuleCategory枚举测试"""

    def test_display_name(self):
        """测试显示名称"""
        assert RuleCategory.DATA_SOURCE.display_name == "数据源问题"
        assert RuleCategory.TRANSMISSION.display_name == "传输问题"
        assert RuleCategory.RECEIVER.display_name == "接收方问题"
        assert RuleCategory.CONFIG.display_name == "配置问题"
        assert RuleCategory.UNKNOWN.display_name == "未知"

    def test_priority(self):
        """测试优先级"""
        assert RuleCategory.DATA_SOURCE.priority == 1
        assert RuleCategory.TRANSMISSION.priority == 2
        assert RuleCategory.RECEIVER.priority == 3
        assert RuleCategory.CONFIG.priority == 4
        assert RuleCategory.UNKNOWN.priority == 99


class TestClassificationRule:
    """ClassificationRule数据类测试"""

    def test_rule_creation(self):
        """测试规则创建"""
        rule = ClassificationRule(
            id="test_001",
            category=RuleCategory.DATA_SOURCE,
            name="测试规则",
            patterns=[r"error", r"failed"],
            weight=0.8,
            troubleshooting_order=1,
            action="检查错误",
        )
        assert rule.id == "test_001"
        assert rule.category == RuleCategory.DATA_SOURCE
        assert rule.weight == 0.8
        assert rule.enabled is True

    def test_rule_match_success(self):
        """测试规则匹配成功"""
        rule = ClassificationRule(
            id="test_002",
            category=RuleCategory.TRANSMISSION,
            name="超时规则",
            patterns=[r"timeout", r"TIMEOUT"],
            weight=0.9,
        )
        matched, keywords = rule.match("Connection timeout error")
        assert matched is True
        assert len(keywords) > 0

    def test_rule_match_failure(self):
        """测试规则匹配失败"""
        rule = ClassificationRule(
            id="test_003",
            category=RuleCategory.CONFIG,
            name="配置规则",
            patterns=[r"config.*error"],
            weight=0.7,
        )
        matched, keywords = rule.match("Database connection successful")
        assert matched is False
        assert len(keywords) == 0

    def test_rule_disabled(self):
        """测试禁用的规则"""
        rule = ClassificationRule(
            id="test_004",
            category=RuleCategory.UNKNOWN,
            name="禁用规则",
            patterns=[r"test"],
            enabled=False,
        )
        matched, keywords = rule.match("test message")
        assert matched is False
        assert len(keywords) == 0

    def test_rule_case_insensitive(self):
        """测试大小写不敏感匹配"""
        rule = ClassificationRule(
            id="test_005",
            category=RuleCategory.DATA_SOURCE,
            name="大小写测试",
            patterns=[r"Hl7.*Error"],
        )
        matched, keywords = rule.match("HL7 message error detected")
        assert matched is True

    def test_to_dict(self):
        """测试转换为字典"""
        rule = ClassificationRule(
            id="test_006",
            category=RuleCategory.RECEIVER,
            name="字典测试",
            patterns=[r"unavailable"],
            weight=0.85,
        )
        d = rule.to_dict()
        assert d["id"] == "test_006"
        assert d["category"] == "receiver"
        assert d["category_display"] == "接收方问题"
        assert d["weight"] == 0.85


class TestClassificationResult:
    """ClassificationResult数据类测试"""

    def test_result_creation(self):
        """测试结果创建"""
        result = ClassificationResult(
            input_text="Connection timeout error",
            category=RuleCategory.TRANSMISSION,
            confidence=0.85,
            matched_keywords=["timeout"],
            matched_rule_id="tx_001",
            troubleshooting_order=1,
            recommended_action="检查网络连接",
        )
        assert result.input_text == "Connection timeout error"
        assert result.category == RuleCategory.TRANSMISSION
        assert result.confidence == 0.85
        assert result.secondary_category is None

    def test_result_to_dict(self):
        """测试结果转换为字典"""
        result = ClassificationResult(
            input_text="HL7 MSH error",
            category=RuleCategory.DATA_SOURCE,
            confidence=0.92,
            matched_keywords=["MSH", "error"],
            matched_rule_id="ds_001",
            troubleshooting_order=1,
            recommended_action="检查MSH字段",
        )
        d = result.to_dict()
        assert d["input_text"] == "HL7 MSH error"
        assert d["category"] == "data_source"
        assert d["category_display"] == "数据源问题"
        assert d["confidence"] == 0.92
        assert "MSH" in d["matched_keywords"]

    def test_result_with_secondary(self):
        """测试带次选类别的结果"""
        result = ClassificationResult(
            input_text="Mixed error",
            category=RuleCategory.DATA_SOURCE,
            confidence=0.6,
            matched_keywords=["error"],
            secondary_category=RuleCategory.TRANSMISSION,
            all_scores={
                RuleCategory.DATA_SOURCE: 0.6,
                RuleCategory.TRANSMISSION: 0.4,
            },
        )
        d = result.to_dict()
        assert d["secondary_category"] == "transmission"
        assert "data_source" in d["all_scores"]
        assert "transmission" in d["all_scores"]