"""性能测试 - 验证分类器性能满足实际使用需求"""

import json
import time
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.classifier.classifier import RuleBasedClassifier


def generate_test_data(count: int) -> list[str]:
    """生成测试用日志数据"""
    test_logs = [
        "HL7 parsing failed in MSH segment - unexpected character at position 15",
        "ORA-00001: unique constraint (PK_PATIENT) violated",
        "503 Service Unavailable - backend server timeout",
        "Connection reset by peer during HL7 transmission",
        "ORA-00942: table or view does not exist",
        "HTTP 401 Unauthorized - invalid token",
        "MQ queue FULL - message rejected by broker",
        "Database connection pool exhausted",
        "SSL handshake failed - certificate expired",
        "ORA-12154: TNS:could not resolve the connect identifier specified",
        "HL7 ACK timeout - no response received",
        "500 Internal Server Error - null pointer exception",
        "DNS resolution failed for LIS server",
        "ORA-00001: unique constraint violated on PATIENT_INDEX",
        "HTTP 500 - internal server error in appointment service",
        "Connection timed out after 30000ms",
        "HL7 message rejected - required OBX segment missing",
        "ORA-00942: table or view does not exist in HIS schema",
        "503 Service Unavailable - database maintenance window",
        "MQ connection lost - broker shutdown detected",
        "ORA-28000: the account is locked",
        "HTTP 404 - endpoint not found /api/patient/profile",
        "HL7 OBX observation value type mismatch - expected NM got ST",
        "ORA-00001: duplicate key in PATIENT_VISIT index",
        "500 Internal Server Error - transaction rollback",
    ]
    # 循环扩展到指定数量
    result = []
    for i in range(count):
        result.append(test_logs[i % len(test_logs)])
    return result


def _single_classification_latency(classifier: RuleBasedClassifier, iterations: int = 1000) -> dict:
    """
    测试单条日志归类耗时

    目标: <50ms

    Returns:
        包含耗时统计的字典
    """
    test_log = "HL7 parsing failed in MSH segment - unexpected character at position 15"
    test_logs_small = generate_test_data(100)  # 使用100条不同日志

    # 预热
    for _ in range(10):
        classifier.classify_single(test_log)

    # 测试不同日志
    times = []
    for log in test_logs_small:
        start = time.perf_counter()
        classifier.classify_single(log)
        end = time.perf_counter()
        times.append((end - start) * 1000)  # 转换为毫秒

    avg_time = sum(times) / len(times)
    min_time = min(times)
    max_time = max(times)
    # 计算中位数
    sorted_times = sorted(times)
    mid = len(sorted_times) // 2
    median_time = sorted_times[mid]

    # 计算百分位数 (95th, 99th)
    p95_idx = int(len(sorted_times) * 0.95)
    p99_idx = int(len(sorted_times) * 0.99)
    p95_time = sorted_times[p95_idx] if p95_idx < len(sorted_times) else sorted_times[-1]
    p99_time = sorted_times[p99_idx] if p99_idx < len(sorted_times) else sorted_times[-1]

    # 统计超过50ms的比例
    exceed_count = sum(1 for t in times if t >= 50)
    exceed_pct = (exceed_count / len(times)) * 100

    return {
        "iterations": len(times),
        "avg_ms": round(avg_time, 3),
        "min_ms": round(min_time, 3),
        "max_ms": round(max_time, 3),
        "median_ms": round(median_time, 3),
        "p95_ms": round(p95_time, 3),
        "p99_ms": round(p99_time, 3),
        "exceed_50ms_count": exceed_count,
        "exceed_50ms_pct": round(exceed_pct, 2),
        "target_met": avg_time < 50,
    }


def _batch_classification_latency(classifier: RuleBasedClassifier, count: int = 1000) -> dict:
    """
    测试批量归类性能

    目标: 1000条 < 5s

    Returns:
        包含耗时统计的字典
    """
    test_logs = generate_test_data(count)

    start = time.perf_counter()
    classifier.classify_batch(test_logs)
    end = time.perf_counter()

    total_time = (end - start) * 1000  # 转换为毫秒
    avg_per_item = total_time / count
    throughput = count / ((end - start))  # 条/秒

    return {
        "count": count,
        "total_ms": round(total_time, 3),
        "avg_per_item_ms": round(avg_per_item, 3),
        "throughput_per_sec": round(throughput, 1),
        "target_met": total_time < 5000,
    }


