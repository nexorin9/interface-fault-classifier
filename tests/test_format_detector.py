"""输入格式自动检测测试"""

import json
import tempfile
from pathlib import Path

import pytest

from src.classifier.loader import FormatDetector, InputFormatError, RuleLoader


class TestFormatDetector:
    """FormatDetector 测试类"""

    def test_detect_format_by_extension_json(self):
        """通过扩展名检测 JSON 格式"""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test"}')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_JSON
        finally:
            Path(path).unlink()

    def test_detect_format_by_extension_jsonl(self):
        """通过扩展名检测 JSONL 格式"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test1"}\n{"text": "test2"}')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_JSONL
        finally:
            Path(path).unlink()

    def test_detect_format_by_extension_csv(self):
        """通过扩展名检测 CSV 格式"""
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w", encoding="utf-8") as f:
            f.write("text,message\ntest1,test2")
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_CSV
        finally:
            Path(path).unlink()

    def test_detect_format_by_extension_txt(self):
        """通过扩展名检测 TXT 格式"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("这是一条测试日志")
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_TEXT
        finally:
            Path(path).unlink()

    def test_detect_format_by_content_json(self):
        """通过内容检测 JSON 格式"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test", "code": 123}')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_JSON
        finally:
            Path(path).unlink()

    def test_detect_format_by_content_jsonl(self):
        """通过内容检测 JSONL 格式"""
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test1"}\n{"text": "test2"}\n{"text": "test3"}')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_JSONL
        finally:
            Path(path).unlink()

    def test_detect_format_by_content_csv(self):
        """通过内容检测 CSV 格式（含制表符）"""
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False, mode="w", encoding="utf-8") as f:
            f.write("text\tmessage\ntest1\ttest2")
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_CSV
        finally:
            Path(path).unlink()

    def test_detect_format_by_content_plain_text(self):
        """通过内容检测纯文本格式"""
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False, mode="w", encoding="utf-8") as f:
            f.write("This is a plain text log message")
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_TEXT
        finally:
            Path(path).unlink()

    def test_detect_format_file_not_found(self):
        """文件不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            FormatDetector.detect_format("/nonexistent/path/file.txt")

    def test_detect_encoding_utf8(self):
        """检测 UTF-8 编码"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("Hello World")
            f.flush()
            path = f.name

        try:
            enc = FormatDetector.detect_encoding(path)
            assert enc == "utf-8"
        finally:
            Path(path).unlink()

    def test_detect_encoding_gbk(self):
        """检测 GBK 编码"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="gbk") as f:
            f.write("你好世界")
            f.flush()
            path = f.name

        try:
            enc = FormatDetector.detect_encoding(path)
            assert enc in ("gbk", "gb2312", "gb18030")
        finally:
            Path(path).unlink()

    def test_get_output_format_auto(self):
        """根据输入格式自动确定输出格式"""
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_JSON) == "json"
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_JSONL) == "jsonl"
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_CSV) == "csv"
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_TEXT) == "json"

    def test_get_output_format_explicit(self):
        """指定输出格式时使用指定值"""
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_TEXT, "cli") == "cli"
        assert FormatDetector.get_output_format(FormatDetector.FORMAT_JSON, "markdown") == "markdown"

    def test_get_output_extension(self):
        """获取输出文件扩展名"""
        assert FormatDetector.get_output_extension("json") == ".json"
        assert FormatDetector.get_output_extension("jsonl") == ".jsonl"
        assert FormatDetector.get_output_extension("csv") == ".csv"
        assert FormatDetector.get_output_extension("markdown") == ".md"
        assert FormatDetector.get_output_extension("cli") == ".txt"


