"""日志解析器 - 提取错误码、异常类型、时间戳等关键信息"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class ParsedLog:
    """解析后的日志条目"""

    raw_text: str  # 原始日志文本
    error_codes: list[str] = field(default_factory=list)  # 错误码列表
    exception_type: Optional[str] = None  # 异常类型
    timestamp: Optional[datetime] = None  # 时间戳
    source: Optional[str] = None  # 日志来源
    severity: Optional[str] = None  # 严重程度（ERROR/WARN/INFO）
    protocol: Optional[str] = None  # 协议类型（HL7/REST/MQ/DB）
    error_message: Optional[str] = None  # 错误消息摘要

    def to_dict(self) -> dict:
        """转换为字典"""
        result = {"raw_text": self.raw_text}
        if self.error_codes:
            result["error_codes"] = self.error_codes
        if self.exception_type:
            result["exception_type"] = self.exception_type
        if self.timestamp:
            result["timestamp"] = self.timestamp.isoformat()
        if self.source:
            result["source"] = self.source
        if self.severity:
            result["severity"] = self.severity
        if self.protocol:
            result["protocol"] = self.protocol
        if self.error_message:
            result["error_message"] = self.error_message
        return result


class LogParser:
    """日志解析器"""

    # 常见错误码模式
    ERROR_CODE_PATTERNS = [
        r"ERR[-_]?\d{3,6}",  # ERR_001, ERR001
        r"ERROR[-_]?\d{3,6}",
        r"HL7[-\s]?\d{2,3}",  # HL7-01, HL7 99
        r"SQL[-_]?ERROR|SQLSTATE\[\d{5}\]",  # SQL错误
        r"\[SQL\s*ERROR\]",
        r"MQCC=\d+|MQRC=\d+",  # IBM MQ错误码
        r"AMQ\w{6}",  # ActiveMQ错误码
        r"HTTP\s*\d{3}|status[:\s]+\d{3}",  # HTTP状态码
        r"RC=?\d+|ReturnCode=?\d+",  # 返回码
        r"code[:\s=]+(\d+)",  # code: 500
        r"errno[:\s=]+(\d+)",  # errno: 1234
    ]

    # 异常类型模式
    EXCEPTION_TYPE_PATTERNS = [
        r"\b([A-Za-z]\w*(?:Exception|Error|Fault))\b",  # 匹配 Exception/Error/Fault 结尾的类名
        r"(?:at|raise)\s+([A-Za-z]\w*(?:\.\w+)+)",  # Java堆栈 at xxx.xxx.Class.method
        r"([A-Za-z]\w*(?:\.\w+)*(?:Exception|Error|Fault)):",  # Exception: message
    ]

    # 时间戳模式
    TIMESTAMP_PATTERNS = [
        r"\d{4}-\d{2}-\d{2}[T\s]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?",  # ISO格式
        r"\d{4}/\d{2}/\d{2}\s+\d{2}:\d{2}:\d{2}",  # 常见中文日志格式
        r"\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}:\d{2}",  # DD/MM/YYYY格式
        r"\d{10,13}",  # Unix时间戳（秒或毫秒）
    ]

    # 日志来源模式
    SOURCE_PATTERNS = [
        r"\[([^\]]+)\]",  # 简单取方括号内容
        r"(?:来自|源|Source)[:\s]+(\S+)",
        r"(\w+(?:Server|Service|Client|Agent|Engine))\s*(?:上送|发送|调用)",
    ]

    # 来源关键词（用于过滤）
    SOURCE_KEYWORDS = ["HIS", "EMR", "LIS", "PACS", "RIS", "MQ", "DB", "Database", "API", "Interface", "Service", "Server"]

    # 严重程度模式
    SEVERITY_PATTERNS = [
        r"\b(DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL|CRITICAL|TRACE)\b",
    ]

    # 协议类型模式
    PROTOCOL_PATTERNS = [
        r"\b(HL7[^\s]*|HL7v?[23](?:\.x)?)\b",
        r"\b(REST(?:ful)?|REST\s*API|HTTP)\b",
        r"\b(MQ|MQTT|AMQ|ActiveMQ|RabbitMQ|Kafka)\b",
        r"\b(SQL|MySQL|PostgreSQL|Oracle|SQLServer|DB|Database)\b",
        r"\b(TCP|UDP|Socket|FTP|SFTP)\b",
        r"\b(DICOM|HL7|FHIR)\b",
    ]

    def __init__(self):
        """初始化解析器，编译所有正则表达式"""
        self.error_code_re = [re.compile(p, re.IGNORECASE) for p in self.ERROR_CODE_PATTERNS]
        self.exception_type_re = [re.compile(p, re.IGNORECASE) for p in self.EXCEPTION_TYPE_PATTERNS]
        self.timestamp_re = [re.compile(p) for p in self.TIMESTAMP_PATTERNS]
        self.source_re = [re.compile(p, re.IGNORECASE) for p in self.SOURCE_PATTERNS]
        self.severity_re = [re.compile(p) for p in self.SEVERITY_PATTERNS]
        self.protocol_re = [re.compile(p, re.IGNORECASE) for p in self.PROTOCOL_PATTERNS]

    def extract_error_codes(self, text: str) -> list[str]:
        """提取错误码"""
        error_codes = set()
        for pattern in self.error_code_re:
            matches = pattern.findall(text)
            error_codes.update(matches)
        return list(error_codes)

    def extract_exception_type(self, text: str) -> Optional[str]:
        """提取异常类型"""
        for pattern in self.exception_type_re:
            match = pattern.search(text)
            if match:
                # 返回第一个捕获组
                for group in match.groups():
                    if group:
                        return group
        return None

    def extract_timestamp(self, text: str) -> Optional[datetime]:
        """提取时间戳"""
        for pattern in self.timestamp_re:
            match = pattern.search(text)
            if match:
                ts_str = match.group()
                return self._parse_timestamp(ts_str)
        return None

    def _parse_timestamp(self, ts_str: str) -> Optional[datetime]:
        """解析时间戳字符串"""
        # 尝试Unix时间戳
        if ts_str.isdigit():
            if len(ts_str) == 10:
                return datetime.fromtimestamp(int(ts_str))
            elif len(ts_str) == 13:
                return datetime.fromtimestamp(int(ts_str) / 1000)

        # 移除末尾的Z（UTC标记）
        clean_ts = ts_str.rstrip('Z')

        # 尝试解析常见格式
        formats = [
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%d/%m/%Y %H:%M:%S",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(clean_ts[:26], fmt)
            except ValueError:
                continue
        return None

    def extract_source(self, text: str) -> Optional[str]:
        """提取日志来源"""
        for pattern in self.source_re:
            match = pattern.search(text)
            if match:
                for group in match.groups():
                    if group:
                        # 简单匹配：检查是否包含来源关键词
                        upper_group = group.upper()
                        if any(kw in upper_group for kw in self.SOURCE_KEYWORDS):
                            return group
        return None

    def extract_severity(self, text: str) -> Optional[str]:
        """提取严重程度"""
        for pattern in self.severity_re:
            match = pattern.search(text)
            if match:
                return match.group(1).upper()
        return None

    def extract_protocol(self, text: str) -> Optional[str]:
        """提取协议类型"""
        for pattern in self.protocol_re:
            match = pattern.search(text)
            if match:
                return match.group(1).upper()
        return None

    def extract_error_message(self, text: str) -> Optional[str]:
        """提取错误消息摘要"""
        # 尝试找到错误消息的主体
        # 移除堆栈跟踪，只保留第一行错误信息
        lines = text.split("\n")
        first_line = lines[0] if lines else text

        # 移除时间戳、错误码等前缀
        cleaned = re.sub(r"^\d{4}[-/]\d{2}[-/]\d{2}[\sT]\d{2}:\d{2}:\d{2}[^\s]*\s*", "", first_line)
        cleaned = re.sub(r"^\[([^\]]+)\]\s*", r"\1: ", cleaned)
        cleaned = re.sub(r"^\w{2,}\s*", "", cleaned)

        # 截断过长内容
        if len(cleaned) > 200:
            cleaned = cleaned[:200] + "..."

        return cleaned if cleaned.strip() else None

    def parse_single(self, text: str) -> ParsedLog:
        """
        解析单条日志

        Args:
            text: 日志文本

        Returns:
            ParsedLog对象
        """
        return ParsedLog(
            raw_text=text,
            error_codes=self.extract_error_codes(text),
            exception_type=self.extract_exception_type(text),
            timestamp=self.extract_timestamp(text),
            source=self.extract_source(text),
            severity=self.extract_severity(text),
            protocol=self.extract_protocol(text),
            error_message=self.extract_error_message(text),
        )

    def parse_batch(self, texts: list[str]) -> list[ParsedLog]:
        """
        批量解析日志

        Args:
            texts: 日志文本列表

        Returns:
            ParsedLog对象列表
        """
        return [self.parse_single(text) for text in texts]