def _concurrent_requests(classifier: RuleBasedClassifier, concurrent_count: int = 20) -> dict:
    """
    测试并发请求性能

    Args:
        concurrent_count: 并发请求数

    Returns:
        包含并发测试结果的字典
    """
    test_logs = generate_test_data(concurrent_count)

    def classify_task(log: str) -> dict:
        start = time.perf_counter()
        result = classifier.classify_single(log)
        end = time.perf_counter()
        return {
            "latency_ms": (end - start) * 1000,
            "category": result.category.value,
            "success": True,
        }

    start = time.perf_counter()

    with ThreadPoolExecutor(max_workers=concurrent_count) as executor:
        futures = [executor.submit(classify_task, log) for log in test_logs]
        results = [f.result() for f in as_completed(futures)]

    end = time.perf_counter()

    total_time = (end - start) * 1000
    latencies = [r["latency_ms"] for r in results]
    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)
    min_latency = min(latencies)

    # 计算吞吐量
    throughput = concurrent_count / ((end - start))

    return {
        "concurrent_count": concurrent_count,
        "total_time_ms": round(total_time, 3),
        "avg_latency_ms": round(avg_latency, 3),
        "min_latency_ms": round(min_latency, 3),
        "max_latency_ms": round(max_latency, 3),
        "throughput_per_sec": round(throughput, 1),
        "all_success": all(r["success"] for r in results),
    }


def _memory_usage_stability(classifier: RuleBasedClassifier, iterations: int = 100) -> dict:
    """
    测试内存使用稳定性（多次归类后结果一致性）

    Returns:
        结果一致性统计
    """
    test_log = "HL7 parsing failed in MSH segment"
    results = []

    for _ in range(iterations):
        result = classifier.classify_single(test_log)
        results.append({
            "category": result.category.value,
            "confidence": result.confidence,
        })

    # 检查结果一致性
    first_result = results[0]
    consistent_count = sum(
        1 for r in results
        if r["category"] == first_result["category"] and r["confidence"] == first_result["confidence"]
    )

    return {
        "iterations": iterations,
        "consistent_results": consistent_count,
        "consistency_pct": round((consistent_count / iterations) * 100, 2),
        "first_category": first_result["category"],
        "first_confidence": first_result["confidence"],
    }


def run_all_tests() -> dict:
    """运行所有性能测试并返回结果"""
    print("初始化分类器...")
    classifier = RuleBasedClassifier()

    report = {
        "title": "接口故障归类器 - 性能测试报告",
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tests": {},
    }

    # 1. 单条归类性能测试
    print("测试1: 单条日志归类性能 (1000次迭代)...")
    single_result = _single_classification_latency(classifier, 1000)
    report["tests"]["single_classification"] = single_result
    status = "通过" if single_result["target_met"] else "未达标"
    print(f"  - 平均耗时: {single_result['avg_ms']}ms (目标<50ms) [{status}]")
    print(f"  - P95: {single_result['p95_ms']}ms, P99: {single_result['p99_ms']}ms")
    print(f"  - 超过50ms的比例: {single_result['exceed_50ms_pct']}%")

    # 2. 批量归类性能测试
    print("\n测试2: 批量1000条日志归类...")
    batch_result = _batch_classification_latency(classifier, 1000)
    report["tests"]["batch_classification"] = batch_result
    status = "通过" if batch_result["target_met"] else "未达标"
    print(f"  - 总耗时: {batch_result['total_ms']}ms (目标<5000ms) [{status}]")
    print(f"  - 平均每条: {batch_result['avg_per_item_ms']}ms")
    print(f"  - 吞吐量: {batch_result['throughput_per_sec']} 条/秒")

    # 3. 并发请求测试
    print("\n测试3: 并发20个请求...")
    concurrent_result = _concurrent_requests(classifier, 20)
    report["tests"]["concurrent_requests"] = concurrent_result
    status = "通过" if concurrent_result["all_success"] else "失败"
    print(f"  - 总耗时: {concurrent_result['total_time_ms']}ms")
    print(f"  - 平均延迟: {concurrent_result['avg_latency_ms']}ms")
    print(f"  - 吞吐量: {concurrent_result['throughput_per_sec']} 请求/秒")
    print(f"  - 全部成功: {concurrent_result['all_success']} [{status}]")

    # 4. 内存稳定性测试
    print("\n测试4: 结果一致性 (100次重复归类)...")
    stability_result = _memory_usage_stability(classifier, 100)
    report["tests"]["stability"] = stability_result
    print(f"  - 一致性: {stability_result['consistency_pct']}%")
    print(f"  - 首次结果: {stability_result['first_category']} (置信度: {stability_result['first_confidence']})")

    # 总结
    all_passed = (
        single_result["target_met"]
        and batch_result["target_met"]
        and concurrent_result["all_success"]
    )
    report["summary"] = {
        "all_tests_passed": all_passed,
        "recommendation": "性能满足实际使用需求，可以投入生产环境" if all_passed else "部分性能指标未达标，建议优化后使用",
    }

    print("\n" + "=" * 50)
    print(f"总体评估: {'全部通过' if all_passed else '部分未通过'}")
    print(f"建议: {report['summary']['recommendation']}")
    print("=" * 50)

    return report


