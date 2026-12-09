#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""用 GitHub Git Data API 推送，绕过 github.com:443 不可达。

背景：本机到 github.com 的 HTTPS（直连、换 IP、走系统代理）全部超时，git push
永远卡在 "schannel: server closed abruptly"，但 api.github.com 一直可通，且
credential manager 里存着带 repo/workflow 权限的 token。

做法：本地 commit 照常做，然后把这个提交链的对象逐个传给 REST API
    POST /git/blobs     （按需，同样的 sha 直接复用远端的）
    POST /git/trees     （自下而上重建，内容未变的子树直接复用远端 sha）
    POST /git/commits   （parent 接上远端 head）
    PATCH /git/refs/heads/main
重建出来的 commit sha 通常与本地完全一致（tree、parent、author、committer 都对
得上），不一致也不影响内容。

用法:
    python tools/git_push_api.py --dry-run     # 只打印将要做什么
    python tools/git_push_api.py               # 真推
    python tools/git_push_api.py --branch main --remote origin

token 来源（按顺序）: 环境变量 GITHUB_TOKEN / GH_TOKEN，或 git credential fill。
"""
from __future__ import annotations

import argparse
import base64
import datetime
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"


def git(*args: str, binary: bool = False):
    out = subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE)
    return out.stdout if binary else out.stdout.decode("utf-8").strip()


def token_from_credential() -> str:
    p = subprocess.run(
        ["git", "credential", "fill"],
        input="protocol=https\nhost=github.com\n\n",
        text=True, stdout=subprocess.PIPE, check=True,
    )
    m = re.search(r"^password=(.+)$", p.stdout, re.M)
    if not m:
        raise SystemExit("✗ git credential 里没有 host=github.com 的密码/token")
    return m.group(1).strip()


def repo_from_remote(remote: str) -> tuple[str, str]:
    url = git("remote", "get-url", remote)
    m = re.search(r"github\.com[:/]([^/]+)/(.+?)(?:\.git)?$", url)
    if not m:
        raise SystemExit(f"✗ 无法从 {url} 解析 owner/repo")
    return m.group(1), m.group(2)


class Api:
    def __init__(self, token: str, dry_run: bool):
        self.token = token
        self.dry_run = dry_run
        self.blob_cache: dict[str, str] = {}
        # 本地 tree sha -> 远端 tree sha。同一份内容重建出的远端 sha 唯一，所以可以
        # 跨 commit 复用：12 个提交里没动过的目录不必每轮再 POST 一遍。
        self.tree_cache: dict[str, str] = {}
        # 远端 tree sha -> {path: entry}，省掉重复 GET
        self.remote_trees: dict[str, dict] = {}
        # 远端已有的 blob sha（内容寻址，只增不减），第一次拉全树后一直有效
        self.remote_blobs: set[str] = set()
        self.uploaded = 0
        self.quiet = False

    def call(self, method: str, path: str, payload=None, timeout: int = 90):
        body = None if payload is None else json.dumps(payload).encode()
        req = urllib.request.Request(
            API + path, data=body, method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "gegl-color-ops-push",
            },
        )
        # 走本地代理时偶发 502/429，重试几次比整个流程重跑便宜
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:600]
                # 403 多半不是权限问题，而是并发过高触发的二级限流（secondary
                # rate limit / abuse）。配额还够时它会随并发量出现，退避 60s
                # 再试就能过；真正的权限错误 body 里没有这两个词，直接报错。
                secondary = e.code == 403 and (
                    "secondary rate limit" in detail or "abuse" in detail.lower())
                if (e.code in (429, 500, 502, 503, 504) or secondary) and attempt < 4:
                    wait = 60 * (attempt + 1) if secondary else 1 + 2 * attempt
                    print(f"    ! {e.code} 退避 {wait}s 后重试（{detail[:60].strip()}）")
                    time.sleep(wait)
                    continue
                raise SystemExit(f"✗ {method} {path} -> {e.code}\n{detail}")
            except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                # RemoteDisconnected 是 ConnectionResetError（OSError），既不是
                # URLError 也不是 TimeoutError，早先漏掉它，一个 4.6 MB 的 zip
                # 传到一半被掐就整轮 11 分钟白跑。POST blob 重传是幂等的
                # （内容寻址，同 sha 还是同一个对象），放心重试。
                if attempt < 4:
                    wait = 2 + 3 * attempt
                    print(f"    ! 连接中断（{type(e).__name__}）退避 {wait}s 后重试")
                    time.sleep(wait)
                    continue
                raise SystemExit(f"✗ {method} {path} -> {type(e).__name__}: {e}")


def ls_tree_local(sha: str):
    """git ls-tree -z -> [(path, mode, type, sha)]，路径按原始字节解码。"""
    raw = git("ls-tree", "-z", sha, binary=True)
    entries = []
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, typ, obj = meta.decode().split()
        entries.append((path.decode("utf-8", "surrogateescape"), mode, typ, obj))
    return entries


def prefetch_blobs(api: Api, local_tree: str, base_tree: str | None, jobs: int) -> None:
    """把本地 tree 里远端还没有的 blob 一次性并发传完。

    逐个串行上传时每个请求都要一次往返，18MB / 18KB 的文件量能跑二十分钟，
    先并发铺开再让 build_tree 命中缓存。
    """
    want = {obj for _, _, typ, obj in ls_tree_local_recursive(local_tree) if typ == "blob"}
    # 远端 blob 只增不减，第一次拉全树之后就一直在 api.remote_blobs 里；
    # 每轮再 GET 一次整棵 1000+ 条的递归树纯属浪费。
    if base_tree and not api.remote_blobs:
        try:
            data = api.call("GET", f"/repos/{api.owner}/{api.repo}/git/trees/{base_tree}?recursive=1")
            if not data.get("truncated"):
                api.remote_blobs |= {e["sha"] for e in data.get("tree", [])
                                     if e.get("type") == "blob"}
        except SystemExit:
            pass
    have = api.remote_blobs
    todo = [s for s in want if s not in have and s not in api.blob_cache]
    if not todo:
        return
    print(f"    预取 {len(todo)} 个 blob（{jobs} 路并发）")
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futs = {pool.submit(upload_blob, api, s): s for s in todo}
        for f in as_completed(futs):
            f.result()


def ls_tree_local_recursive(sha: str):
    raw = git("ls-tree", "-r", "-z", sha, binary=True)
    entries = []
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, path = rec.split(b"\t", 1)
        mode, typ, obj = meta.decode().split()
        entries.append((path.decode("utf-8", "surrogateescape"), mode, typ, obj))
    return entries


def remote_tree(api: Api, sha: str) -> dict[str, dict]:
    """读远端 tree 的直接子项。

    GitHub 有个怪癖：部分刚创建的 tree 用非递归 GET 会 404，同一个 sha 加
    ?recursive=1 却正常返回。所以 404 时退回递归读取，再筛掉带 `/` 的深层条目。
    """
    path = f"/repos/{api.owner}/{api.repo}/git/trees/{sha}"
    if sha in api.remote_trees:
        return api.remote_trees[sha]
    try:
        data = api.call("GET", path)
    except SystemExit as e:
        if "-> 404" not in str(e):
            raise
        data = api.call("GET", path + "?recursive=1")
        got = {e["path"]: e for e in data.get("tree", []) if "/" not in e["path"]}
        api.remote_trees[sha] = got
        return got
    if data.get("truncated"):
        raise SystemExit(f"✗ 远端 tree {sha} 被截断，脚本暂不支持这么大的目录")
    got = {e["path"]: e for e in data.get("tree", [])}
    api.remote_trees[sha] = got
    return got


def upload_blob(api: Api, sha: str, force: bool = False) -> str:
    if sha in api.blob_cache and not force:
        return api.blob_cache[sha]
    content = git("cat-file", "blob", sha, binary=True)
    if api.dry_run:
        api.uploaded += len(content)
        print(f"    blob {sha[:8]} {len(content):>9,} B (dry-run)")
        api.blob_cache[sha] = sha
        return sha
    data = api.call("POST", f"/repos/{api.owner}/{api.repo}/git/blobs",
                    {"content": base64.b64encode(content).decode(), "encoding": "base64"},
                    # base64 后体积 ×1.34，几 MB 的包在慢链路上 90 s 不够
                    timeout=300)
    api.blob_cache[sha] = data["sha"]
    api.remote_blobs.add(data["sha"])
    api.uploaded += len(content)
    if not api.quiet:
        print(f"    blob {sha[:8]} {len(content):>9,} B -> {data['sha'][:8]}")
    return data["sha"]


def build_tree(api: Api, local_sha: str, base_sha: str | None, label: str) -> str:
    """把本地 tree 同步成远端 tree，返回远端可用的 sha。

    走 base_tree 增量：只 POST 变过的条目，一层没变就直接沿用 base 的 sha。
    两条硬约束：
    - 「本地 sha 当远端结果」会造出引用不存在对象的悬空 tree（commit 建得出来、
      GET 却 404），所以新建的 tree 一定真 POST，只有「与 base 完全一致」才复用。
    - base_tree 模式下删除必须显式写 sha=None，否则旧条目会被继承下来。
    """
    if local_sha in api.tree_cache:
        return api.tree_cache[local_sha]

    local = ls_tree_local(local_sha)
    base = remote_tree(api, base_sha) if base_sha else {}
    local_paths = {e[0] for e in local}

    changed = []
    pending = {}          # path -> 本地 blob sha，建树失败时用来重传
    for path, mode, typ, obj in local:
        b = base.get(path)
        if typ == "tree":
            new = build_tree(api, obj, b["sha"] if b and b["type"] == "tree" else None,
                             f"{label}/{path}")
            if not b or b["type"] != "tree" or new != b["sha"]:
                changed.append({"path": path, "mode": mode, "type": typ, "sha": new})
            continue
        if b and b["type"] == "blob" and b["sha"] == obj and b["mode"] == mode:
            continue
        pending[path] = obj
        changed.append({"path": path, "mode": mode, "type": typ,
                        "sha": upload_blob(api, obj)})

    for path, b in base.items():
        if path not in local_paths:
            changed.append({"path": path, "mode": b["mode"], "type": b["type"], "sha": None})

    if not changed and base_sha:
        api.tree_cache[local_sha] = base_sha
        return base_sha

    if api.dry_run:
        print(f"    tree {label or '<root>'}: {len(changed)}/{len(local)} 项变更 -> (dry-run)")
        return "0" * 40

    payload = {"tree": changed}
    if base_sha:
        payload["base_tree"] = base_sha
    # 两类 422，都是 GitHub 侧的「刚写进去还读不到」，整轮白跑太亏，自己重试：
    #   「tree.sha X is not a valid blob」——预取那轮并发上传报告成功、远端却
    #   查不到（40 个里丢 1 个）。按报错里的 sha 反查本地对象、重传再试。
    #   「tree.sha X is not a valid tree」——子树的 POST 刚返回 sha，父树立刻
    #   引用它却说这棵树不存在。等几秒再试。
    data = None
    for attempt in range(6):
        try:
            data = api.call("POST", f"/repos/{api.owner}/{api.repo}/git/trees",
                            payload)
            break
        except SystemExit as exc:
            msg = str(exc)
            m = re.search(r"tree\.sha ([0-9a-f]{40}) is not a valid blob", msg)
            local_obj = m.group(1) if m else None
            if local_obj in pending.values():
                print(f"    ! {label or '<root>'}: blob {local_obj[:8]} 远端没有，"
                      f"重传后重试")
                upload_blob(api, local_obj, force=True)
                continue
            if "is not a valid tree" in msg and attempt < 5:
                wait = 2 + 2 * attempt
                print(f"    ! {label or '<root>'}: 子树还读不到，{wait}s 后重试")
                time.sleep(wait)
                continue
            raise
    if data is None:
        raise SystemExit("✗ 建树反复失败")
    print(f"    tree {label or '<root>'}: {len(changed)}/{len(local)} 项 -> {data['sha'][:8]}")
    api.tree_cache[local_sha] = data["sha"]
    return data["sha"]


def commit_meta(rev: str):
    raw = git("show", "-s", "--format=%an%x00%ae%x00%aI%x00%cn%x00%ce%x00%cI%x00%B", rev)
    an, ae, ad, cn, ce, cd, msg = raw.split("\0", 6)
    return {
        # GitHub 会把 message 末尾的换行去掉再存，所以这里也去掉：虽然本地 commit
        # 的 sha 因此和远端不同，但内容逐字节一致，重建时用同一规则才能对上。
        "message": msg.rstrip("\n"),
        "author": {"name": an, "email": ae, "date": ad},
        "committer": {"name": cn, "email": ce, "date": cd},
    }


def render_commit(c: dict, offset_minutes: int) -> bytes:
    """按远端 commit 的 JSON 描述还原成 git commit 对象。"""
    def stamp(txt: str) -> tuple[int, str]:
        dt = datetime.datetime.strptime(txt, "%Y-%m-%dT%H:%M:%SZ")
        dt = dt.replace(tzinfo=datetime.timezone.utc)
        sign = "+" if offset_minutes >= 0 else "-"
        tz = f"{sign}{abs(offset_minutes)//60:02d}{abs(offset_minutes) % 60:02d}"
        return int(dt.timestamp()), tz

    a_ts, a_tz = stamp(c["author"]["date"])
    c_ts, c_tz = stamp(c["committer"]["date"])
    body = f"tree {c['tree']['sha']}\n"
    body += "".join(f"parent {p['sha']}\n" for p in c["parents"])
    body += f"author {c['author']['name']} <{c['author']['email']}> {a_ts} {a_tz}\n"
    body += f"committer {c['committer']['name']} <{c['committer']['email']}> {c_ts} {c_tz}\n\n"
    body += c["message"]
    return body.encode()


def adopt_remote(api: Api, new_head: str, branch: str, remote: str) -> None:
    """把远端新建的 commit 对象搬回本地，替代 fetch。

    github.com:443 不通时没法 fetch，本地这条链的 sha 又因为 message 尾换行
    （GitHub 会去掉）必然和远端不同。这里用 API 的 JSON 还原 commit 文本、
    hash-object -w 写进对象库，再把 refs 对上，本地就不会显示分叉。
    """
    chain, cur = [], new_head
    while True:
        try:
            git("cat-file", "-e", cur)
            break
        except subprocess.CalledProcessError:
            pass
        c = api.call("GET", f"/repos/{api.owner}/{api.repo}/git/commits/{cur}")
        chain.append(c)
        if not c["parents"]:
            break
        cur = c["parents"][0]["sha"]
        if len(chain) > 200:
            raise SystemExit("✗ 回溯 commit 链超过 200 个，放弃")

    for c in reversed(chain):
        for off in (480, 0, 330, -480, 60, -300, 540, -540):
            obj = render_commit(c, off)
            sha = subprocess.run(["git", "hash-object", "-t", "commit", "-w", "--stdin"],
                                 input=obj, stdout=subprocess.PIPE, check=True
                                 ).stdout.decode().strip()
            if sha == c["sha"]:
                break
        else:
            print(f"  ! {c['sha'][:8]} 无法还原（时区未知），只更新 remote ref")

    git("update-ref", f"refs/remotes/{remote}/{branch}", new_head)
    # 只有内容完全一致才动本地分支，避免把用户的工作树带偏
    if git("rev-parse", "HEAD^{tree}") == api.call(
            "GET", f"/repos/{api.owner}/{api.repo}/git/commits/{new_head}")["tree"]["sha"]:
        git("update-ref", f"refs/heads/{branch}", new_head)
        print(f"· 本地 {branch} 已对齐 {new_head[:8]}（内容相同，仅 sha 不同）")
    else:
        print(f"· 本地工作区与远端不一致，未移动本地分支；origin/{branch} 已指向 {new_head[:8]}")


def create_commit(api: Api, payload: dict) -> dict:
    """建 commit，遇到「Tree SHA does not exist」就退避重试。

    刚 POST 出来的 tree 不保证立刻可读——12-08 连着撞了两次：树的 POST 返回
    了 sha，紧接着建 commit 却 422 说这棵树不存在。等一两秒再试就好，属于
    GitHub 侧的读后写延迟，不是我们发错了东西。
    """
    for attempt in range(6):
        try:
            return api.call("POST", f"/repos/{api.owner}/{api.repo}/git/commits",
                            payload)
        except SystemExit as exc:
            if "Tree SHA does not exist" not in str(exc) or attempt == 5:
                raise
            wait = 2 + 3 * attempt
            print(f"    ! 新树还读不到，{wait}s 后重试建 commit")
            time.sleep(wait)
    raise SystemExit("✗ 建 commit 反复失败")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--branch", default="main")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--jobs", type=int, default=3,
                    help="并发上传 blob 的线程数（12 路会触发二级限流；"
                         "4 路以上遇到大文件容易 RemoteDisconnected，3 路稳）")
    ap.add_argument("--max", type=int, default=0, help="只推前 N 个提交（分批验证用）")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or token_from_credential()
    owner, repo = repo_from_remote(args.remote)

    api = Api(token, args.dry_run)
    api.owner, api.repo = owner, repo

    ref = api.call("GET", f"/repos/{owner}/{repo}/git/ref/heads/{args.branch}")
    remote_sha = ref["object"]["sha"]
    print(f"· 远端 {owner}/{repo} {args.branch} = {remote_sha[:8]}")

    try:
        git("merge-base", "--is-ancestor", remote_sha, "HEAD")
    except subprocess.CalledProcessError:
        raise SystemExit("✗ 远端有本地没有的提交，先 fetch/rebase；本脚本只做快进推送")

    revs = git("rev-list", "--reverse", f"{remote_sha}..HEAD").split()
    if not revs:
        print("· 没有需要推送的提交")
        return
    if args.max:
        revs = revs[:args.max]
    print(f"· 待推 {len(revs)} 个提交")

    parent = remote_sha
    # 每个 commit 的 base tree：第一个用远端 head 的 tree，之后用刚建出来的远端 tree
    # （重建后的 tree sha 与本地不一定相同，不能拿本地 sha 去 API 查）
    parent_tree = git("rev-parse", f"{remote_sha}^{{tree}}")
    for i, rev in enumerate(revs, 1):
        local_tree = git("rev-parse", f"{rev}^{{tree}}")
        print(f"  [{i}/{len(revs)}] {git('log', '-1', '--format=%h %s', rev)}")
        api.quiet = True
        prefetch_blobs(api, local_tree, parent_tree if not api.dry_run else None, args.jobs)
        api.quiet = False
        new_tree = build_tree(api, local_tree, parent_tree, "")
        # dry-run 没有真建出远端树，下一轮不能拿本地 sha 当 base 去远端查——
        # 那个对象远端不存在，GET 会 422（真推时 new_tree 是远端 sha，没这个问题）
        parent_tree = None if api.dry_run else new_tree
        meta = commit_meta(rev)
        if api.dry_run:
            print(f"    commit -> (dry-run) parent {parent[:8]}")
            parent = rev
            continue
        data = create_commit(api, {"message": meta["message"], "tree": new_tree,
                                   "parents": [parent], "author": meta["author"],
                                   "committer": meta["committer"]})
        parent = data["sha"]
        print(f"    commit -> {parent[:8]}")

    if api.dry_run:
        print(f"· dry-run 结束，将上传约 {api.uploaded/1048576:.1f} MB blob")
        return

    api.call("PATCH", f"/repos/{owner}/{repo}/git/refs/heads/{args.branch}",
             {"sha": parent, "force": False})
    print(f"✓ 已更新 {args.branch} -> {parent[:8]}（上传 {api.uploaded/1048576:.1f} MB）")

    adopt_remote(api, parent, args.branch, args.remote)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
