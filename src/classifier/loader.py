"""规则加载器 - 从YAML/JSON加载规则库"""

import csv
import json
from pathlib import Path
from typing import Optional

import yaml

from src.classifier.rules import ClassificationRule, RuleCategory


class RuleLoadError(Exception):
    """规则加载错误"""

    pass


class InputFormatError(Exception):
    """输入格式错误"""

    pass


class FormatDetector:
    """输入格式检测器"""

    # 支持的文件格式
    FORMAT_JSON = "json"
    FORMAT_JSONL = "jsonl"
    FORMAT_CSV = "csv"
    FORMAT_TEXT = "text"
    FORMAT_UNKNOWN = "unknown"

    # JSON Lines特征：每行是一个完整的JSON对象
    JSONL_MAX_SIZE = 1024 * 1024  # 单行超过1MB不太可能是JSONL

    @classmethod
    def detect_format(cls, file_path: str, content_hint: Optional[str] = None) -> str:
        """
        检测输入文件格式

        Args:
            file_path: 文件路径
            content_hint: 内容开头（可选，用于避免重复读取文件）

        Returns:
            格式类型：json, jsonl, csv, text, unknown
        """
        path = Path(file_path)

        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 1. 按扩展名判断（明确的格式才用扩展名）
        suffix = path.suffix.lower()
        if suffix == ".json":
            return cls.FORMAT_JSON
        elif suffix == ".jsonl":
            return cls.FORMAT_JSONL
        elif suffix == ".csv":
            return cls.FORMAT_CSV
        # .txt/.log 等扩展名不明确，必须检测内容

        # 2. 检测内容来判断格式
        sample = content_hint
        if not sample:
            sample = cls._read_sample(path)

        return cls._detect_format_from_content(sample, path)

    @classmethod
    def _read_sample(cls, path: Path, size: int = 512) -> str:
        """读取文件开头进行格式检测"""
        try:
            # 尝试UTF-8
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read(size)
        except Exception:
            try:
                # 尝试GBK（医院系统常见）
                with open(path, "r", encoding="gbk", errors="replace") as f:
                    return f.read(size)
            except Exception:
                # 回退到二进制读取
                with open(path, "rb") as f:
                    raw = f.read(size)
                    return raw.decode("utf-8", errors="replace")

    @classmethod
    def _detect_format_from_content(cls, sample: str, path: Path) -> str:
        """根据内容特征判断格式"""
        if not sample:
            return cls.FORMAT_TEXT

        sample = sample.strip()

        # JSON格式检测：以 { 开头且是有效的JSON
        if sample.startswith("{"):
            try:
                json.loads(sample)
                return cls.FORMAT_JSON
            except json.JSONDecodeError:
                pass

        # JSONL格式检测：多行JSON，每行以 { 开头
        if "{" in sample:
            lines = sample.split("\n")
            json_count = 0
            for line in lines[:5]:  # 只检查前5行
                line = line.strip()
                if line.startswith("{"):
                    try:
                        json.loads(line)
                        json_count += 1
                    except json.JSONDecodeError:
                        pass
            # 如果超过50%的行是有效JSON，判定为JSONL
            if json_count > 0 and json_count >= len([line for line in lines[:5] if line.strip()]) * 0.5:
                return cls.FORMAT_JSONL

        # CSV格式检测：包含逗号和引号，或制表符
        if "\t" in sample:
            return cls.FORMAT_CSV
        if "," in sample and '"' in sample:
            return cls.FORMAT_CSV

        # 纯文本
        return cls.FORMAT_TEXT

    @classmethod
    def detect_encoding(cls, file_path: str) -> str:
        """
        检测文件编码

        Args:
            file_path: 文件路径

        Returns:
            编码类型：utf-8, gbk, gb2312, gbk18030
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 读取原始字节
        with open(path, "rb") as f:
            raw = f.read(8192)

        # 检查BOM
        if raw.startswith(b"\xff\xfe"):
            return "utf-16-le"
        if raw.startswith(b"\xfe\xff"):
            return "utf-16-be"
        if raw.startswith(b"\xef\xbb\xbf"):
            return "utf-8-sig"

        # 尝试解码
        encodings = ["utf-8", "gbk", "gb2312", "gb18030"]
        for enc in encodings:
            try:
                raw.decode(enc)
                # 验证中文比例
                decoded = raw.decode(enc)
                chinese_chars = sum(1 for c in decoded if "\u4e00" <= c <= "\u9fff")
                total_chars = len(decoded)
                if total_chars > 0:
                    chinese_ratio = chinese_chars / total_chars
                    # 如果中文字符超过5%，优先使用中文编码
                    if chinese_ratio > 0.05:
                        if enc in ("gb2312", "gbk", "gb18030"):
                            return enc
                return enc
            except (UnicodeDecodeError, UnicodeError):
                continue

        return "utf-8"

    @classmethod
    def get_output_format(cls, input_format: str, output_format: Optional[str] = None) -> str:
        """
        根据输入格式确定输出格式

        Args:
            input_format: 输入格式
            output_format: 指定的输出格式（如果有）

        Returns:
            输出格式
        """
        if output_format:
            return output_format

        # 根据输入格式自动选择输出格式
        format_map = {
            cls.FORMAT_JSON: "json",
            cls.FORMAT_JSONL: "jsonl",
            cls.FORMAT_CSV: "csv",
            cls.FORMAT_TEXT: "json",
        }
        return format_map.get(input_format, "json")

    @classmethod
    def get_output_extension(cls, output_format: str) -> str:
        """获取输出文件的扩展名"""
        ext_map = {
            "json": ".json",
            "jsonl": ".jsonl",
            "csv": ".csv",
            "cli": ".txt",
            "text": ".txt",
            "markdown": ".md",
        }
        return ext_map.get(output_format, ".txt")


class RuleLoader:
    """规则加载器"""

    def __init__(self, rules_dir: Optional[str] = None):
        """
        初始化规则加载器

        Args:
            rules_dir: 规则文件目录，默认使用项目下的rules目录
        """
        if rules_dir:
            self.rules_dir = Path(rules_dir)
        else:
            # 默认使用项目根目录下的rules目录
            self.rules_dir = Path(__file__).parent.parent.parent / "rules"
        self.rules_dir = self.rules_dir.resolve()

    def load_yaml(self, file_path: str) -> list[ClassificationRule]:
        """
        从YAML文件加载规则

        Args:
            file_path: YAML文件路径

        Returns:
            ClassificationRule列表
        """
        path = Path(file_path)
        if not path.exists():
            raise RuleLoadError(f"规则文件不存在: {file_path}")

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            # 尝试提取行号信息
            error_msg = str(e)
            if hasattr(e, 'problem_mark') and e.problem_mark is not None:
                line_num = e.problem_mark.line + 1
                col_num = e.problem_mark.column + 1
                raise RuleLoadError(f"YAML语法错误（第{line_num}行第{col_num}列）: {error_msg}")
            elif hasattr(e, 'problem') and e.problem:
                raise RuleLoadError(f"YAML语法错误: {e.problem} (line {getattr(e, 'problem_mark', None) and e.problem_mark.line + 1 or '?'})")
            else:
                raise RuleLoadError(f"YAML语法错误: {error_msg}")

        if not data:
            return []

        return self._parse_rules_data(data, str(path))

    def load_json(self, file_path: str) -> list[ClassificationRule]:
        """
        从JSON文件加载规则

        Args:
            file_path: JSON文件路径

        Returns:
            ClassificationRule列表
        """
        path = Path(file_path)
        if not path.exists():
            raise RuleLoadError(f"规则文件不存在: {file_path}")

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise RuleLoadError(f"JSON语法错误: {e}")

        if not data:
            return []

        return self._parse_rules_data(data, str(path))

    def _parse_rules_data(self, data: dict, source: str) -> list[ClassificationRule]:
        """解析规则数据"""
        rules = []

        # 支持多种格式：直接是规则列表，或 {"rules": [...]} 或 {"categories": {...}}
        if isinstance(data, list):
            rule_list = data
        elif isinstance(data, dict):
            if "rules" in data:
                rule_list = data["rules"]
            else:
                # 假设是按类别组织的规则
                rule_list = self._flatten_categorized_rules(data)
        else:
            raise RuleLoadError(f"不支持的规则格式: {type(data)}")

        for i, rule_data in enumerate(rule_list):
            try:
                rule = self._parse_single_rule(rule_data, i)
                rules.append(rule)
            except Exception as e:
                # 跳过无效规则，但记录警告
                print(f"警告: 跳过无效规则 (index {i}): {e}")

        return rules

    def _flatten_categorized_rules(self, data: dict) -> list:
        """将按类别组织的规则展平"""
        result = []
        for category, rules in data.items():
            if isinstance(rules, list):
                for rule in rules:
                    if isinstance(rule, dict):
                        rule["category"] = category
                    result.append(rule)
        return result

    def _parse_single_rule(self, rule_data: dict, index: int) -> ClassificationRule:
        """解析单条规则"""
        if not isinstance(rule_data, dict):
            raise ValueError(f"规则必须是字典类型: {rule_data}")

        # 解析类别
        category_str = rule_data.get("category", "unknown")
        try:
            category = RuleCategory(category_str)
        except ValueError:
            category = RuleCategory.UNKNOWN

        # 解析匹配模式
        patterns = rule_data.get("patterns", [])
        if isinstance(patterns, str):
            patterns = [patterns]

        return ClassificationRule(
            id=rule_data.get("id", f"rule_{index}"),
            category=category,
            name=rule_data.get("name", f"规则{index}"),
            patterns=patterns,
            weight=rule_data.get("weight", 1.0),
            troubleshooting_order=rule_data.get("troubleshooting_order", 1),
            action=rule_data.get("action", ""),
            enabled=rule_data.get("enabled", True),
            description=rule_data.get("description", ""),
        )

    def load_default_rules(self) -> list[ClassificationRule]:
        """
        加载默认规则库

        Returns:
            ClassificationRule列表
        """
        default_path = self.rules_dir / "default_rules.yaml"
        if default_path.exists():
            return self.load_yaml(str(default_path))
        else:
            # 返回内置的默认规则
            return self._get_builtin_rules()

    def _get_builtin_rules(self) -> list[ClassificationRule]:
        """获取内置的默认规则"""
        return [
            # 数据源问题
            ClassificationRule(
                id="ds_001",
                category=RuleCategory.DATA_SOURCE,
                name="HL7消息字段错误",
                patterns=[r"HL7.*MSH.*error", r"MSH-\d+.*invalid", r"missing required field MSH"],
                weight=0.9,
                troubleshooting_order=1,
                action="检查HL7消息的MSH段是否完整，字段分隔符是否正确",
            ),
            ClassificationRule(
                id="ds_002",
                category=RuleCategory.DATA_SOURCE,
                name="数据库连接失败",
                patterns=[r"Connection\s*(?:refused|timeout|failed)", r"Can't\s*connect\s*to\s*MySQL", r"ORA-\d+", r"SQLSTATE\[\d{5}\]"],
                weight=0.95,
                troubleshooting_order=1,
                action="检查数据库服务是否运行，网络连接是否正常，连接参数是否正确",
            ),
            # 传输问题
            ClassificationRule(
                id="tx_001",
                category=RuleCategory.TRANSMISSION,
                name="网络超时",
                patterns=[r"timeout", r"TimeOut", r"TIMEOUT", r"connection\s*timed?\s*out"],
                weight=0.85,
                troubleshooting_order=1,
                action="检查网络连接，增大超时时间，确认对端服务是否响应",
            ),
            ClassificationRule(
                id="tx_002",
                category=RuleCategory.TRANSMISSION,
                name="MQ队列满",
                patterns=[r"queue\s*full", r"MQCC=\d+|MQRC=\d+", r"AMQ\d{4}", r"message\s*lost"],
                weight=0.9,
                troubleshooting_order=1,
                action="检查MQ队列配置，确认消费者是否正常消费，或扩容队列",
            ),
            # 接收方问题
            ClassificationRule(
                id="rc_001",
                category=RuleCategory.RECEIVER,
                name="服务未启动",
                patterns=[r"service\s*not\s*available", r"service\s*unavailable", r"503", r"no\s*listener"],
                weight=0.9,
                troubleshooting_order=1,
                action="确认接收方服务是否已启动，检查服务健康状态",
            ),
            # 配置问题
            ClassificationRule(
                id="cf_001",
                category=RuleCategory.CONFIG,
                name="配置参数错误",
                patterns=[r"invalid\s*param", r"config.*error", r"configuration.*error", r"未找到配置"],
                weight=0.8,
                troubleshooting_order=1,
                action="检查配置文件，确认参数名称和值是否正确",
            ),
        ]

    def validate_rule_file(self, file_path: str) -> tuple[bool, Optional[str]]:
        """
        验证规则文件语法

        Args:
            file_path: 规则文件路径

        Returns:
            (是否有效, 错误信息)
        """
        try:
            if file_path.endswith(".yaml") or file_path.endswith(".yml"):
                self.load_yaml(file_path)
            elif file_path.endswith(".json"):
                self.load_json(file_path)
            else:
                return False, "不支持的文件格式，请使用.yaml或.json文件"
            return True, None
        except RuleLoadError as e:
            return False, str(e)

    def save_rules(self, rules: list[ClassificationRule], file_path: str) -> None:
        """
        保存规则到文件

        Args:
            rules: 规则列表
            file_path: 保存路径
        """
        path = Path(file_path)
        data = {"rules": [rule.to_dict() for rule in rules]}

        with open(path, "w", encoding="utf-8") as f:
            if file_path.endswith(".json"):
                json.dump(data, f, ensure_ascii=False, indent=2)
            else:
                yaml.dump(data, f, allow_unicode=True, default_flow_style=False)

    def read_input_file(
        self,
        file_path: str,
        fmt: Optional[str] = None,
        text_column: str = "text",
    ) -> list[str]:
        """
        读取输入文件

        Args:
            file_path: 文件路径
            fmt: 格式类型（json/jsonl/csv/text），None表示自动检测
            text_column: CSV格式时的文本列名

        Returns:
            日志文本列表

        Raises:
            FileNotFoundError: 文件不存在
            InputFormatError: 格式错误
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 自动检测格式
        if fmt is None:
            fmt = FormatDetector.detect_format(file_path)

        # 检测编码
        encoding = FormatDetector.detect_encoding(file_path)

        # 按格式读取
        if fmt == FormatDetector.FORMAT_JSONL:
            return self._read_jsonl(path, encoding)
        elif fmt == FormatDetector.FORMAT_CSV:
            return self._read_csv(path, encoding, text_column)
        elif fmt == FormatDetector.FORMAT_JSON:
            return self._read_json(path, encoding)
        else:
            return self._read_text(path, encoding)

    def _read_jsonl(self, path: Path, encoding: str) -> list[str]:
        """读取JSON Lines格式"""
        texts = []
        with open(path, "r", encoding=encoding, errors="replace") as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    # 尝试获取文本字段
                    text = obj.get("text") or obj.get("message") or obj.get("log") or obj.get("content")
                    if not text:
                        raise InputFormatError(
                            f"JSON Lines第{line_num}行缺少文本字段，"
                            f"支持的字段: text, message, log, content"
                        )
                    texts.append(text)
                except json.JSONDecodeError as e:
                    raise InputFormatError(f"JSON Lines第{line_num}行格式错误: {e}")
        return texts

    def _read_csv(self, path: Path, encoding: str, text_column: str) -> list[str]:
        """读取CSV格式"""
        texts = []
        with open(path, "r", encoding=encoding, errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = reader.fieldnames or []
            for row in reader:
                # 尝试多个可能的文本字段
                text = (
                    row.get(text_column)
                    or row.get("text")
                    or row.get("message")
                    or row.get("log")
                    or row.get("content")
                )
                if not text:
                    # 使用第一列
                    if fieldnames:
                        text = row.get(fieldnames[0], "")
                if text:
                    texts.append(text)
        return texts

    def _read_json(self, path: Path, encoding: str) -> list[str]:
        """读取JSON格式（数组或单对象）"""
        with open(path, "r", encoding=encoding, errors="replace") as f:
            data = json.load(f)

        if isinstance(data, list):
            texts = []
            for i, item in enumerate(data):
                text = item.get("text") or item.get("message") or item.get("log") or item.get("content")
                if not text:
                    raise InputFormatError(f"JSON数组第{i+1}项缺少文本字段")
                texts.append(text)
            return texts
        elif isinstance(data, dict):
            # 单个对象
            text = data.get("text") or data.get("message") or data.get("log") or data.get("content")
            if not text:
                raise InputFormatError("JSON对象缺少文本字段")
            return [text]
        else:
            raise InputFormatError(f"不支持的JSON格式: {type(data)}")

    def _read_text(self, path: Path, encoding: str) -> list[str]:
        """读取纯文本格式（每行一条日志）"""
        texts = []
        with open(path, "r", encoding=encoding, errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if line.strip():
                    texts.append(line)
        return texts