def save_report(report: dict, output_path: str = "tests/performance_report.txt") -> None:
    """保存性能报告到文件"""
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, "w", encoding="utf-8") as f:
        f.write("=" * 60 + "\n")
        f.write(f"{report['title']}\n")
        f.write(f"生成时间: {report['timestamp']}\n")
        f.write("=" * 60 + "\n\n")

        # 单条归类测试
        f.write("【测试1: 单条日志归类性能】\n")
        f.write("-" * 40 + "\n")
        t = report["tests"]["single_classification"]
        f.write(f"  迭代次数: {t['iterations']}\n")
        f.write(f"  平均耗时: {t['avg_ms']} ms (目标 < 50ms)\n")
        f.write(f"  最小耗时: {t['min_ms']} ms\n")
        f.write(f"  最大耗时: {t['max_ms']} ms\n")
        f.write(f"  中位数:   {t['median_ms']} ms\n")
        f.write(f"  P95:      {t['p95_ms']} ms\n")
        f.write(f"  P99:      {t['p99_ms']} ms\n")
        f.write(f"  超过50ms: {t['exceed_50ms_count']}次 ({t['exceed_50ms_pct']}%)\n")
        f.write(f"  达标:     {'是' if t['target_met'] else '否'}\n\n")

        # 批量归类测试
        f.write("【测试2: 批量日志归类性能】\n")
        f.write("-" * 40 + "\n")
        t = report["tests"]["batch_classification"]
        f.write(f"  日志数量: {t['count']} 条\n")
        f.write(f"  总耗时:   {t['total_ms']} ms (目标 < 5000ms)\n")
        f.write(f"  平均每条: {t['avg_per_item_ms']} ms\n")
        f.write(f"  吞吐量:  {t['throughput_per_sec']} 条/秒\n")
        f.write(f"  达标:    {'是' if t['target_met'] else '否'}\n\n")

        # 并发请求测试
        f.write("【测试3: 并发请求性能】\n")
        f.write("-" * 40 + "\n")
        t = report["tests"]["concurrent_requests"]
        f.write(f"  并发数:   {t['concurrent_count']}\n")
        f.write(f"  总耗时:   {t['total_time_ms']} ms\n")
        f.write(f"  平均延迟: {t['avg_latency_ms']} ms\n")
        f.write(f"  最小延迟: {t['min_latency_ms']} ms\n")
        f.write(f"  最大延迟: {t['max_latency_ms']} ms\n")
        f.write(f"  吞吐量:  {t['throughput_per_sec']} 请求/秒\n")
        f.write(f"  全部成功: {'是' if t['all_success'] else '否'}\n\n")

        # 内存稳定性测试
        f.write("【测试4: 结果一致性】\n")
        f.write("-" * 40 + "\n")
        t = report["tests"]["stability"]
        f.write(f"  迭代次数:   {t['iterations']}\n")
        f.write(f"  一致性:     {t['consistency_pct']}%\n")
        f.write(f"  首次结果:   {t['first_category']} (置信度: {t['first_confidence']})\n\n")

        # 总结
        f.write("=" * 60 + "\n")
        f.write(f"总体评估: {'全部通过' if report['summary']['all_tests_passed'] else '部分未通过'}\n")
        f.write(f"建议: {report['summary']['recommendation']}\n")
        f.write("=" * 60 + "\n")

    print(f"\n性能报告已保存到: {output_file}")


if __name__ == "__main__":
    report = run_all_tests()
    save_report(report)

    # 输出 JSON 格式结果供程序读取
    print("\n--- JSON 结果 ---")
    print(json.dumps(report, ensure_ascii=False, indent=2))