"""CLI 辅助函数测试"""

import json
import tempfile
from pathlib import Path

import pytest

from src.cli import detect_input_format, read_input_file, get_formatter
from src.classifier.formatter import JSONFormatter, CLIFormatter, CSVFormatter, MarkdownFormatter


class TestDetectInputFormat:
    """detect_input_format 函数测试"""

    def test_detect_json_by_extension(self):
        """通过扩展名检测 JSON 格式"""
        assert detect_input_format("data/results.json") == "json"

    def test_detect_jsonl_by_extension(self):
        """通过扩展名检测 JSONL 格式"""
        assert detect_input_format("data/results.jsonl") == "jsonl"

    def test_detect_csv_by_extension(self):
        """通过扩展名检测 CSV 格式"""
        assert detect_input_format("data/logs.csv") == "csv"

    def test_detect_text_by_extension(self):
        """通过扩展名检测文本格式"""
        assert detect_input_format("data/logs.txt") == "text"
        assert detect_input_format("data/logs.log") == "text"

    def test_detect_json_by_content(self):
        """通过内容检测 JSON 格式"""
        with tempfile.NamedTemporaryFile(suffix=".unknown", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test error"}')
            f.flush()
            path = f.name

        try:
            fmt = detect_input_format(path)
            assert fmt == "json"
        finally:
            Path(path).unlink()

    def test_detect_csv_by_content(self):
        """通过内容检测 CSV 格式（第一行包含逗号和引号）"""
        with tempfile.NamedTemporaryFile(suffix=".unknown", delete=False, mode="w", encoding="utf-8") as f:
            f.write('text,message,"data"\n"error1","test1","more"')
            f.flush()
            path = f.name

        try:
            fmt = detect_input_format(path)
            assert fmt == "csv"
        finally:
            Path(path).unlink()

    def test_detect_text_default(self):
        """无法检测时默认返回 text"""
        with tempfile.NamedTemporaryFile(suffix=".unknown", delete=False, mode="w", encoding="utf-8") as f:
            f.write("Just a plain text log message")
            f.flush()
            path = f.name

        try:
            fmt = detect_input_format(path)
            assert fmt == "text"
        finally:
            Path(path).unlink()


class TestReadInputFile:
    """read_input_file 函数测试"""

    def test_read_jsonl_format(self):
        """读取 JSONL 格式文件"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "HL7 error"}\n{"text": "DB failed"}')
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path)
            assert len(texts) == 2
            assert texts[0] == "HL7 error"
            assert texts[1] == "DB failed"
        finally:
            Path(path).unlink()

    def test_read_jsonl_format_with_message_field(self):
        """读取 JSONL 格式文件（使用 message 字段）"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"message": "Error in HL7"}\n{"message": "DB connection lost"}')
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path)
            assert len(texts) == 2
            assert texts[0] == "Error in HL7"
            assert texts[1] == "DB connection lost"
        finally:
            Path(path).unlink()

    def test_read_csv_format(self):
        """读取 CSV 格式文件"""
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w", encoding="utf-8") as f:
            f.write("text,message\nHL7 error,MSH missing\nDB failed,connection lost")
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path, fmt="csv")
            assert len(texts) == 2
            assert texts[0] == "HL7 error"
            assert texts[1] == "DB failed"
        finally:
            Path(path).unlink()

    def test_read_text_format(self):
        """读取纯文本格式文件"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("Error line 1\nError line 2\nError line 3")
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path)
            assert len(texts) == 3
            assert texts[0] == "Error line 1"
            assert texts[1] == "Error line 2"
            assert texts[2] == "Error line 3"
        finally:
            Path(path).unlink()

    def test_read_text_format_empty_lines(self):
        """读取纯文本格式文件（跳过空行）"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("Line 1\n\nLine 2\n   \nLine 3")
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path)
            assert len(texts) == 3
            assert texts[0] == "Line 1"
            assert texts[1] == "Line 2"
            assert texts[2] == "Line 3"
        finally:
            Path(path).unlink()

    def test_read_file_not_found(self):
        """文件不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            read_input_file("/nonexistent/path/file.txt")

    def test_read_jsonl_with_invalid_json(self):
        """读取 JSONL 时遇到无效 JSON 降级为纯文本"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "valid line"}\nThis is not JSON\n{"text": "another valid"}')
            f.flush()
            path = f.name

        try:
            texts = read_input_file(path)
            # The function returns text field from valid JSON, or the line itself for invalid
            assert len(texts) == 3
            assert texts[0] == "valid line"
        finally:
            Path(path).unlink()


class TestGetFormatter:
    """get_formatter 函数测试"""

    def test_get_json_formatter(self):
        """获取 JSON 格式化器"""
        formatter = get_formatter("json")
        assert isinstance(formatter, JSONFormatter)

    def test_get_cli_formatter(self):
        """获取 CLI 格式化器"""
        formatter = get_formatter("cli")
        assert isinstance(formatter, CLIFormatter)

    def test_get_csv_formatter(self):
        """获取 CSV 格式化器（未实现，返回默认 CLIFormatter）"""
        # 注意：get_formatter 暂未实现 csv 格式化器，返回默认 CLIFormatter
        formatter = get_formatter("csv")
        assert isinstance(formatter, CLIFormatter)  # 实际返回默认的 CLIFormatter

    def test_get_markdown_formatter(self):
        """获取 Markdown 格式化器"""
        formatter = get_formatter("markdown")
        assert isinstance(formatter, MarkdownFormatter)

    def test_get_cli_formatter_without_secondary(self):
        """获取不显示次选类别的 CLI 格式化器"""
        formatter = get_formatter("cli", show_secondary=False)
        assert isinstance(formatter, CLIFormatter)

    def test_get_formatter_unknown_returns_default(self):
        """未知格式化器名称返回默认 CLIFormatter"""
        formatter = get_formatter("unknown")
        assert isinstance(formatter, CLIFormatter)
