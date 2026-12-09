#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 GitHub Actions 编好的产物取回 dist/。

本机是 Windows，编不了 Linux 的 .so 和 macOS 的 .dylib；CI 的 linux /
macos 两个 job 会编全量并各传一个 artifact。这个脚本把它们下载下来解压到
dist/<platform>/，之后交给 tools/make_dist.py 重算清单与校验和。

用法:
    python tools/fetch_ci.py --dry-run          # 只看最近的 run 和产物
    python tools/fetch_ci.py                    # 取最近一次成功的 run
    python tools/fetch_ci.py --run 123456789    # 指定 run id
    python tools/fetch_ci.py --only linux-x64   # 只取一个平台

token 来源与环境变量同 git_push_api.py：GITHUB_TOKEN / GH_TOKEN，或
git credential fill。artifact 下载会 302 到对象存储，那一步必须去掉
Authorization 头——S3 的预签名 URL 再带一个 Authorization 会 400。
"""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

API = "https://api.github.com"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
PLATFORMS = {"linux-x64", "macos-arm64"}


def token():
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(key):
            return os.environ[key]
    try:
        out = subprocess.run(
            ["git", "credential", "fill"], cwd=ROOT, capture_output=True,
            text=True, input="protocol=https\nhost=github.com\n\n").stdout
        for line in out.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1]
    except OSError:
        pass
    return ""


def repo_slug():
    out = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT,
                         capture_output=True, text=True).stdout.strip()
    slug = out.rsplit("github.com", 1)[-1].strip(":/").removesuffix(".git")
    return slug.split("/", 1)[0], slug.split("/", 1)[1]


def call(tok, path, raw=False):
    req = urllib.request.Request(
        API + path,
        headers={"Authorization": f"Bearer {tok}",
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "gegl-color-ops-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read()
        return body if raw else json.loads(body or b"{}")


def latest_run(tok, owner, repo, want):
    # 必须钉住 build.yml：仓库里还有 pages-build-deployment，它的 run 也标
    # success，但只有 github-pages 一个 artifact，抓错了会报「没有产物」。
    data = call(tok, f"/repos/{owner}/{repo}/actions/workflows/build.yml/runs"
                     "?per_page=20&branch=main")
    for run in data.get("workflow_runs", []):
        if run.get("status") != "completed":
            continue
        if run.get("conclusion") != "success":
            print("· 跳过 %s（%s）" % (run["id"], run.get("conclusion")))
            continue
        return run
    raise SystemExit("✗ 没有成功的 run；去 Actions 页面看看是不是还在跑或挂了")


def download_artifact(tok, url, dest_zip):
    """下载 artifact：先拿 302 的 Location，再不带 auth 取。"""
    req = urllib.request.Request(
        url, headers={"Authorization": f"Bearer {tok}",
                      "Accept": "application/vnd.github+json",
                      "User-Agent": "gegl-color-ops-fetch"})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    try:
        opener.open(req, timeout=120)
        raise SystemExit("✗ artifact 下载没有重定向，接口行为变了")
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            raise SystemExit("✗ artifact %s -> %s %s" % (url, e.code, e.read()[:200]))
        loc = e.headers["Location"]
    with urllib.request.urlopen(loc, timeout=600) as r:
        data = r.read()
    with open(dest_zip, "wb") as f:
        f.write(data)
    return len(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="", help="指定 run id")
    ap.add_argument("--only", default="", help="只取某个平台")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    tok = token()
    if not tok:
        raise SystemExit("✗ 找不到 token（GITHUB_TOKEN / GH_TOKEN / git credential）")
    owner, repo = repo_slug()

    run = (call(tok, f"/repos/{owner}/{repo}/actions/runs/{args.run}")
           if args.run else latest_run(tok, owner, repo, None))
    print("· run %s  %s  %s" % (run["id"], run["head_sha"][:8],
                                run.get("created_at", "")))

    arts = call(tok, f"/repos/{owner}/{repo}/actions/runs/{run['id']}/artifacts")
    picked = [a for a in arts.get("artifacts", []) if a["name"] in PLATFORMS
              and not a.get("expired")]
    if args.only:
        picked = [a for a in picked if a["name"] == args.only]
    if not picked:
        raise SystemExit("✗ 这个 run 里没有 %s 产物" % (args.only or "linux/macos"))
    for a in picked:
        print("  %-12s %8.1f KB  %s" % (a["name"], a["size_in_bytes"] / 1024,
                                        a["archive_download_url"]))

    if args.dry_run:
        print("· dry-run，不下载")
        return

    os.makedirs(DIST, exist_ok=True)
    for a in picked:
        plat = a["name"]
        tmp = os.path.join(DIST, "_%s.zip" % plat)
        size = download_artifact(tok, a["archive_download_url"], tmp)
        out = os.path.join(DIST, plat)
        os.makedirs(out, exist_ok=True)
        n = 0
        with zipfile.ZipFile(tmp) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = os.path.basename(info.filename)
                if not name or name.startswith("."):
                    continue
                with open(os.path.join(out, name), "wb") as f:
                    f.write(z.read(info))
                n += 1
        os.remove(tmp)
        print("· %s：%d 个模块 -> dist/%s（%.1f KB 下载）"
              % (plat, n, plat, size / 1024))


if __name__ == "__main__":
    main()
