"""Flask Web API - 接口故障归类服务"""

from pathlib import Path
from typing import Optional

import yaml
from flask import Flask, jsonify, request, render_template
from flask_cors import CORS

from src.classifier.classifier import RuleBasedClassifier

# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 创建Flask应用
app = Flask(__name__,
            static_folder=str(PROJECT_ROOT / "static"),
            template_folder=str(PROJECT_ROOT / "templates"))

# 配置CORS
CORS(app, resources={r"/api/*": {"origins": "*"}})

# 规则目录
RULES_DIR = PROJECT_ROOT / "rules"

# 初始化分类器
classifier: Optional[RuleBasedClassifier] = None


@app.route("/")
@app.route("/index")
def index():
    """主页"""
    return render_template("index.html")


def get_classifier() -> RuleBasedClassifier:
    """获取或初始化分类器实例"""
    global classifier
    if classifier is None:
        classifier = RuleBasedClassifier(rules_dir=str(RULES_DIR))
    return classifier


@app.route("/api/health", methods=["GET"])
def health_check():
    """
    健康检查接口

    Returns:
        JSON: {"status": "ok", "service": "interface-fault-classifier"}
    """
    return jsonify({
        "status": "ok",
        "service": "interface-fault-classifier",
        "version": "1.0.0"
    })


MAX_INPUT_LENGTH = 10 * 1024  # 10KB


@app.route("/api/classify", methods=["POST"])
def classify_single():
    """
    单条日志归类接口

    Request Body:
        JSON: {"text": "日志文本", "min_confidence": 0.0}

    Returns:
        JSON: ClassificationResult
    """
    data = request.get_json()

    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "text字段不能为空"}), 400

    # 检查输入长度
    if len(text.encode("utf-8")) > MAX_INPUT_LENGTH:
        return jsonify({
            "error": f"输入文本超长（{len(text.encode('utf-8'))} 字节），最大支持 {MAX_INPUT_LENGTH} 字节（10KB）",
            "hint": "请缩短日志文本或分批处理"
        }), 400

    min_confidence = data.get("min_confidence", 0.0)

    try:
        clf = get_classifier()
        result = clf.classify_single(text, min_confidence=min_confidence)
        return jsonify(result.to_dict())
    except Exception as e:
        return jsonify({"error": f"归类失败: {str(e)}"}), 500


@app.route("/api/classify/batch", methods=["POST"])
def classify_batch():
    """
    批量日志归类接口

    Request Body:
        JSON: {"logs": ["日志1", "日志2", ...], "min_confidence": 0.0}

    Returns:
        JSON: {"results": [ClassificationResult, ...], "count": int}
    """
    data = request.get_json()

    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    logs = data.get("logs", [])
    if not logs:
        return jsonify({"error": "logs字段不能为空"}), 400

    if not isinstance(logs, list):
        return jsonify({"error": "logs字段必须是数组"}), 400

    # 检查每条日志长度
    oversized = []
    for i, log in enumerate(logs):
        if len(log.encode("utf-8")) > MAX_INPUT_LENGTH:
            oversized.append(f"第{i+1}条日志（{len(log.encode('utf-8'))} 字节）")
    if oversized:
        return jsonify({
            "error": f"以下日志文本超长，最大支持 {MAX_INPUT_LENGTH} 字节（10KB）",
            "details": oversized,
            "hint": "请缩短超长日志或分批处理"
        }), 400

    min_confidence = data.get("min_confidence", 0.0)

    try:
        clf = get_classifier()
        results = clf.classify_batch(logs, min_confidence=min_confidence)
        return jsonify({
            "results": [r.to_dict() for r in results],
            "count": len(results)
        })
    except Exception as e:
        return jsonify({"error": f"批量归类失败: {str(e)}"}), 500


@app.route("/api/rules", methods=["GET"])
def list_rules():
    """
    规则列表接口

    Query Parameters:
        category (optional): 按类别筛选

    Returns:
        JSON: {"rules": [rule.to_dict(), ...], "count": int}
    """
    category_filter = request.args.get("category")

    try:
        clf = get_classifier()
        rules = clf.get_rules()

        if category_filter:
            from src.classifier.rules import RuleCategory
            try:
                cat = RuleCategory(category_filter)
                rules = [r for r in rules if r.category == cat]
            except ValueError:
                return jsonify({"error": f"无效的类别: {category_filter}"}), 400

        return jsonify({
            "rules": [r.to_dict() for r in rules],
            "count": len(rules)
        })
    except Exception as e:
        return jsonify({"error": f"获取规则列表失败: {str(e)}"}), 500


@app.route("/api/rules/export", methods=["GET"])
def export_rules():
    """
    导出规则库接口

    Query Parameters:
        format (optional): 输出格式 (yaml/json)，默认yaml

    Returns:
        YAML或JSON格式的规则库
    """
    output_format = request.args.get("format", "yaml")

    try:
        clf = get_classifier()
        rules = clf.get_rules()

        if output_format == "json":
            data = {"rules": [r.to_dict() for r in rules]}
            return jsonify(data)
        else:
            # 导出为YAML格式
            data = {"rules": [r.to_dict() for r in rules]}
            yaml_str = yaml.dump(data, allow_unicode=True, default_flow_style=False)
            return yaml_str, 200, {"Content-Type": "text/plain; charset=utf-8"}
    except Exception as e:
        return jsonify({"error": f"导出规则失败: {str(e)}"}), 500


