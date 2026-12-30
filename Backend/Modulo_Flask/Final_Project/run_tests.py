
# Uso:
# python run_tests.py

import argparse
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import sys
import time

import pytest


class ReportCollector:

    def __init__(self):
        self.passed = []
        self.failed = []
        self.skipped = []
        self.by_file = defaultdict(
            lambda: {"passed": 0, "failed": 0, "skipped": 0})

    def pytest_runtest_logreport(self, report):
        file_name = Path(report.nodeid.split("::")[0]).name
        if report.when == "call":
            if report.passed:
                self.passed.append(report.nodeid)
                self.by_file[file_name]["passed"] += 1
            elif report.failed:
                self.failed.append((report.nodeid, str(report.longrepr)))
                self.by_file[file_name]["failed"] += 1
            elif report.skipped:
                self.skipped.append(report.nodeid)
                self.by_file[file_name]["skipped"] += 1
        elif report.when in ("setup", "teardown") and report.failed:
            self.failed.append((report.nodeid, str(report.longrepr)))
            self.by_file[file_name]["failed"] += 1


def build_report(collector, elapsed_seconds):
    total = len(collector.passed) + len(collector.failed) + \
        len(collector.skipped)
    status = "EXITO" if not collector.failed else "FALLO"
    lines = [
        "=" * 60,
        "REPORTE DE EJECUCION DE UNIT TESTS",
        "=" * 60,
        f"Fecha:     {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Resultado: {status}",
        f"Duracion:  {elapsed_seconds:.2f}s",
        f"Totales:   {total} tests | {len(collector.passed)} pasaron | "
        f"{len(collector.failed)} fallaron | {len(collector.skipped)} omitidos",
        "-" * 60,
        "Detalle por archivo:",
    ]

    for file_name in sorted(collector.by_file):
        counts = collector.by_file[file_name]
        lines.append(
            f"  - {file_name}: "
            f"{counts['passed']} OK, {counts['failed']} FAIL, {counts['skipped']} SKIP"
        )

    if collector.failed:
        lines.append("-" * 60)
        lines.append("Tests fallidos:")
        for nodeid, _detail in collector.failed:
            lines.append(f"  * {nodeid}")

    lines.append("=" * 60)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Ejecuta la suite de pytest y genera un reporte resumido."
    )
    parser.add_argument(
        "--output",
        help="Ruta opcional para guardar el reporte en un archivo de texto.",
    )
    args = parser.parse_args()

    project_dir = Path(__file__).resolve().parent
    tests_dir = project_dir / "tests"
    collector = ReportCollector()

    start = time.perf_counter()
    exit_code = pytest.main(
        [
            str(tests_dir),
            f"--rootdir={project_dir}",
            f"-o=cache_dir={project_dir / '.pytest_cache'}",
            "-v",
        ],
        plugins=[collector],
    )
    elapsed = time.perf_counter() - start

    report_text = build_report(collector, elapsed)
    print("\n" + report_text)

    if args.output:
        output_path = Path(args.output)
        output_path.write_text(report_text + "\n", encoding="utf-8")
        print(f"Reporte guardado en: {output_path.resolve()}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
