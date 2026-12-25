#!/usr/bin/env python3
"""从 Tauri 构建产物生成 updater 的 latest.json。

tauri build 开启 createUpdaterArtifacts 后产出 .app.tar.gz + .sig，但不生成
latest.json。本脚本按产物目录的**实际文件名**解析更新包与签名，输出 GitHub
Releases 端点所需的 JSON。

用法：
    python3 scripts/make-latest-json.py <产物目录> <tag> <输出路径> [url-name]

macOS 下产物目录即 src-tauri/target/release/bundle/macos（updater 包所在处）。

[url-name] 可选：Release 附件的实际文件名。**GitHub 附件名不支持中文**
（productName「词札」开头的文件名会被 GitHub 剥成「app.tar.gz」），因此 CI
统一用 ASCII 名上传附件，本脚本需用该名字拼下载 URL，否则更新下载 404。

失败行为：找不到 .app.tar.gz / 对应 .sig / 数量不唯一时，非零退出并打印
目录内容，让 CI 直接失败，而不是发布一个坏端点。
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

REPO = "ZhiJiu-An/cizha-vocab"
# macOS updater 产物只覆盖 arm64（与 desktop_build.yml 的 macOS runner 一致）
PLATFORM_KEY = "darwin-aarch64"


def find_artifacts(dist_dir: Path) -> tuple[Path, Path]:
    """在产物目录定位唯一的 .app.tar.gz 与同名 .sig。"""
    archives = sorted(dist_dir.glob("*.app.tar.gz"))
    if not archives:
        die(dist_dir, f"产物目录中没有 *.app.tar.gz：{dist_dir}")
    if len(archives) > 1:
        die(dist_dir, f"找到多个 *.app.tar.gz，无法确定更新包：{[p.name for p in archives]}")

    archive = archives[0]
    sig = archive.with_suffix(archive.suffix + ".sig")  # xxx.app.tar.gz.sig
    if not sig.is_file():
        die(dist_dir, f"缺少签名文件：{sig}")
    return archive, sig


def die(dist_dir: Path, message: str) -> None:
    print(f"❌ {message}")
    listing = sorted(p.name for p in dist_dir.iterdir()) if dist_dir.is_dir() else []
    if listing:
        print(f"   目录内容：{listing}")
    sys.exit(1)


def main() -> None:
    if len(sys.argv) not in (4, 5):
        print(__doc__)
        sys.exit(2)
    dist_dir, tag, out_path = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    if not dist_dir.is_dir():
        die(dist_dir, f"产物目录不存在：{dist_dir}")

    archive, sig = find_artifacts(dist_dir)
    version = tag.removeprefix("v")
    # Release 附件名：默认取本地产物名；GitHub 会剥中文时由 CI 传 ASCII 名覆盖
    url_name = sys.argv[4] if len(sys.argv) == 5 else archive.name
    encoded = quote(url_name)
    url = f"https://github.com/{REPO}/releases/download/{tag}/{encoded}"

    payload = {
        "version": version,
        "notes": f"词札 {version} 发布，详见 GitHub Release 页面。",
        "pub_date": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "platforms": {
            PLATFORM_KEY: {"signature": sig.read_text().strip(), "url": url}
        },
    }

    # 输出目录可能尚不存在（CI 中本步骤先于产物目录创建执行）
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"✅ latest.json 就绪：{out_path}")
    print(f"   版本：{version}")
    print(f"   更新包：{archive.name}")
    print(f"   URL：{url}")


if __name__ == "__main__":
    main()