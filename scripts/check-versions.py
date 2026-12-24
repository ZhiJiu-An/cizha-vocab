#!/usr/bin/env python3
"""版本号一致性校验（release-quality-gates）

AGENTS.md §5.3 要求的版本号来源全部在这里校验：
  1. src-tauri/tauri.conf.json        → "version"
  2. frontend/package.json            → "version"
  3. frontend/package-lock.json       → packages[""].version（lockfileVersion 3 唯一稳定口径）
  4. backend/app/main.py              → APP_VERSION = "..."
  5. backend/app/paths.py             → _app_version() 兜底 return "..."

规则：
  - 任何一处取值与其他不一致 → 失败；
  - 解析失败（文件缺失 / JSON 缺字段 / 正则不匹配）同样算失败，绝不静默跳过；
  - 一次性列出全部差异项，而不是只报第一处；
  - `--expect <version>`：在互一致之上额外要求与参数相同（用于 tag 发布时校验
    tag 与包内版本一致，如 `check-versions.py --expect "${GITHUB_REF_NAME#v}"`）。

退出码：0 = 一致；1 = 存在不一致或解析失败。
"""
import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 纯标准库实现；只依赖 json 与 re，任何环境可直接运行
SEMVER_RE = r"\d+\.\d+\.\d+"


def json_sources():
    """三处 JSON 来源。返回 [(说明, Path, 取值函数)]"""
    tauri = REPO_ROOT / "src-tauri/tauri.conf.json"
    package = REPO_ROOT / "frontend/package.json"
    lockfile = REPO_ROOT / "frontend/package-lock.json"

    def read_json(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def tauri_version(data):
        return data["version"]

    def package_version(data):
        return data["version"]

    def lockfile_version(data):
        return data["packages"][""]["version"]

    return [
        ("src-tauri/tauri.conf.json:version", tauri, read_json, tauri_version),
        ("frontend/package.json:version", package, read_json, package_version),
        ('frontend/package-lock.json:packages[""].version', lockfile, read_json, lockfile_version),
    ]


def python_sources():
    """两处 Python 字面量来源（main.py 的 APP_VERSION 与 paths.py 的兜底常量）"""
    main_py = REPO_ROOT / "backend/app/main.py"
    paths_py = REPO_ROOT / "backend/app/paths.py"

    def read_text(path):
        return path.read_text(encoding="utf-8")

    def main_version(text):
        m = re.search(rf'APP_VERSION\s*=\s*"({SEMVER_RE})"', text)
        return m.group(1) if m else None

    def paths_version(text):
        # 兜底常量是 _app_version() 里 ImportError 分支的 return "x.y.z"
        m = re.search(rf'return\s+"({SEMVER_RE})"', text)
        return m.group(1) if m else None

    return [
        ("backend/app/main.py:APP_VERSION", main_py, read_text, main_version),
        ("backend/app/paths.py:兜底 return", paths_py, read_text, paths_version),
    ]


def collect():
    """采集全部来源。返回 [(说明, 值或 None, 错误或 None)]，None = 解析失败"""
    results = []
    for label, path, reader, extractor in json_sources() + python_sources():
        try:
            value = extractor(reader(path))
            if value is None:
                results.append((label, None, "未找到版本字段（正则 / 键缺失）"))
            else:
                results.append((label, value, None))
        except FileNotFoundError:
            results.append((label, None, f"文件不存在：{path}"))
        except (json.JSONDecodeError, KeyError, TypeError, OSError) as exc:
            results.append((label, None, f"{type(exc).__name__}: {exc}"))
    return results


def main():
    parser = argparse.ArgumentParser(description="校验五处版本号一致（解析失败同样判失败）")
    parser.add_argument("--expect", metavar="VERSION", default=None,
                        help="额外要求与该版本一致（tag 发布时用）")
    args = parser.parse_args()

    results = collect()
    for label, value, error in results:
        if error is not None:
            print(f"✗ {label}: 解析失败（{error}）")
        else:
            print(f"✓ {label}: {value}")

    problems = [(l, e) for l, v, e in results if e is not None]

    values = [v for _, v, e in results if e is None]
    if values and len(set(values)) > 1:
        distinct = ", ".join(f"{l}={v}" for l, v, e in results if e is None)
        problems.append(("各处取值不一致", distinct))

    if args.expect is not None and values and values[0] != args.expect:
        problems.append(("--expect 不匹配", f"期望 {args.expect}，实际 {values[0]}"))

    if problems:
        print(f"\n版本校验失败，共 {len(problems)} 处：")
        for label, detail in problems:
            print(f"  ✗ {label}: {detail}")
        return 1

    expect_note = f"（与 --expect {args.expect} 一致）" if args.expect else ""
    print(f"\n版本校验通过：{values[0]}{expect_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())