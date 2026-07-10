# pytest를 실행하고 결과를 JSON/CSV/Markdown 기능 테스트 보고서로 변환합니다.
# 통과/실패 건수, 실패한 테스트 케이스, 예외 메시지를 담습니다.
import csv
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT_DIR = TESTS_DIR.parent
REPORTS_DIR = TESTS_DIR / "reports"
JUNIT_XML_PATH = REPORTS_DIR / "pytest_report.xml"
COVERAGE_JSON_PATH = REPORTS_DIR / "coverage.json"


def run_pytest() -> int:
    REPORTS_DIR.mkdir(exist_ok=True)
    result = subprocess.run(
        [
            sys.executable, "-m", "pytest",
            f"--junitxml={JUNIT_XML_PATH}",
            "--cov=app", "--cov=quality",
            f"--cov-report=json:{COVERAGE_JSON_PATH}",
        ],
        cwd=ROOT_DIR,
    )
    return result.returncode


def parse_coverage_percent() -> float | None:
    """coverage.json의 전체 커버리지(%)를 읽습니다. 없으면(측정 실패 등) None."""
    if not COVERAGE_JSON_PATH.exists():
        return None
    with open(COVERAGE_JSON_PATH, "r", encoding="utf-8") as f:
        cov_data = json.load(f)
    return cov_data.get("totals", {}).get("percent_covered")


def parse_junit_xml() -> dict:
    root = ET.parse(JUNIT_XML_PATH).getroot()
    suite = root.find("testsuite") if root.tag == "testsuites" else root

    cases = []
    for case in suite.findall("testcase"):
        failure = case.find("failure")
        error = case.find("error")
        skipped = case.find("skipped")
        problem = failure if failure is not None else error

        if problem is not None:
            status = "실패"
            message = problem.get("message", "")
            detail = (problem.text or "").strip()
        elif skipped is not None:
            status = "건너뜀"
            message = skipped.get("message", "")
            detail = ""
        else:
            status = "통과"
            message = ""
            detail = ""

        cases.append({
            "classname": case.get("classname", ""),
            "name": case.get("name", ""),
            "time_sec": float(case.get("time", 0)),
            "status": status,
            "message": message,
            "detail": detail,
        })

    summary = {
        "total": int(suite.get("tests", 0)),
        "failures": int(suite.get("failures", 0)),
        "errors": int(suite.get("errors", 0)),
        "skipped": int(suite.get("skipped", 0)),
        "duration_sec": float(suite.get("time", 0)),
    }
    summary["passed"] = summary["total"] - summary["failures"] - summary["errors"] - summary["skipped"]
    summary["all_passed"] = (summary["failures"] + summary["errors"]) == 0
    summary["coverage_percent"] = parse_coverage_percent()

    return {"summary": summary, "cases": cases}


def write_json(data: dict) -> None:
    path = REPORTS_DIR / "functional_test_report.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def write_csv(data: dict) -> None:
    path = REPORTS_DIR / "functional_test_report.csv"
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["classname", "name", "time_sec", "status", "message"]
        )
        writer.writeheader()
        for c in data["cases"]:
            writer.writerow({k: c[k] for k in ["classname", "name", "time_sec", "status", "message"]})


def write_markdown(data: dict) -> None:
    s = data["summary"]
    lines = [
        "# 기능 테스트 보고서 (pytest)",
        "",
        f"- 생성 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 총 {s['total']}건 중 통과 {s['passed']}건 / 실패 {s['failures'] + s['errors']}건 / 건너뜀 {s['skipped']}건",
        f"- 전체 통과 여부: {'예' if s['all_passed'] else '아니오'}",
        f"- 실행 시간: {s['duration_sec']:.2f}초",
        f"- 코드 커버리지: {s['coverage_percent']:.1f}%" if s.get("coverage_percent") is not None else "- 코드 커버리지: 측정 실패",
        "",
        "## 케이스별 결과",
        "",
        "| 클래스 | 테스트 | 상태 | 시간(초) |",
        "|---|---|---|---|",
    ]
    for c in data["cases"]:
        lines.append(f"| {c['classname']} | {c['name']} | {c['status']} | {c['time_sec']:.3f} |")

    failed_cases = [c for c in data["cases"] if c["status"] == "실패"]
    if failed_cases:
        lines.append("")
        lines.append("## 실패한 테스트 케이스 상세 (예외 메시지)")
        for c in failed_cases:
            lines.append("")
            lines.append(f"### {c['classname']}::{c['name']}")
            lines.append("")
            lines.append("```")
            lines.append(c["detail"] or c["message"])
            lines.append("```")

    path = REPORTS_DIR / "functional_test_report.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> int:
    exit_code = run_pytest()

    if not JUNIT_XML_PATH.exists():
        print("[ERROR] pytest 실행 결과(junit xml)를 찾을 수 없습니다.", file=sys.stderr)
        return 1

    data = parse_junit_xml()
    write_json(data)
    write_csv(data)
    write_markdown(data)

    s = data["summary"]
    print(f"\n[REPORT] 기능 테스트 리포트 생성 완료: {s['passed']}/{s['total']} 통과")
    print(f"  - {REPORTS_DIR / 'functional_test_report.json'}")
    print(f"  - {REPORTS_DIR / 'functional_test_report.csv'}")
    print(f"  - {REPORTS_DIR / 'functional_test_report.md'}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
