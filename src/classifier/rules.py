"""规则引擎核心数据结构"""

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class RuleCategory(Enum):
    """故障类别枚举"""

    DATA_SOURCE = "data_source"  # 数据源问题
    TRANSMISSION = "transmission"  # 传输问题
    RECEIVER = "receiver"  # 接收方问题
    CONFIG = "config"  # 配置问题
    UNKNOWN = "unknown"  # 未知

    @property
    def display_name(self) -> str:
        """获取显示名称"""
        names = {
            "data_source": "数据源问题",
            "transmission": "传输问题",
            "receiver": "接收方问题",
            "config": "配置问题",
            "unknown": "未知",
        }
        return names.get(self.value, self.value)

    @property
    def priority(self) -> int:
        """获取默认优先级（数字越小优先级越高）"""
        priorities = {
            "data_source": 1,
            "transmission": 2,
            "receiver": 3,
            "config": 4,
            "unknown": 99,
        }
        return priorities.get(self.value, 99)


@dataclass
class ClassificationRule:
    """单条分类规则"""

    id: str
    category: RuleCategory
    name: str
    patterns: list[str]  # 匹配模式列表（正则表达式）
    weight: float = 1.0  # 权重（0-1之间）
    troubleshooting_order: int = 1  # 排查顺序
    action: str = ""  # 建议动作
    enabled: bool = True  # 是否启用
    description: str = ""  # 规则描述

    def __post_init__(self):
        """验证和编译正则表达式"""
        self._compiled_patterns: list[re.Pattern] = []
        for pattern in self.patterns:
            try:
                self._compiled_patterns.append(re.compile(pattern, re.IGNORECASE))
            except re.error:
                # 如果正则表达式无效，保留原字符串用于简单匹配
                self._compiled_patterns.append(None)

    def match(self, text: str) -> tuple[bool, list[str]]:
        """
        匹配文本

        Returns:
            (是否匹配, 匹配到的关键词列表)
        """
        if not self.enabled:
            return False, []

        matched_keywords = []
        text_lower = text.lower()

        for i, pattern in enumerate(self.patterns):
            compiled = self._compiled_patterns[i]
            if compiled is not None:
                matches = compiled.findall(text)
                if matches:
                    matched_keywords.extend(matches if isinstance(matches, list) else [matches])
            else:
                # 回退到简单字符串匹配
                if pattern.lower() in text_lower:
                    matched_keywords.append(pattern)

        return len(matched_keywords) > 0, matched_keywords

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "id": self.id,
            "category": self.category.value,
            "category_display": self.category.display_name,
            "name": self.name,
            "patterns": self.patterns,
            "weight": self.weight,
            "troubleshooting_order": self.troubleshooting_order,
            "action": self.action,
            "enabled": self.enabled,
            "description": self.description,
        }


@dataclass
class ClassificationResult:
    """分类结果"""

    input_text: str  # 原始输入文本
    category: RuleCategory  # 主类别
    confidence: float  # 置信度（0-1）
    matched_keywords: list[str]  # 匹配到的关键词
    matched_rule_id: Optional[str] = None  # 命中的规则ID
    troubleshooting_order: int = 0  # 排查顺序
    recommended_action: str = ""  # 建议动作
    secondary_category: Optional[RuleCategory] = None  # 次选类别
    all_scores: dict = field(default_factory=dict)  # 所有类别的得分

    def to_dict(self) -> dict:
        """转换为字典"""
        result = {
            "input_text": self.input_text,
            "category": self.category.value,
            "category_display": self.category.display_name,
            "confidence": round(self.confidence, 4),
            "matched_keywords": self.matched_keywords,
            "matched_rule_id": self.matched_rule_id,
            "troubleshooting_order": self.troubleshooting_order,
            "recommended_action": self.recommended_action,
        }
        if self.secondary_category:
            result["secondary_category"] = self.secondary_category.value
            result["secondary_category_display"] = self.secondary_category.display_name
        if self.all_scores:
            result["all_scores"] = {k.value: round(v, 4) for k, v in self.all_scores.items()}
        return result