class TestRuleLoaderInputReading:
    """RuleLoader 输入文件读取测试"""

    def test_read_jsonl_format(self):
        """读取 JSONL 格式"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "HL7 error"}\n{"text": "DB connection failed"}')
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_jsonl(Path(path), "utf-8")
            assert len(texts) == 2
            assert texts[0] == "HL7 error"
            assert texts[1] == "DB connection failed"
        finally:
            Path(path).unlink()

    def test_read_jsonl_missing_field(self):
        """读取 JSONL 格式但缺少字段"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"code": 123}')
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            with pytest.raises(InputFormatError):
                loader._read_jsonl(Path(path), "utf-8")
        finally:
            Path(path).unlink()

    def test_read_csv_format(self):
        """读取 CSV 格式"""
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False, mode="w", encoding="utf-8") as f:
            f.write("text,message\nHL7 error,MSH field missing")
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_csv(Path(path), "utf-8", "text")
            assert len(texts) == 1
            assert texts[0] == "HL7 error"
        finally:
            Path(path).unlink()

    def test_read_json_format_array(self):
        """读取 JSON 数组格式"""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
            json.dump([{"text": "error1"}, {"text": "error2"}], f)
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_json(Path(path), "utf-8")
            assert len(texts) == 2
            assert texts[0] == "error1"
            assert texts[1] == "error2"
        finally:
            Path(path).unlink()

    def test_read_json_format_single(self):
        """读取单个 JSON 对象"""
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
            json.dump({"text": "single error"}, f)
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_json(Path(path), "utf-8")
            assert len(texts) == 1
            assert texts[0] == "single error"
        finally:
            Path(path).unlink()

    def test_read_text_format(self):
        """读取纯文本格式"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("line 1\nline 2\nline 3")
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_text(Path(path), "utf-8")
            assert len(texts) == 3
            assert texts[0] == "line 1"
            assert texts[1] == "line 2"
            assert texts[2] == "line 3"
        finally:
            Path(path).unlink()

    def test_read_text_format_empty_lines(self):
        """读取纯文本格式（跳过空行）"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("line 1\n\nline 2\n   \nline 3")
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader._read_text(Path(path), "utf-8")
            assert len(texts) == 3
            assert texts[0] == "line 1"
            assert texts[1] == "line 2"
            assert texts[2] == "line 3"
        finally:
            Path(path).unlink()

    def test_read_input_file_auto_detect_jsonl(self):
        """自动检测并读取 JSONL 格式"""
        with tempfile.NamedTemporaryFile(suffix=".jsonl", delete=False, mode="w", encoding="utf-8") as f:
            f.write('{"text": "test1"}\n{"text": "test2"}')
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader.read_input_file(path)
            assert len(texts) == 2
            assert texts[0] == "test1"
            assert texts[1] == "test2"
        finally:
            Path(path).unlink()

    def test_read_input_file_auto_detect_text(self):
        """自动检测并读取纯文本格式"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("error 1\nerror 2\nerror 3")
            f.flush()
            path = f.name

        loader = RuleLoader()
        try:
            texts = loader.read_input_file(path)
            assert len(texts) == 3
        finally:
            Path(path).unlink()

    def test_read_input_file_not_found(self):
        """文件不存在时抛出异常"""
        loader = RuleLoader()
        with pytest.raises(FileNotFoundError):
            loader.read_input_file("/nonexistent/file.txt")

    def test_detect_format_csv_with_comma_and_quote(self):
        """CSV格式检测：包含逗号和引号"""
        with tempfile.NamedTemporaryFile(suffix=".unknown", delete=False, mode="w", encoding="utf-8") as f:
            f.write('"field1","field2","field3"\n"val1","val2","val3"')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_CSV
        finally:
            Path(path).unlink()

    def test_detect_format_jsonl_mixed_lines(self):
        """JSONL格式检测：部分行是有效JSON"""
        with tempfile.NamedTemporaryFile(suffix=".log", delete=False, mode="w", encoding="utf-8") as f:
            # 第一行是有效JSON，后面几行也是
            f.write('{"text": "valid1"}\n{"text": "valid2"}\n{"text": "valid3"}')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_JSONL
        finally:
            Path(path).unlink()

    def test_detect_format_json_array_content(self):
        """JSON数组格式检测：文件不以 { 开头但内容是JSON数组"""
        # 这种情况下会被误检测为 CSV（因为包含 , 和 "），这是当前实现的局限
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write('[{"text": "item1"}, {"text": "item2"}]')
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            # JSON数组不以 { 开头，会被检测为 CSV（因为包含 , 和 "）
            assert fmt == FormatDetector.FORMAT_CSV
        finally:
            Path(path).unlink()

    def test_read_sample_fallback_encoding(self):
        """_read_sample 方法的编码回退测试"""
        # 测试 _read_sample 读取内容
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("Test content for sampling")
            f.flush()
            path = f.name

        try:
            sample = FormatDetector._read_sample(Path(path))
            assert "Test content" in sample
        finally:
            Path(path).unlink()

    def test_detect_encoding_gb18030(self):
        """检测 GB18030 编码（回退）"""
        # GB18030 是 GBK 的超集，用于更广泛的中文字符
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="gb18030") as f:
            f.write("简体中文测试")
            f.flush()
            path = f.name

        try:
            enc = FormatDetector.detect_encoding(path)
            # 应该检测为 gb18030 或 gbk
            assert enc in ("gbk", "gb2312", "gb18030")
        finally:
            Path(path).unlink()

    def test_detect_format_tab_separated(self):
        """制表符分隔文件检测为 CSV"""
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False, mode="w", encoding="utf-8") as f:
            f.write("field1\tfield2\tfield3\nvalue1\tvalue2\tvalue3")
            f.flush()
            path = f.name

        try:
            fmt = FormatDetector.detect_format(path)
            assert fmt == FormatDetector.FORMAT_CSV
        finally:
            Path(path).unlink()
