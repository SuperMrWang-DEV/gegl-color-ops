#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""===========================================================================
 SuperMrWang · 主体拆分（Select Subject）的纯数学 —— 插件与回归脚本共用
 ---------------------------------------------------------------------------
 干什么   AI 抠图（RMBG / BiRefNet）给的是一张**整幅**的软 alpha：画面里有
          三个人，它也只给一张「三个人都是主体」的蒙版。PS 的「选择主体」
          同样只到这一步。要拆成「每个人一层」，中间还差一道**实例分割**。
          这里用最省事、也最经得起解释的办法：连通域。
            alpha → 二值 → （可选）腐蚀断开细连接 → 连通域标记
                  → 按面积过滤 / 排序 / 截断 → 软边归属（最近邻生长）
          每个连通域就是一张软蒙版（值直接取原 alpha，发丝的半透明还在）。

 为什么不用 SAM2 自动分割   本机 ComfyUI-RMBG 的 SAM2Segment 会把所有检测框
          的蒙版 `np.maximum` 合成一张（源码里写死的），拿不到实例；要逐实例
          就得按框跑 N 次，一次 2~4 秒还得先有框。连通域在「人站得开」的
          合影、商品多件、多只宠物这些最常见场景里是免费的，而且行为可预测：
          粘连就是粘连，不会莫名其妙少一个人。

 为什么用纯 Python   GIMP 内嵌的 Python 不保证有 numpy（本机是手动装的），
          CI 上也不一定有。1 Mpx 的蒙版跑完标记 + 生长在 3 秒上下，而 AI 那一步
          本来就要 4~6 秒，不差这一点。所有函数都能在没有 GIMP 的环境里测。

 术语      core    腐蚀后的二值区域，只用来**认**有几个主体、边界在哪；
           mask    最终软蒙版，值 = 原 alpha（所以边缘是 AI 给的软边）。
 license   GPL-3.0-or-later，见工程根目录 LICENSE
 ==========================================================================="""

from array import array
from collections import deque


def area_px(percent, width, height):
    """面积百分比 → 像素数（至少 1）。下拉里写的是百分比，算的时候要像素。"""
    w, h = max(1, int(width)), max(1, int(height))
    pct = max(0.0, float(percent))
    return max(1, int(round(w * h * pct / 100.0)))


def threshold_bytes(alpha, threshold=128):
    """alpha → 0/1 二值（bytes）。用 translate 一次过，Python 循环太慢。"""
    t = max(0, min(255, int(threshold)))
    table = bytes(0 if v < t else 1 for v in range(256))
    return bytes(alpha).translate(table)


def _min_filter_1d(vals, n, r):
    """一维最小值滤波，窗口 [i-r, i+r]，单调队列 O(n)。

    拆成「前向窗口 [i-r, i]」+「反向窗口 [i, i+r]」再取小，比直接开一个
    2r+1 的窗口好写，也不会因为 r 变大而变慢。
    """
    fwd = bytearray(n)
    dq = deque()
    for i in range(n):
        vi = vals[i]
        while dq and vals[dq[-1]] >= vi:
            dq.pop()
        dq.append(i)
        if dq[0] < i - r:
            dq.popleft()
        fwd[i] = vals[dq[0]]

    out = bytearray(n)
    dq.clear()
    for i in range(n - 1, -1, -1):
        vi = vals[i]
        while dq and vals[dq[-1]] >= vi:
            dq.pop()
        dq.append(i)
        if dq[0] > i + r:
            dq.popleft()
        back = vals[dq[0]]
        out[i] = fwd[i] if fwd[i] < back else back
    return out


def erode(binary, width, height, radius=1):
    """二值腐蚀（方形结构元，等于 8 邻域腐蚀）。radius<=0 原样返回。

    两趟可分离滤波：先横后竖。方形核比圆形核「多啃掉」四个角一点，但在这里
    只有好处——粘连处往往是斜着的一条细带，方形核更容易把它咬断。
    """
    w, h = int(width), int(height)
    r = int(radius)
    if r <= 0 or w <= 0 or h <= 0:
        return bytes(binary)
    src = bytes(binary)

    mid = bytearray(w * h)
    for y in range(h):
        base = y * w
        mid[base:base + w] = _min_filter_1d(src[base:base + w], w, r)

    out = bytearray(w * h)
    col = bytearray(h)
    for x in range(w):
        for y in range(h):
            col[y] = mid[y * w + x]
        m = _min_filter_1d(col, h, r)
        for y in range(h):
            out[y * w + x] = m[y]
    return bytes(out)


def label_components(binary, width, height, connectivity=8):
    """二值 → (labels, comps)。

    labels 是 array('i')，0 = 背景，1..K = 第 K 个连通域（按扫描顺序编号）。
    comps 是 [{"label", "area", "box"}]，box 是 (x0, y0, x1, y1) 闭区间。

    用显式栈而不是递归：一张 4 K 的蒙版上，递归深度能到几十万，Python 的
    递归上限撑不住（改上限也只是把崩溃换成爆栈）。
    """
    w, h = int(width), int(height)
    n = w * h
    labels = array('i', bytes(4 * n))
    comps = []
    if n <= 0:
        return labels, comps

    conn8 = int(connectivity) >= 8
    cur = 0
    for start in range(n):
        if not binary[start] or labels[start]:
            continue
        cur += 1
        labels[start] = cur
        stack = [start]
        area = 0
        x0 = x1 = start % w
        y0 = y1 = start // w
        while stack:
            p = stack.pop()
            area += 1
            y, x = divmod(p, w)
            if x < x0:
                x0 = x
            elif x > x1:
                x1 = x
            if y < y0:
                y0 = y
            elif y > y1:
                y1 = y

            if x > 0:
                q = p - 1
                if binary[q] and not labels[q]:
                    labels[q] = cur
                    stack.append(q)
            if x + 1 < w:
                q = p + 1
                if binary[q] and not labels[q]:
                    labels[q] = cur
                    stack.append(q)
            if y > 0:
                q = p - w
                if binary[q] and not labels[q]:
                    labels[q] = cur
                    stack.append(q)
                if conn8:
                    if x > 0:
                        q = p - w - 1
                        if binary[q] and not labels[q]:
                            labels[q] = cur
                            stack.append(q)
                    if x + 1 < w:
                        q = p - w + 1
                        if binary[q] and not labels[q]:
                            labels[q] = cur
                            stack.append(q)
            if y + 1 < h:
                q = p + w
                if binary[q] and not labels[q]:
                    labels[q] = cur
                    stack.append(q)
                if conn8:
                    if x > 0:
                        q = p + w - 1
                        if binary[q] and not labels[q]:
                            labels[q] = cur
                            stack.append(q)
                    if x + 1 < w:
                        q = p + w + 1
                        if binary[q] and not labels[q]:
                            labels[q] = cur
                            stack.append(q)
        comps.append({"label": cur, "area": area, "box": (x0, y0, x1, y1)})
    return labels, comps


def _grow_labels(alpha, w, h, labels, keep, threshold):
    """把 core 的标号「长」进整片 alpha>0 的软边里，同时产出每主体的软蒙版。

    多源 BFS：每个 core 像素是源，按步数向 alpha>0 的区域扩散，谁先到归谁。
    这样发丝、半透明边缘不会丢（它们 alpha>0 但低于二值阈值），而且两张
    蒙版不会重叠——一个像素只有一个标号。

    粘连的两个主体在这里会从中间的「脖子」处对半分：这是没有实例模型时
    能做到的最合理猜测，也正好让两层的边缘在视觉上接得上。
    """
    n = w * h
    order = {lab: i for i, lab in enumerate(keep)}
    masks = [bytearray(n) for _ in keep]
    lit = [0] * len(keep)

    dist = array('i', bytes(4 * n))
    queue = []
    for p in range(n):
        lab = labels[p]
        i = order.get(lab)
        if i is None:
            continue
        a = alpha[p]
        if a >= threshold:
            dist[p] = lab
            masks[i][p] = a
            lit[i] += 1
            queue.append(p)

    head = 0
    conn = len(keep)
    while head < len(queue):
        p = queue[head]
        head += 1
        lab = dist[p]
        i = order[lab]
        buf = masks[i]
        y, x = divmod(p, w)

        if x > 0:
            q = p - 1
            if alpha[q] and not dist[q]:
                dist[q] = lab
                buf[q] = alpha[q]
                if alpha[q] >= threshold:
                    lit[i] += 1
                queue.append(q)
        if x + 1 < w:
            q = p + 1
            if alpha[q] and not dist[q]:
                dist[q] = lab
                buf[q] = alpha[q]
                if alpha[q] >= threshold:
                    lit[i] += 1
                queue.append(q)
        if y > 0:
            q = p - w
            if alpha[q] and not dist[q]:
                dist[q] = lab
                buf[q] = alpha[q]
                if alpha[q] >= threshold:
                    lit[i] += 1
                queue.append(q)
            if x > 0:
                q = p - w - 1
                if alpha[q] and not dist[q]:
                    dist[q] = lab
                    buf[q] = alpha[q]
                    if alpha[q] >= threshold:
                        lit[i] += 1
                    queue.append(q)
            if x + 1 < w:
                q = p - w + 1
                if alpha[q] and not dist[q]:
                    dist[q] = lab
                    buf[q] = alpha[q]
                    if alpha[q] >= threshold:
                        lit[i] += 1
                    queue.append(q)
        if y + 1 < h:
            q = p + w
            if alpha[q] and not dist[q]:
                dist[q] = lab
                buf[q] = alpha[q]
                if alpha[q] >= threshold:
                    lit[i] += 1
                queue.append(q)
            if x > 0:
                q = p + w - 1
                if alpha[q] and not dist[q]:
                    dist[q] = lab
                    buf[q] = alpha[q]
                    if alpha[q] >= threshold:
                        lit[i] += 1
                    queue.append(q)
            if x + 1 < w:
                q = p + w + 1
                if alpha[q] and not dist[q]:
                    dist[q] = lab
                    buf[q] = alpha[q]
                    if alpha[q] >= threshold:
                        lit[i] += 1
                    queue.append(q)

    return masks, lit, conn


def split_subjects(alpha, width, height, threshold=128, gap=0, min_area=0,
                   max_subjects=8, connectivity=8):
    """整幅软 alpha → 每主体一张软蒙版。

    参数：
      threshold    二值阈值（0..255）。128 = 一半不透明度，和 PS 的默认一致。
      gap          先腐蚀多少像素再找连通域，用来断开「手拉手」「货架挨着」
                   这类细连接。0 = 不腐蚀。腐蚀过头（把主体啃没了）会自动
                   退回未腐蚀的结果。
      min_area     小于这个像素数的连通域丢掉（噪点、反光、路人甲）。
      max_subjects 最多留几个，按面积从大到小。
      connectivity 4 或 8。

    返回 [{"mask": bytes, "area": int, "share": float, "box": (x0,y0,x1,y1)}]，
    按面积从大到小。一张主体都没有时返回 []。

    area 只数 alpha>=threshold 的像素；share 是它占全部主体的比例（用来命名
    「Subject 1 (38%)」，也是用户判断拆得对不对的第一眼依据）。
    """
    w, h = max(1, int(width)), max(1, int(height))
    if len(alpha) != w * h:
        raise ValueError("mask size mismatch: %d != %d×%d"
                         % (len(alpha), w, h))

    binary = threshold_bytes(alpha, threshold)
    if not any(binary):
        return []

    core = erode(binary, w, h, gap) if int(gap) > 0 else binary
    if not any(core):                      # 腐蚀把主体啃没了：退回原二值
        core = binary

    labels, comps = label_components(core, w, h, connectivity)
    min_area = max(0, int(min_area))
    kept = [c for c in comps if c["area"] >= min_area]
    if not kept:
        # 面积闸把所有连通域都滤掉了：留最大的那一个，而不是把噪点全放出来
        kept = [max(comps, key=lambda c: c["area"])]
    kept.sort(key=lambda c: (-c["area"], c["label"]))
    kept = kept[:max(1, int(max_subjects))]

    keep = [c["label"] for c in kept]
    masks, lit, _ = _grow_labels(alpha, w, h, labels, keep, int(threshold))
    total = sum(lit) or 1

    out = []
    for i, comp in enumerate(kept):
        out.append({"mask": bytes(masks[i]),
                    "area": lit[i],
                    "share": lit[i] / float(total),
                    "box": comp["box"]})
    return out


def from_selection(alpha, width, height, selection, threshold=128, margin=0.0):
    """选区指认的单主体：取「选区外接矩形」里的 alpha，不猜边界。

    为什么需要它：两人轮廓在画面上**重叠**时（一个人站在另一个人身后偏一点），
    alpha 会连成一整块，靠腐蚀或分水岭都只能猜一条缝出来——猜错就把一个人的
    手臂切给另一个人。这时唯一可靠的信息是「用户圈的是谁」，所以由用户指认。

    为什么用外接矩形而不是选区形状本身：用户常用椭圆或套索随手一圈，形状在
    人身上收窄（椭圆底部尤其明显），直接求交会把脚尖、头发尖切掉，切口是一条
    突兀的圆弧。矩形只回答「在哪一块」，精确边缘仍然由 AI 的 alpha 给——这也
    符合「选区只用来指认」的分工。

    margin>0 时把矩形外扩这么多（相对长边的比例，0.03 = 3%），用来兜住圈得
    比人小的情形；外扩大了会把邻居一起圈进来，所以默认 0。

    返回 [{"mask", "area", "share": 1.0, "box"}]，没有东西时返回 []。
    """
    w, h = max(1, int(width)), max(1, int(height))
    n = w * h
    if len(alpha) != n:
        raise ValueError("mask size mismatch: %d != %d×%d"
                         % (len(alpha), w, h))
    if len(selection) != n:
        raise ValueError("selection size mismatch: %d != %d×%d"
                         % (len(selection), w, h))

    x0, y0, x1, y1 = w, h, -1, -1
    for p in range(n):
        if selection[p] > 127:
            x, y = p % w, p // w
            if x < x0:
                x0 = x
            if y < y0:
                y0 = y
            if x > x1:
                x1 = x
            if y > y1:
                y1 = y
    if x1 < x0 or y1 < y0:                 # 选区是空的
        return []

    pad = int(round(float(margin) * max(x1 - x0 + 1, y1 - y0 + 1)))
    if pad:
        x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
        x1, y1 = min(w - 1, x1 + pad), min(h - 1, y1 + pad)

    out = bytearray(n)
    for y in range(y0, y1 + 1):
        row = y * w
        for x in range(x0, x1 + 1):
            p = row + x
            if alpha[p] >= threshold:
                out[p] = alpha[p]
    if not any(out):
        return []

    # 矩形里可能框到两个不相连的东西（顺手带上了旁边的人），只留大的那块
    labels, comps = label_components(threshold_bytes(bytes(out), 1), w, h, 8)
    if not comps:
        return []
    big = max(comps, key=lambda c: c["area"])
    keep = bytearray(n)
    area = 0
    for p in range(n):
        if labels[p] == big["label"]:
            keep[p] = out[p]
            if out[p] >= threshold:
                area += 1
    return [{"mask": bytes(keep), "area": area, "share": 1.0,
             "box": big["box"]}]


def union_masks(masks, width, height):
    """几张软蒙版取并集（逐像素 max）。给「保留整片主体选区」用。"""
    n = int(width) * int(height)
    out = bytearray(n)
    for m in masks:
        if len(m) != n:
            raise ValueError("mask size mismatch: %d != %d" % (len(m), n))
        out = bytearray(map(max, out, m))
    return bytes(out)


def total_share(subjects):
    """每主体占比之和，回归里用来确认「没有像素被漏掉/重复」。"""
    return sum(float(s.get("share") or 0.0) for s in subjects)