@app.route("/api/rules", methods=["POST"])
def add_rule():
    """
    添加新规则接口

    Request Body:
        JSON: {
            "category": "data_source|transmission|receiver|config",
            "name": "规则名称",
            "patterns": ["pattern1", "pattern2"],
            "weight": 0.9,
            "troubleshooting_order": 1,
            "action": "建议动作",
            "description": "规则描述"
        }

    Returns:
        JSON: {"rule": rule.to_dict(), "message": "规则添加成功"}
    """
    data = request.get_json()

    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    category_str = data.get("category")
    if not category_str:
        return jsonify({"error": "category字段不能为空"}), 400

    patterns = data.get("patterns", [])
    if isinstance(patterns, str):
        patterns = [patterns]
    if not patterns:
        return jsonify({"error": "patterns字段不能为空"}), 400

    try:
        from src.classifier.rules import RuleCategory, ClassificationRule

        cat_enum = RuleCategory(category_str)
    except ValueError:
        return jsonify({"error": f"无效的类别: {category_str}"}), 400

    weight = data.get("weight", 1.0)
    if not 0.0 <= weight <= 1.0:
        return jsonify({"error": "weight必须在0.0-1.0之间"}), 400

    clf = get_classifier()

    # 生成规则ID
    existing_ids = [r.id for r in clf.get_rules()]
    rule_id = data.get("id")
    if not rule_id:
        rule_id = f"custom_{len(existing_ids):03d}"
        while rule_id in existing_ids:
            rule_id = f"custom_{int(rule_id.split('_')[1]) + 1:03d}"
    elif rule_id in existing_ids:
        return jsonify({"error": f"规则ID {rule_id} 已存在"}), 400

    # 创建规则
    new_rule = ClassificationRule(
        id=rule_id,
        category=cat_enum,
        name=data.get("name", f"自定义规则_{rule_id}"),
        patterns=patterns,
        weight=weight,
        troubleshooting_order=data.get("troubleshooting_order", 1),
        action=data.get("action", ""),
        enabled=data.get("enabled", True),
        description=data.get("description", ""),
    )

    # 添加到分类器
    clf.add_rule(new_rule)

    # 保存到文件
    rules_file = RULES_DIR / "default_rules.yaml"
    clf.loader.save_rules(clf.get_rules(), str(rules_file))

    return jsonify({
        "rule": new_rule.to_dict(),
        "message": "规则添加成功"
    }), 201


@app.route("/api/rules/<rule_id>", methods=["DELETE"])
def delete_rule(rule_id: str):
    """
    删除规则接口

    Path Parameters:
        rule_id: 规则ID

    Returns:
        JSON: {"message": "规则删除成功"}
    """
    clf = get_classifier()

    # 查找规则
    rule_exists = False
    for rule in clf.get_rules():
        if rule.id == rule_id:
            rule_exists = True
            break

    if not rule_exists:
        return jsonify({"error": f"未找到ID为 {rule_id} 的规则"}), 404

    # 删除规则
    success = clf.remove_rule(rule_id)
    if not success:
        return jsonify({"error": "删除规则失败"}), 500

    # 保存到文件
    rules_file = RULES_DIR / "default_rules.yaml"
    clf.loader.save_rules(clf.get_rules(), str(rules_file))

    return jsonify({"message": f"规则 {rule_id} 已删除"})


@app.route("/api/rules/<rule_id>", methods=["PUT"])
def update_rule(rule_id: str):
    """
    更新规则接口

    Path Parameters:
        rule_id: 规则ID

    Request Body:
        JSON: {
            "name": "规则名称",
            "patterns": ["pattern1"],
            "weight": 0.9,
            "troubleshooting_order": 1,
            "action": "建议动作",
            "enabled": true,
            "description": "规则描述"
        }

    Returns:
        JSON: {"rule": updated_rule.to_dict(), "message": "规则更新成功"}
    """
    data = request.get_json()

    if not data:
        return jsonify({"error": "请求体不能为空"}), 400

    clf = get_classifier()
    rules = clf.get_rules()

    # 查找规则
    rule_index = None
    for i, rule in enumerate(rules):
        if rule.id == rule_id:
            rule_index = i
            break

    if rule_index is None:
        return jsonify({"error": f"未找到ID为 {rule_id} 的规则"}), 404

    rule = rules[rule_index]

    # 更新字段
    if "name" in data:
        rule.name = data["name"]
    if "patterns" in data:
        patterns = data["patterns"]
        if isinstance(patterns, str):
            patterns = [patterns]
        rule.patterns = patterns
    if "weight" in data:
        weight = data["weight"]
        if not 0.0 <= weight <= 1.0:
            return jsonify({"error": "weight必须在0.0-1.0之间"}), 400
        rule.weight = weight
    if "troubleshooting_order" in data:
        rule.troubleshooting_order = data["troubleshooting_order"]
    if "action" in data:
        rule.action = data["action"]
    if "enabled" in data:
        rule.enabled = data["enabled"]
    if "description" in data:
        rule.description = data["description"]

    # 保存到文件
    rules_file = RULES_DIR / "default_rules.yaml"
    clf.loader.save_rules(clf.get_rules(), str(rules_file))

    return jsonify({
        "rule": rule.to_dict(),
        "message": "规则更新成功"
    })


if __name__ == "__main__":
    # 确保rules目录存在
    RULES_DIR.mkdir(parents=True, exist_ok=True)

    # 启动Flask开发服务器
    import argparse

    parser = argparse.ArgumentParser(description="接口故障归类Web服务")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=5000, help="监听端口")
    parser.add_argument("--debug", action="store_true", help="开启调试模式")
    args = parser.parse_args()

    print(f"启动Web服务: http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=args.debug)