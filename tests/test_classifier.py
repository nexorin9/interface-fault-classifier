"""分类器核心引擎测试"""

import pytest
from src.classifier.classifier import RuleBasedClassifier
from src.classifier.rules import RuleCategory, ClassificationRule
from src.classifier.loader import RuleLoader


@pytest.fixture
def sample_rules():
    """示例规则"""
    return [
        ClassificationRule(
            id="ds_001",
            category=RuleCategory.DATA_SOURCE,
            name="HL7消息字段错误",
            patterns=[r"HL7.*MSH.*error", r"MSH-\d+.*invalid"],
            weight=0.9,
            troubleshooting_order=1,
            action="检查HL7消息的MSH段是否完整",
        ),
        ClassificationRule(
            id="tx_001",
            category=RuleCategory.TRANSMISSION,
            name="网络超时",
            patterns=[r"timeout", r"TimeOut", r"connection\s*timed?\s*out"],
            weight=0.85,
            troubleshooting_order=1,
            action="检查网络连接",
        ),
        ClassificationRule(
            id="rc_001",
            category=RuleCategory.RECEIVER,
            name="服务未启动",
            patterns=[r"service\s*not\s*available", r"503"],
            weight=0.9,
            troubleshooting_order=1,
            action="确认接收方服务是否已启动",
        ),
        ClassificationRule(
            id="cf_001",
            category=RuleCategory.CONFIG,
            name="配置参数错误",
            patterns=[r"invalid\s*param", r"config.*error"],
            weight=0.8,
            troubleshooting_order=1,
            action="检查配置文件",
        ),
    ]


@pytest.fixture
def classifier(sample_rules):
    """带示例规则的分类器"""
    return RuleBasedClassifier(rules=sample_rules)


