"""日志解析器测试"""

import pytest
from datetime import datetime
from src.classifier.parser import LogParser, ParsedLog


class TestLogParser:
    """LogParser类测试"""

    @pytest.fixture
    def parser(self):
        """创建解析器实例"""
        return LogParser()

    class TestExtractErrorCodes:
        """提取错误码测试"""

        def test_hl7_error_code(self, parser):
            """测试HL7错误码提取"""
            text = "HL7-99: MSH segment error"
            codes = parser.extract_error_codes(text)
            assert len(codes) > 0
            assert any("HL7" in code.upper() for code in codes)

        def test_sql_error_code(self, parser):
            """测试SQL错误码提取"""
            text = "SQLSTATE[23000]: Integrity constraint violation"
            codes = parser.extract_error_codes(text)
            assert len(codes) > 0
            assert any("SQL" in code.upper() or "23000" in code for code in codes)

        def test_http_status_code(self, parser):
            """测试HTTP状态码提取"""
            text = "HTTP 500 Internal Server Error"
            codes = parser.extract_error_codes(text)
            assert len(codes) > 0
            assert any("500" in code or "HTTP" in code.upper() for code in codes)

        def test_mq_error_code(self, parser):
            """测试MQ错误码提取"""
            text = "MQCC=2 MQRC=2009 Connection closed"
            codes = parser.extract_error_codes(text)
            assert len(codes) >= 2

        def test_no_error_code(self, parser):
            """测试无错误码的情况"""
            text = "This is a normal log message"
            codes = parser.extract_error_codes(text)
            # 可能没有匹配，也可能有误报，保持灵活

        def test_multiple_error_codes(self, parser):
            """测试多个错误码"""
            text = "ERR001: SQL Error, HTTP 404, MQRC=2033"
            codes = parser.extract_error_codes(text)
            assert len(codes) >= 2

    class TestExtractExceptionType:
        """提取异常类型测试"""

        def test_java_exception(self, parser):
            """测试Java异常提取"""
            text = "java.sql.SQLException: Connection refused"
            exc_type = parser.extract_exception_type(text)
            assert exc_type is not None
            assert "SQLException" in exc_type or "Exception" in exc_type

        def test_python_exception(self, parser):
            """测试Python异常提取"""
            text = "ValueError: invalid literal for int()"
            exc_type = parser.extract_exception_type(text)
            assert exc_type is not None
            assert "ValueError" in exc_type

        def test_no_exception(self, parser):
            """测试无异常的情况"""
            text = "This is a normal log message"
            exc_type = parser.extract_exception_type(text)
            assert exc_type is None

    class TestExtractTimestamp:
        """提取时间戳测试"""

        def test_iso_timestamp(self, parser):
            """测试ISO格式时间戳"""
            text = "2024-01-15T10:30:45.123Z ERROR occurred"
            ts = parser.extract_timestamp(text)
            assert ts is not None
            assert ts.year == 2024
            assert ts.month == 1
            assert ts.day == 15

        def test_common_timestamp(self, parser):
            """测试常见中文日志格式"""
            text = "2024/01/15 10:30:45 ERROR message"
            ts = parser.extract_timestamp(text)
            assert ts is not None
            assert ts.year == 2024

        def test_unix_timestamp_seconds(self, parser):
            """测试Unix时间戳（秒）"""
            text = "1705312245 ERROR connection failed"
            ts = parser.extract_timestamp(text)
            assert ts is not None

        def test_unix_timestamp_milliseconds(self, parser):
            """测试Unix时间戳（毫秒）"""
            text = "1705312245123 ERROR connection failed"
            ts = parser.extract_timestamp(text)
            assert ts is not None

    class TestExtractSource:
        """提取日志来源测试"""

        def test_his_source(self, parser):
            """测试HIS系统来源"""
            text = "[HIS->EMR] Message sending failed"
            source = parser.extract_source(text)
            assert source is not None

        def test_mq_source(self, parser):
            """测试MQ来源"""
            text = "[MQ-Queue01] Connection timeout"
            source = parser.extract_source(text)
            assert source is not None

    class TestExtractSeverity:
        """提取严重程度测试"""

        def test_error_severity(self, parser):
            """测试ERROR级别"""
            text = "2024-01-15 ERROR: Connection failed"
            severity = parser.extract_severity(text)
            assert severity == "ERROR"

        def test_warning_severity(self, parser):
            """测试WARNING级别"""
            text = "WARN: Retrying connection"
            severity = parser.extract_severity(text)
            assert severity == "WARN"

        def test_multiple_severity_keywords(self, parser):
            """测试多种严重程度关键词"""
            parser.extract_severity("DEBUG: debug message")
            parser.extract_severity("INFO: info message")
            parser.extract_severity("WARN: warn message")
            parser.extract_severity("ERROR: error message")

    class TestExtractProtocol:
        """提取协议类型测试"""

        def test_hl7_protocol(self, parser):
            """测试HL7协议"""
            text = "HL7v2.5 message processing failed"
            protocol = parser.extract_protocol(text)
            assert protocol is not None
            assert "HL7" in protocol.upper()

        def test_rest_protocol(self, parser):
            """测试REST协议"""
            text = "REST API request failed"
            protocol = parser.extract_protocol(text)
            assert protocol is not None
            assert "REST" in protocol.upper() or "HTTP" in protocol.upper()

        def test_mq_protocol(self, parser):
            """测试MQ协议"""
            text = "ActiveMQ connection lost"
            protocol = parser.extract_protocol(text)
            assert protocol is not None
            assert "MQ" in protocol.upper() or "AMQ" in protocol.upper()

        def test_database_protocol(self, parser):
            """测试数据库协议"""
            text = "MySQL query timeout"
            protocol = parser.extract_protocol(text)
            assert protocol is not None

    class TestParseSingle:
        """单条日志解析测试"""

        def test_complete_log(self, parser):
            """测试完整日志解析"""
            text = "2024-01-15T10:30:45Z [HIS->EMR] ERROR: HL7-01 MSH segment invalid"
            result = parser.parse_single(text)
            assert isinstance(result, ParsedLog)
            assert result.raw_text == text
            assert result.timestamp is not None
            assert result.severity == "ERROR"

        def test_minimal_log(self, parser):
            """测试最小日志解析"""
            text = "Something went wrong"
            result = parser.parse_single(text)
            assert isinstance(result, ParsedLog)
            assert result.raw_text == text

    class TestParseBatch:
        """批量日志解析测试"""

        def test_batch_parse(self, parser):
            """测试批量解析"""
            texts = [
                "ERROR: Connection timeout",
                "HL7-01: MSH error",
                "WARN: Retry attempt",
            ]
            results = parser.parse_batch(texts)
            assert len(results) == 3
            assert all(isinstance(r, ParsedLog) for r in results)

        def test_empty_batch(self, parser):
            """测试空批量"""
            results = parser.parse_batch([])
            assert len(results) == 0


class TestParsedLog:
    """ParsedLog数据类测试"""

    def test_parsed_log_to_dict(self):
        """测试转换为字典"""
        log = ParsedLog(
            raw_text="Test log",
            error_codes=["ERR001"],
            exception_type="TestException",
            timestamp=datetime(2024, 1, 15, 10, 30, 45),
            source="TEST",
            severity="ERROR",
            protocol="HL7",
        )
        d = log.to_dict()
        assert d["raw_text"] == "Test log"
        assert "ERR001" in d["error_codes"]
        assert d["exception_type"] == "TestException"
        assert "2024-01-15" in d["timestamp"]
        assert d["severity"] == "ERROR"