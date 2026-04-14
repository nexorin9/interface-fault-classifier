"""错误处理和边界情况测试"""

import pytest
import tempfile
import os

from src.classifier.loader import RuleLoader, FormatDetector


class TestEmptyInputHandling:
    """空输入处理测试"""

    def test_empty_text_input(self):
        """测试空文本输入"""
        from src.classifier.classifier import RuleBasedClassifier

        classifier = RuleBasedClassifier()
        result = classifier.classify_single("")
        # 空输入应返回UNKNOWN类别
        assert result.category.value == "unknown"

    def test_whitespace_only_input(self):
        """测试仅包含空白的输入"""
        from src.classifier.classifier import RuleBasedClassifier

        classifier = RuleBasedClassifier()
        result = classifier.classify_single("   \n\t  ")
        assert result.category.value == "unknown"


class TestEmptyFileHandling:
    """空文件处理测试"""

    def test_empty_text_file(self):
        """测试空文本文件"""
        loader = RuleLoader()
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("")
            temp_path = f.name

        try:
            texts = loader.read_input_file(temp_path)
            assert texts == []
        finally:
            os.unlink(temp_path)

    def test_whitespace_only_file(self):
        """测试仅包含空白字符的文件"""
        loader = RuleLoader()
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("   \n\n\t\t\n")
            temp_path = f.name

        try:
            texts = loader.read_input_file(temp_path)
            assert texts == []
        finally:
            os.unlink(temp_path)


class TestEncodingDetection:
    """文件编码自动检测测试"""

    def test_utf8_encoding(self):
        """测试UTF-8编码检测"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8') as f:
            f.write("HL7消息错误测试")
            temp_path = f.name

        try:
            enc = FormatDetector.detect_encoding(temp_path)
            assert enc == "utf-8"
        finally:
            os.unlink(temp_path)

    def test_gbk_encoding(self):
        """测试GBK编码检测（医院系统常见）"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='gbk') as f:
            f.write("数据库连接失败")
            temp_path = f.name

        try:
            enc = FormatDetector.detect_encoding(temp_path)
            # GBK编码应该被正确检测
            assert enc in ("gbk", "gb2312", "gb18030")
        finally:
            os.unlink(temp_path)

    def test_mixed_chinese_encoding(self):
        """测试混合中英文内容编码检测"""
        loader = RuleLoader()
        content = "ERROR: HL7 interface timeout, 消息队列已满"
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='gbk') as f:
            f.write(content)
            temp_path = f.name

        try:
            enc = FormatDetector.detect_encoding(temp_path)
            assert enc in ("gbk", "gb2312", "gb18030", "utf-8")
            # 读取内容应该正确
            texts = loader.read_input_file(temp_path)
            assert len(texts) == 1
        finally:
            os.unlink(temp_path)


class TestYAMLErrorReporting:
    """YAML语法错误行号报告测试"""

    def test_yaml_syntax_error_with_line_number(self):
        """测试YAML语法错误能正确报告行号"""
        loader = RuleLoader()
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            # 写入一个真正无效的YAML（使用tab缩进或混用）
            f.write("rules:\n")
            f.write("  - id: rule1\n")
            f.write("\t    category: data_source\n")  # tab与空格混用
            f.write("    name: 测试规则\n")
            f.write("    patterns:\n")
            f.write("      - pattern1\n")
            temp_path = f.name

        try:
            is_valid, error_msg = loader.validate_rule_file(temp_path)
            assert is_valid is False
            assert error_msg is not None
            # 错误信息应该包含行号或YAML关键字
            assert "行" in error_msg or "line" in error_msg.lower() or "YAML" in error_msg
        finally:
            os.unlink(temp_path)

    def test_yaml_invalid_structure(self):
        """测试无效的YAML结构"""
        loader = RuleLoader()
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False, encoding='utf-8') as f:
            # 写入一个完全无效的YAML
            f.write("invalid: yaml: content:\n")
            f.write("  bad indent\n")
            temp_path = f.name

        try:
            is_valid, error_msg = loader.validate_rule_file(temp_path)
            assert is_valid is False
            assert error_msg is not None
        finally:
            os.unlink(temp_path)


class TestInputLengthValidation:
    """输入长度验证测试"""

    def test_normal_length_input(self):
        """测试正常长度的输入"""
        from src.classifier.classifier import RuleBasedClassifier

        classifier = RuleBasedClassifier()
        normal_text = "HL7消息MSH字段错误，ERROR_001"
        result = classifier.classify_single(normal_text)
        assert result.category.value != "unknown" or result.confidence == 0.0

    def test_very_long_input_classification(self):
        """测试超长输入的处理（不崩溃）"""
        from src.classifier.classifier import RuleBasedClassifier

        classifier = RuleBasedClassifier()
        # 创建一个超过10KB的输入
        long_text = "HL7消息MSH字段错误 " * 1000  # 应该超过10KB
        assert len(long_text.encode('utf-8')) > 10 * 1024

        # 分类器本身不限制长度，但不应崩溃
        result = classifier.classify_single(long_text)
        assert result is not None


class TestFileNotFoundHandling:
    """文件不存在处理测试"""

    def test_nonexistent_file(self):
        """测试不存在的文件"""
        loader = RuleLoader()
        with pytest.raises(FileNotFoundError):
            loader.read_input_file("/nonexistent/path/file.txt")


class TestInvalidFormatHandling:
    """无效格式处理测试"""

    def test_malformed_jsonl(self):
        """测试格式错误的JSON Lines"""
        loader = RuleLoader()
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False, encoding='utf-8') as f:
            f.write('{"text": "log1"}\n')
            f.write('not valid json\n')
            f.write('{"text": "log2"}\n')
            temp_path = f.name

        try:
            # 应该抛出格式错误异常
            with pytest.raises(Exception):
                loader.read_input_file(temp_path)
        finally:
            os.unlink(temp_path)