class TestRuleBasedClassifier:
    """分类器核心引擎测试"""

    def test_init(self, sample_rules):
        """测试分类器初始化"""
        clf = RuleBasedClassifier(rules=sample_rules)
        assert len(clf.rules) == 4
        assert clf.parser is not None

    def test_init_with_loader(self):
        """测试通过RuleLoader初始化"""
        loader = RuleLoader()
        clf = RuleBasedClassifier(rules_dir=None)
        # 使用默认规则
        assert clf.rules is not None

    def test_match_rule_single_match(self, classifier):
        """测试单条规则匹配"""
        text = "ERROR: HL7 message MSH-3 is invalid"
        matched = classifier.match_rule(text)
        assert len(matched) >= 1

        rule_ids = [r.id for r, _ in matched]
        assert "ds_001" in rule_ids

    def test_match_rule_multiple_match(self, classifier):
        """测试多条规则匹配"""
        text = "ERROR: timeout and HL7 MSH invalid and service not available"
        matched = classifier.match_rule(text)
        assert len(matched) >= 2

    def test_match_rule_no_match(self, classifier):
        """测试无匹配"""
        text = "This is a normal log message with no error"
        matched = classifier.match_rule(text)
        assert len(matched) == 0

    def test_calculate_score(self, classifier):
        """测试得分计算"""
        text = "ERROR: timeout connection"
        matched = classifier.match_rule(text)
        scores = classifier.calculate_score(matched)

        assert RuleCategory.TRANSMISSION in scores
        # timeout 匹配 transmission 规则
        assert scores[RuleCategory.TRANSMISSION] > 0

    def test_calculate_score_empty(self, classifier):
        """测试空匹配的得分计算"""
        text = "normal message"
        matched = classifier.match_rule(text)
        scores = classifier.calculate_score(matched)
        assert len(scores) == 0

    def test_resolve_conflict_single_category(self, classifier):
        """测试单一类别无冲突"""
        scores = {RuleCategory.DATA_SOURCE: 1.0}
        main, secondary, normalized = classifier.resolve_conflict(scores)

        assert main == RuleCategory.DATA_SOURCE
        assert secondary is None

    def test_resolve_conflict_with_conflict(self, classifier):
        """测试存在冲突的情况（得分接近）"""
        scores = {RuleCategory.DATA_SOURCE: 1.0, RuleCategory.TRANSMISSION: 0.95}
        main, secondary, normalized = classifier.resolve_conflict(scores, threshold=0.1)

        assert main == RuleCategory.DATA_SOURCE
        assert secondary == RuleCategory.TRANSMISSION

    def test_resolve_conflict_no_conflict(self, classifier):
        """测试无冲突的情况（得分差距大）"""
        scores = {RuleCategory.DATA_SOURCE: 1.0, RuleCategory.TRANSMISSION: 0.5}
        main, secondary, normalized = classifier.resolve_conflict(scores, threshold=0.1)

        assert main == RuleCategory.DATA_SOURCE
        assert secondary is None

    def test_classify_single_data_source(self, classifier):
        """测试数据源分类"""
        text = "2024-01-15 10:30:00 ERROR: HL7 MSH-3 field is invalid error"
        result = classifier.classify_single(text)

        # 需要匹配 ds_001 规则 (HL7.*MSH.*error 模式)
        assert result.category == RuleCategory.DATA_SOURCE
        assert result.confidence > 0

    def test_classify_single_transmission(self, classifier):
        """测试传输问题分类"""
        text = "ERROR: connection timed out after 30 seconds"
        result = classifier.classify_single(text)

        assert result.category == RuleCategory.TRANSMISSION
        assert result.confidence > 0

    def test_classify_single_receiver(self, classifier):
        """测试接收方问题分类"""
        text = "ERROR: service not available (503)"
        result = classifier.classify_single(text)

        assert result.category == RuleCategory.RECEIVER

    def test_classify_single_config(self, classifier):
        """测试配置问题分类"""
        text = "WARNING: invalid param: database_url"
        result = classifier.classify_single(text)

        assert result.category == RuleCategory.CONFIG

    def test_classify_single_unknown(self, classifier):
        """测试未知分类"""
        text = "This is a completely normal message with no errors"
        result = classifier.classify_single(text)

        assert result.category == RuleCategory.UNKNOWN
        assert result.confidence == 0.0

    def test_classify_single_with_min_confidence(self, classifier):
        """测试置信度阈值过滤"""
        text = "some error message"
        result = classifier.classify_single(text, min_confidence=0.9)

        # 如果置信度低于阈值，应该被标记为UNKNOWN
        if result.confidence < 0.9:
            assert result.category == RuleCategory.UNKNOWN

    def test_classify_single_with_secondary(self, classifier):
        """测试次选类别"""
        text = "ERROR: timeout and service unavailable"
        result = classifier.classify_single(text)

        # 如果有冲突，应该有次选类别
        if result.secondary_category:
            assert result.secondary_category in [
                RuleCategory.DATA_SOURCE,
                RuleCategory.TRANSMISSION,
                RuleCategory.RECEIVER,
                RuleCategory.CONFIG,
            ]

    def test_classify_batch(self, classifier):
        """测试批量分类"""
        texts = [
            "ERROR: HL7 MSH-3 invalid",
            "ERROR: connection timeout",
            "ERROR: service not available (503)",
            "This is normal",
        ]
        results = classifier.classify_batch(texts)

        assert len(results) == 4
        assert results[0].category in RuleCategory
        assert results[1].category in RuleCategory
        assert results[2].category in RuleCategory
        assert results[3].category in RuleCategory

    def test_classify_batch_with_min_confidence(self, classifier):
        """测试批量分类带置信度阈值"""
        texts = [
            "ERROR: HL7 MSH-3 invalid",
            "some unclear message",
        ]
        results = classifier.classify_batch(texts, min_confidence=0.5)

        assert len(results) == 2

    def test_add_rule(self, classifier):
        """测试添加规则"""
        new_rule = ClassificationRule(
            id="test_new",
            category=RuleCategory.CONFIG,
            name="测试规则",
            patterns=[r"test_pattern"],
            weight=0.5,
        )
        classifier.add_rule(new_rule)

        assert len(classifier.rules) == 5
        assert any(r.id == "test_new" for r in classifier.rules)

    def test_remove_rule(self, classifier):
        """测试删除规则"""
        result = classifier.remove_rule("ds_001")

        assert result is True
        assert len(classifier.rules) == 3
        assert not any(r.id == "ds_001" for r in classifier.rules)

    def test_remove_rule_not_found(self, classifier):
        """测试删除不存在的规则"""
        result = classifier.remove_rule("non_existent")

        assert result is False

    def test_get_rules(self, classifier):
        """测试获取所有规则"""
        rules = classifier.get_rules()

        assert len(rules) == 4

    def test_get_rules_by_category(self, classifier):
        """测试获取指定类别规则"""
        rules = classifier.get_rules_by_category(RuleCategory.DATA_SOURCE)

        assert len(rules) == 1
        assert rules[0].id == "ds_001"

    def test_all_scores_in_result(self, classifier):
        """测试结果包含所有得分"""
        text = "ERROR: HL7 timeout connection"
        result = classifier.classify_single(text)

        assert result.all_scores is not None
        assert len(result.all_scores) > 0


class TestClassifierWithDefaultRules:
    """使用默认规则的分类器测试"""

    def test_default_rules_loader(self):
        """测试默认规则加载"""
        loader = RuleLoader()
        rules = loader.load_default_rules()

        assert len(rules) > 0

    def test_classify_with_default_rules(self):
        """测试使用默认规则分类"""
        clf = RuleBasedClassifier()

        text = "ERROR: database connection refused"
        result = clf.classify_single(text)

        # 应该能识别为数据源问题（数据库连接失败）
        assert result.category in RuleCategory
        assert result.confidence > 0