"""分类器核心引擎 - 基于规则的语义归类"""

from typing import Optional
from src.classifier.parser import LogParser
from src.classifier.rules import ClassificationResult, ClassificationRule, RuleCategory
from src.classifier.loader import RuleLoader


class RuleBasedClassifier:
    """分类器核心引擎"""

    def __init__(self, rules: Optional[list[ClassificationRule]] = None, rules_dir: Optional[str] = None):
        """
        初始化分类器

        Args:
            rules: 规则列表，如果为None则从rules_dir加载默认规则
            rules_dir: 规则文件目录
        """
        self.parser = LogParser()
        self.loader = RuleLoader(rules_dir)
        self.rules = rules if rules is not None else self.loader.load_default_rules()

    def match_rule(self, text: str) -> list[tuple[ClassificationRule, list[str]]]:
        """
        对单条日志执行所有规则匹配

        Args:
            text: 日志文本

        Returns:
            [(匹配的规则, 匹配的关键词列表), ...]
        """
        matched = []
        for rule in self.rules:
            if not rule.enabled:
                continue
            is_matched, keywords = rule.match(text)
            if is_matched:
                matched.append((rule, keywords))
        return matched

    def calculate_score(self, matched_rules: list[tuple[ClassificationRule, list[str]]]) -> dict[RuleCategory, float]:
        """
        按 category 汇总 weight，计算置信度

        Args:
            matched_rules: 匹配的规则列表 [(规则, 关键词列表), ...]

        Returns:
            {类别: 总得分}
        """
        scores: dict[RuleCategory, float] = {}

        for rule, keywords in matched_rules:
            category = rule.category
            # 得分 = weight * 匹配的关键词数量（取对数平滑）
            keyword_bonus = 1.0 + 0.1 * (len(keywords) - 1)
            score = rule.weight * keyword_bonus

            if category in scores:
                scores[category] += score
            else:
                scores[category] = score

        return scores

    def resolve_conflict(
        self, scores: dict[RuleCategory, float], threshold: float = 0.1
    ) -> tuple[RuleCategory, Optional[RuleCategory], dict[RuleCategory, float]]:
        """
        解决多类别冲突，返回主类别和次选类别

        Args:
            scores: 各类别得分
            threshold: 差距阈值（当最高分与次高分之差小于此值时，认为存在冲突）

        Returns:
            (主类别, 次选类别, 归一化后的所有得分)
        """
        if not scores:
            return RuleCategory.UNKNOWN, None, scores

        # 按得分排序
        sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)

        # 归一化得分
        max_score = sorted_scores[0][1] if sorted_scores else 1.0
        normalized_scores = {cat: score / max_score for cat, score in sorted_scores}

        if len(sorted_scores) == 1:
            return sorted_scores[0][0], None, normalized_scores

        main_category = sorted_scores[0][0]
        main_score = sorted_scores[0][1]
        second_category = sorted_scores[1][0]
        second_score = sorted_scores[1][1]

        # 判断是否存在冲突：主类别与次高分之差小于阈值
        if main_score - second_score < threshold:
            # 存在冲突，次选类别有效
            return main_category, second_category, normalized_scores
        else:
            return main_category, None, normalized_scores

    def classify_single(
        self, text: str, min_confidence: float = 0.0
    ) -> ClassificationResult:
        """
        对单条日志进行分类

        Args:
            text: 日志文本
            min_confidence: 最低置信度阈值

        Returns:
            ClassificationResult
        """
        # 匹配规则
        matched_rules = self.match_rule(text)

        # 计算得分
        scores = self.calculate_score(matched_rules)

        # 解决冲突
        main_category, secondary_category, normalized_scores = self.resolve_conflict(scores)

        # 计算置信度
        if not scores:
            confidence = 0.0
        else:
            confidence = min(normalized_scores[main_category], 1.0) if main_category in normalized_scores else 0.0

        # 检查是否低于阈值
        if confidence < min_confidence:
            main_category = RuleCategory.UNKNOWN
            confidence = 0.0
            recommended_action = "未能识别故障类型，建议人工处理"
            matched_keywords = []
            matched_rule_id = None
            troubleshooting_order = 0
        else:
            # 获取匹配的关键词
            matched_keywords = []
            matched_rule_id = None
            troubleshooting_order = 0
            recommended_action = ""

            for rule, keywords in matched_rules:
                if rule.category == main_category:
                    matched_keywords.extend(keywords)
                    if matched_rule_id is None:
                        matched_rule_id = rule.id
                        troubleshooting_order = rule.troubleshooting_order
                        recommended_action = rule.action
                    break

            # 去重关键词
            matched_keywords = list(dict.fromkeys(matched_keywords))[:10]

        return ClassificationResult(
            input_text=text,
            category=main_category,
            confidence=confidence,
            matched_keywords=matched_keywords,
            matched_rule_id=matched_rule_id,
            troubleshooting_order=troubleshooting_order,
            recommended_action=recommended_action,
            secondary_category=secondary_category,
            all_scores=normalized_scores,
        )

    def classify_batch(
        self, texts: list[str], min_confidence: float = 0.0
    ) -> list[ClassificationResult]:
        """
        批量处理日志分类

        Args:
            texts: 日志文本列表
            min_confidence: 最低置信度阈值

        Returns:
            ClassificationResult列表
        """
        return [self.classify_single(text, min_confidence) for text in texts]

    def add_rule(self, rule: ClassificationRule) -> None:
        """动态添加规则"""
        self.rules.append(rule)

    def remove_rule(self, rule_id: str) -> bool:
        """根据ID删除规则"""
        for i, rule in enumerate(self.rules):
            if rule.id == rule_id:
                del self.rules[i]
                return True
        return False

    def get_rules(self) -> list[ClassificationRule]:
        """获取所有规则"""
        return self.rules

    def get_rules_by_category(self, category: RuleCategory) -> list[ClassificationRule]:
        """获取指定类别的规则"""
        return [r for r in self.rules if r.category == category and r.enabled]


__all__ = ["RuleBasedClassifier"]