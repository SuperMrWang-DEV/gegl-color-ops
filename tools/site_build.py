# -*- coding: utf-8 -*-
"""把 ops/ 下的算子渲染成一套静态站点，输出到 docs/（带 .disabled 的标停用/废弃，
带 .wip 的标「施工中」：照常发布，但参数和输出还会变）。

设计上把 docs/ 当作纯产物：每次运行整个目录重建，样式源在 tools/site/。
所以改样式改 tools/site/style.css，别直接改 docs/assets/style.css。

算子页是**中英双语**的：中文正文来自 ops/<dir>/README.md，英文正文来自
tools/site/en/<dir>.md（front matter 给 name / blurb）。两套内容同时写进同一个
HTML，靠 <html data-lang> 决定显示哪一套，页头的 中文/EN 按钮切换并记住偏好
（localStorage + ?lang=en）。**index.html 是主页**：宽屏上一行两列，左边标题块、
右边算子与插件两张卡（各挂 Windows / Linux 整包），窄屏退回上下；长版（三步
安装、算法来源、版权）在 overview.html，页脚有入口。清单页、插件页、安装页
只有中文，不显示切换按钮。

plugins.html 是和算子清单同一套表格（三组，链到 plugins/<slug>.html），
正文全在文章页里；数据与文案集中在 tools/plugin_docs.py，两边不会漂。
feed.xml 里收了十一篇插件文章。

    python tools/site_build.py           # 生成 docs/
    python tools/site_build.py --serve   # 生成后起本地服务看效果

发布走 GitHub Pages：仓库 Settings → Pages → Deploy from a branch →
main /docs。docs/ 里放了 .nojekyll，免掉 Jekyll 预处理（它会吞掉下划线开头
的文件，也会把构建时间拖长）。
"""

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plugin_docs as PD  # Retouch 八节的正文，插件页与文章页共用
import menu_map as MM  # 菜单结构图（menu.html）的唯一数据源
ROOT = os.path.dirname(HERE)
OPS = os.path.join(ROOT, "ops")
DIST = os.path.join(ROOT, "dist")
DOCS = os.path.join(ROOT, "docs")
SRC = os.path.join(HERE, "site")

sys.path.insert(0, HERE)
from md2html import convert, inline, plain     # noqa: E402
import set_menu_group as SMG                   # noqa: E402  分组只有这一处数据源
import run_plugin_checks as RPC                # noqa: E402  断言条数的唯一来源

REPO = "https://github.com/SuperMrWang-DEV/gegl-color-ops"
SITE = os.environ.get(
    "SITE_URL", "https://superMrwang-dev.github.io/gegl-color-ops"
).rstrip("/")  # 镜像站/国内托管用 SITE_URL 覆盖；默认仍是 GitHub Pages
RAW = REPO + "/raw/main/dist/windows-x64"
LIN_RAW = REPO + "/raw/main/dist/linux-x64"
# macOS 的 .dylib 由另一台机器推到 dist/mac 分支；合并进 main 之后这里的直链才有效
MAC_RAW = REPO + "/raw/main/dist/macos-arm64"

# 算子页的英文版按目录名放这里，每个文件开头一小段 front matter（name / blurb）。
# README 里那些 `## English` 是旧插件的安装说明，不是当前算法的翻译，不能用。
EN_DIR = os.path.join(SRC, "en")

GROUP_ZH = {
    "Levels": ("Levels", "色阶家族"),
    "Curves": ("Curves", "曲线"),
    "Component": ("Component", "分量"),
    "Tone":  ("Tone",  "影调"),
    "Color": ("Color", "色彩"),
    "Blend": ("Blend", "混合与通道"),
    "Mask":  ("Mask",  "蒙版"),
    "Sharpen": ("Sharpen", "锐化"),
    "Noise": ("Noise", "杂色"),
    "Distort": ("Distort", "扭曲"),
    "Layer": ("Layer", "图层"),
    "Pixel": ("Pixel", "像素"),
}

GROUP_DESC = {
    "Levels": "色阶一个不落，全收在一级目录 Levels 里：基础色阶，以及 HSL / HSB / "
              "HSI / LCH / LAB / CMYK 六条分量色阶——同一个黑白场+伽马模型，换个色彩空间。",
    "Curves": "曲线：Lab / LCh / HSV / HSB / HSI / HSY / CMYK 七个色彩空间的任意形状曲线，外加 LCh 牵引（八个入口）；菜单里按色彩空间分到各子组。"
              "Python 那边的五个拆分曲线插件也挂在这个菜单下——单通道改整幅，"
              "多通道只改选中的色带。",
    "Component": "把分量打包成一张数据图、再解回来：HSL / Lab / HSI 各自成对的 "
                 "dual + compose，加上灰度→分量的单通道编码。分量曲线插件就架在这组上。",
    "Tone":  "明暗与影调：曝光、亮度/对比度、阴影-高光、黑白转换。色阶都在上面的 Levels 组。",
    "Color": "调整颜色的方向与浓度：色相饱和度、色彩平衡、白平衡、自然饱和度、可选颜色、匹配颜色；菜单按 Hue / Grade / Look 分三级。",
    "Blend": "把两层或多路通道混起来：应用图像、计算、通道混合器、XYZ 正片叠底、颜色查找、灰度转分量。",
    "Mask":  "按颜色或数值区间取蒙版：色彩范围、通道区间到 alpha。",
    "Sharpen": "把边缘加陡：PS「锐化 → USM 锐化」的等价物，外加可调的光晕抑制，"
               "硬边不再长出白边；另有 Band Pass，只留一段空间频率，"
               "给频率分离做中间层。",
    "Noise": "颗粒与瑕疵：添加杂色（可复现）、减少杂色（只磨平坦区）、"
             "蒙尘与划痕（孤立点用邻域中值换掉）。",
    "Distort": "按位移图重采样：一张 RGBA 图同时给 X/Y，单位可换成长边百分比，"
               "覆盖不到的区域原样输出。",
    "Layer": "挂在图层上的效果：图层样式做成 GEGL 运算，参数存在滤镜栈里，"
              "改一根滑杆就重算一遍，原像素不动。",
    "Pixel": "逐像素重写：把连续色调压成少量档位（误差扩散 FS / Atkinson / "
             "Sierra / Burkes / Stucki / Jarvis 与 Bayer 有序抖动），"
             "以及写公式改像素的 Equations、写公式长像素的 Procedural Texture。"
             "抖动效果要 1:1 看，缩略图里点会被平均成一片灰。",
}

GROUP_DESC_EN = {
    "Levels": "Every levels flavour in one top-level Levels submenu: basic Levels plus "
              "six component levels — HSL / HSB / HSI / LCh / Lab / CMYK. One "
              "black-point / white-point + gamma model, six colour spaces.",
    "Curves": "Curves: an arbitrary shape in seven colour spaces — Lab / LCh / HSV / HSB / HSI / HSY / CMYK — "
              "plus the LCh pull (eight entries). The five split-curve plug-ins register in the same "
              "submenu: single channel edits the whole frame, multi-channel edits one "
              "selected band.",
    "Component": "Pack components into one data image and unpack it again: paired "
                 "dual + compose for HSL / Lab / HSI, plus the single-channel "
                 "gray-to-component. The component-curve plug-ins sit on top.",
    "Tone":  "Light and dark: exposure, brightness/contrast, shadows–highlights, "
             "black & white. The levels family lives in the Levels group above.",
    "Color": "Steer hue and intensity (menu: Hue / Grade / Look): hue/saturation, colour balance, white balance, "
             "vibrance, selective colour, match colour.",
    "Blend": "Mix two layers or several channels: apply image, calculations, channel "
             "mixer, XYZ multiply, colour lookup, gray to component.",
    "Mask":  "Build masks from colour ranges or value intervals: colour range, "
             "channel range to alpha.",
    "Sharpen": "Steepen edges: Photoshop's Unsharp Mask with an adjustable halo "
               "suppression, so hard edges stop growing white fringes. Band Pass "
               "keeps a single band of spatial frequencies — the middle layer of "
               "a frequency separation.",
    "Noise": "Grain and blemishes: add noise (reproducible from a seed), reduce "
             "noise (flat areas only), dust & scratches (isolated specks replaced "
             "by the median of similar neighbours).",
    "Distort": "Resample through a displacement map: one RGBA image drives both "
               "axes, the unit can be a percentage of the long edge, and areas "
               "the map does not cover pass straight through.",
    "Layer": "Effects attached to the layer: layer styles as a GEGL operation, with "
             "the parameters living on the filter stack — one slider move recomputes "
             "it, and the pixels stay untouched.",
    "Pixel": "Per-pixel rewrites: continuous tone squeezed into a few levels "
             "(error diffusion — FS / Atkinson / Sierra / Burkes / Stucki / "
             "Jarvis — and Bayer ordered dithering), plus Equations, which edits "
             "pixels with a formula, and Procedural Texture, which grows them "
             "from one. Judge dithering at 1:1 — thumbnails average the dots away.",
}

# 少数算子的 GEGL 基类说不清它是什么：equations 是 GeglOperationFilter，
# 但逐像素重写、不碰邻域；procedural-texture 同样挂 Filter，其实是生成器。
# 这里按 op id 覆盖徽标，比为了一个标签去改基类划算。
TYPE_OVERRIDE = {
    "lb:equations":          "逐像素",
    "lb:procedural-texture": "生成器",
}

TYPE_ZH = {
    "PointFilter":    "逐像素",
    "Filter":         "整块区域",
    "AreaFilter":     "邻域区域",
    "PointComposer":  "双输入 · 逐像素",
    "Composer":       "双输入",
    "PointRender":    "生成器",
    "Render":         "生成器",
}

# 参数不放进卡片，但文章页顶部给一行元信息就够了
FIELD = re.compile(r"^ \* ([a-z]+)\s{2,}(.*)$")


# --------------------------------------------------------------------------
# 元数据：从每个 .c 的文件头注释盒里读，不另建清单
# --------------------------------------------------------------------------

def parse_header(c_path):
    txt = open(c_path, encoding="utf-8", errors="replace").read()
    m = re.search(r"/\* =+\n(.*?)\n \* =+ \*/", txt, re.S)
    if not m:
        return {}
    fields, cur = {}, None
    for line in m.group(1).split("\n"):
        mm = FIELD.match(line)
        if mm:
            cur = mm.group(1)
            fields[cur] = [mm.group(2).strip()]
        elif cur and line.startswith(" *"):
            body = line[3:].strip()
            if body and not body.startswith("---"):
                fields[cur].append(body)
    return {k: v for k, v in fields.items()}


CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def split_zh_en(lines):
    """注释盒每段都是先中文后英文，在「第一行不含中文」处切一刀。

    早先按「ASCII 占比 > 0.7 且首字母大写」判定，遇到 `the classic editor …`
    这种小写开头的英文行就切不开，整段英文被并进中文串，页面上出现
    「…并带通道偏移the classic editor Channel Mixer…」这种中英粘连。
    改成看「有没有汉字」：中文行为了夹术语会带 ASCII，英文行则不该出现汉字，
    这个判据在 41 个算子上没有反例，也不依赖句中大小写。
    """
    zh, en = [], []
    for ln in lines:
        if not ln.strip():
            continue
        if not en:
            if zh and not CJK_RE.search(ln):
                en.append(ln)
            else:
                zh.append(ln)
        else:
            en.append(ln)
    return "".join(x for x in zh), " ".join(en)


EN_WORD_RE = re.compile(r"[A-Za-z]{3,}")


def strip_en_sections(md):
    """整节删掉「标题和正文都是英文」的章节。

    rgb-domain-grayscale 这类 README 是「英文正文 + 中文正文」前后两套，中文页会
    先读到一节英文的 Algorithm / Parameters / Notes。英文已经有 tools/site/en 的
    整页版本，中文页里这些节纯属重复，按标题块整段删掉（含标题本身）。

    判据：该标题到下一个同级/更高级标题之间的内容，除了代码块之外一个汉字都没有，
    并且英文词数 >= 12。带一点中文的节（哪怕只有标签）都原样保留。
    """
    lines = md.split("\n")
    heads = []
    for i, ln in enumerate(lines):
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            heads.append((i, len(m.group(1))))
    drop = [False] * len(lines)
    for k, (i, lvl) in enumerate(heads):
        end = len(lines)
        for j, lvl2 in heads[k + 1:]:
            if lvl2 <= lvl:
                end = j
                break
        block = "\n".join(lines[i:end])
        clean = re.sub(r"```.*?```", "", block, flags=re.S)
        if not CJK_RE.search(clean) and len(EN_WORD_RE.findall(clean)) >= 12:
            for t in range(i, end):
                drop[t] = True
    return re.sub(r"\n{3,}", "\n\n", "\n".join(
        ln for ln, d in zip(lines, drop) if not d))


def strip_en_blocks(md):
    """删掉中文正文里「整段纯英文」的副本。

    有一批 README 把中文段落紧跟一段英文翻译一起写（apply-image、calculations、
    color-balance、rgb-domain-grayscale 都是），GitHub 上读着没问题，但站点已经
    有 tools/site/en/<dir>.md 的整页英文版，中文页里再留一整段英文就是中英混排：
    读者在中文模式下滑到半页，会突然读到一段英文公式推导。

    只动普通段落：以 # | > ![ - * 1. ` < 开头的块（标题、表格、引用、图片、
    列表、代码、内嵌 HTML）一律原样保留，代码块在切分前就整体保护起来。
    """
    parts = re.split(r"(```.*?```)", md, flags=re.S)
    out = []
    for part in parts:
        if part.startswith("```"):
            out.append(part)
            continue
        chunks = re.split(r"(\n[ \t]*\n)", part)
        kept = []
        for c in chunks:
            st = c.strip()
            if st and not CJK_RE.search(st) and len(EN_WORD_RE.findall(st)) >= 8 \
                    and not re.match(r"^(#|\||>|!\[|[-*+]\s|\d+\.\s|`|<)", st) \
                    and not st.startswith("http"):
                kept.append("")
            else:
                kept.append(c)
        out.append("".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "".join(out))


def short(text, n=58):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= n:
        return text
    cut = text[:n]
    # 英文（ASCII 为主）退回最后一个空格，别把单词切成两半；中文按字数断
    if cut.count(" ") >= 3 and sum(1 for ch in cut if ord(ch) < 128) / len(cut) > 0.7:
        cut = cut[:cut.rfind(" ")]
    return cut.rstrip("，。;；、, ") + "…"


def load_ops():
    ops = []
    by_dir = {}
    for op_dir in sorted(os.listdir(OPS)):
        d = os.path.join(OPS, op_dir)
        if not os.path.isdir(d):
            continue
        cs = [f for f in sorted(os.listdir(d)) if f.endswith(".c")]
        if not cs:
            continue
        head = parse_header(os.path.join(d, cs[0]))
        if not head.get("id"):
            print("!! %s 没有文件头注释盒，跳过" % op_dir)
            continue
        zh, en = split_zh_en(head.get("purpose", []))
        tm = re.search(r"GeglOperation(\w+)", " ".join(head.get("type", [])))
        op = {
            "dir": op_dir,
            "id": head["id"][0],
            "menu": head.get("menu", [op_dir])[0],
            "purpose_zh": zh,
            "purpose_html": inline(zh),
            "purpose_text": plain(zh),
            "purpose_en": en,
            "type": TYPE_OVERRIDE.get(
                head["id"][0],
                TYPE_ZH.get(tm.group(1) if tm else "", tm.group(1) if tm else "算子")),
            "disabled": os.path.exists(os.path.join(d, ".disabled")),
            "deprecated": is_deprecated(os.path.join(d, ".disabled")),
            "discouraged": os.path.exists(os.path.join(d, ".discouraged")),
            "wip": os.path.exists(os.path.join(d, ".wip")),
            "readme": os.path.join(d, "README.md"),
            "assets": os.path.join(d, "assets"),
        }
        by_dir[op_dir] = op
        ops.append(op)

    for g, members in SMG.GROUPS.items():
        for k, m in enumerate(members):
            if m in by_dir:
                by_dir[m]["group"] = g
                by_dir[m]["order"] = k

    for op in ops:
        op.setdefault("group", "Blend")
        op.setdefault("order", 99)
        # 模块文件名不一定等于目录名：exposure / brightness-contrast 为了避开
        # GEGL 内置算子的 GType 撞名，源文件改成了 lb-*.c，产物也叫 lb-*.dll
        for cand in ("%s" % op["dir"], "lb-%s" % op["dir"]):
            if (os.path.exists(os.path.join(DIST, "windows-x64", cand + ".dll")) or
                os.path.exists(os.path.join(DIST, "linux-x64", cand + ".so")) or
                os.path.exists(os.path.join(DIST, "macos-arm64", cand + ".dylib"))):
                op["module"] = cand
                break
        else:
            op["module"] = op["dir"]
        # 两个平台各自单独判：某个模块只出了一端时，页面上就别给它挂死链
        op["has_dll"] = os.path.exists(
            os.path.join(DIST, "windows-x64", op["module"] + ".dll"))
        op["has_so"] = os.path.exists(
            os.path.join(DIST, "linux-x64", op["module"] + ".so"))
        op["has_dylib"] = os.path.exists(
            os.path.join(DIST, "macos-arm64", op["module"] + ".dylib"))

    order = {g: i for i, g in enumerate(SMG.GROUPS)}
    ops.sort(key=lambda o: (order.get(o["group"], 9), o["order"], o["menu"]))
    for k, op in enumerate(ops):
        op["idx"] = k
        op["prev"] = ops[k - 1] if k else None
        op["next"] = ops[k + 1] if k + 1 < len(ops) else None
    return ops


# --------------------------------------------------------------------------
# 模板
# --------------------------------------------------------------------------

def t(zh, en):
    """同一句的两种语言，页面上只显示一种（由 <html data-lang> 决定）。"""
    return '<span class="l-zh">%s</span><span class="l-en">%s</span>' % (zh, en)


def head_html(root="", bilingual=False):
    sw = ('  <div class="lang-sw" role="group" aria-label="语言 / Language">\n'
          '    <button type="button" data-set-lang="zh" aria-pressed="true">中文</button>\n'
          '    <button type="button" data-set-lang="en" aria-pressed="false">EN</button>\n'
          '  </div>\n') if bilingual else ""
    return """<header class="site-head">
  <a class="brand" href="{r}index.html"><span class="dot"></span>gegl-color-ops</a>
  <nav>
    <a href="{r}ops.html">{ops}</a>
    <a href="{r}plugins.html">{plug}</a>
    <a href="{r}menu.html">{menu}</a>
    <a href="{r}blog.html">{blog}</a>
    <a href="{r}guide.html">{install}</a>
    <a href="{r}index.html#download">{download}</a>
    <a class="ext" href="https://github.com/SuperMrWang-DEV/gegl-color-ops">GitHub</a>
  </nav>
{sw}</header>""".format(r=root, sw=sw,
                        ops=t("算子", "Operators"),
                        plug=t("插件", "Plug-ins"),
                        menu=t("菜单", "Menu"),
                        blog=t("博客", "Blog"),
                        install=t("安装", "Install"),
                        download=t("下载", "Download"))


def foot_html(version, root=""):
    return """<footer class="site-foot">
  <div>
    <p><strong>gegl-color-ops</strong> · {tag}</p>
    <p class="muted">{note}</p>
  </div>
  <div class="foot-links">
    <a href="https://github.com/SuperMrWang-DEV/gegl-color-ops">{repo}</a>
    <a href="https://github.com/SuperMrWang-DEV/gegl-color-ops/issues">{issue}</a>
    <a href="{r}guide.html">{guide}</a>
    <a href="{r}overview.html">{overview}</a>
    <a href="{r}overview.html#legal">{legal}</a>
    <span class="muted">{v}</span>
  </div>
</footer>""".format(
        r=root, v=version,
        tag=t("GIMP 3 的 GEGL 色彩算子集", "a GEGL colour operator set for GIMP 3"),
        note=t("源码与文档同仓库，GPL-3.0-or-later。算法按公开公式与可观察行为自行实现，"
               "非官方移植；与各商业软件厂商及 GIMP 官方均无隶属、授权或背书关系。",
               "Source and docs live in one repository, GPL-3.0-or-later. Most "
               "algorithms were matched to observed behaviour rather than ported "
               "from source; this project is not affiliated with, endorsed by, or "
               "authorised by any vendor or the GIMP team."),
        repo=t("仓库", "Repository"),
        issue=t("问题反馈", "Issues"),
        guide=t("安装指南", "Install guide"),
        overview=t("总览", "Overview"),
        legal=t("来源与版权", "Provenance"))


# 切换语言的脚本：head 里那段先跑，避免「先画中文再跳成英文」的闪烁；
# body 末尾那段接按钮、记偏好、同步地址栏。
LANG_HEAD_JS = """<script>
(function () {
  try {
    var q = new URLSearchParams(location.search).get("lang");
    var l = q || localStorage.getItem("gco-lang");
    if (l === "en") {
      document.documentElement.setAttribute("data-lang", "en");
      document.documentElement.lang = "en";
    }
  } catch (e) {}
})();
</script>"""

LANG_FOOT_JS = """<script>
(function () {
  var root = document.documentElement;
  var btns = document.querySelectorAll("[data-set-lang]");
  function apply(l) {
    if (l === "en") {
      root.setAttribute("data-lang", "en");
      root.lang = "en";
    } else {
      root.removeAttribute("data-lang");
      root.lang = "zh-CN";
    }
    for (var i = 0; i < btns.length; i++) {
      btns[i].setAttribute("aria-pressed",
        btns[i].getAttribute("data-set-lang") === l ? "true" : "false");
    }
    if (root.dataset.titleZh && root.dataset.titleEn) {
      document.title = l === "en" ? root.dataset.titleEn : root.dataset.titleZh;
    }
    // description / og 也跟着换：搜索结果、分享卡片用的是这一份
    var metas = document.querySelectorAll("meta[data-desc-zh]");
    for (var j = 0; j < metas.length; j++) {
      metas[j].setAttribute("content",
        l === "en" ? metas[j].getAttribute("data-desc-en")
                   : metas[j].getAttribute("data-desc-zh"));
    }
  }
  for (var i = 0; i < btns.length; i++) {
    btns[i].addEventListener("click", function () {
      var l = this.getAttribute("data-set-lang");
      try { localStorage.setItem("gco-lang", l); } catch (e) {}
      apply(l);
      try {
        var u = new URL(location.href);
        if (l === "en") u.searchParams.set("lang", "en");
        else u.searchParams.delete("lang");
        history.replaceState(null, "", u);
      } catch (e) {}
    });
  }
  apply(root.getAttribute("data-lang") === "en" ? "en" : "zh");
})();
</script>"""


# 文章页的公式与流程图：KaTeX 负责公式（auto-render 扫正文里的 $..$ / $$..$$），
# mermaid 负责流程图。CDN 加载，本机离线预览时公式退化为原文、图退化为代码块。
# mermaid 不开 startOnLoad：双语页另一套语言是 display:none，隐藏元素量不出
# 文字尺寸，必须等可见时再画（切换语言后对新露出来的图补一次）。
MATH_HEAD = """<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js"></script>
<script defer src="https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"></script>
<script>
window.addEventListener("DOMContentLoaded", function () {
  if (window.renderMathInElement) {
    renderMathInElement(document.body, {
      delimiters: [
        { left: "$$", right: "$$", display: true },
        { left: "$", right: "$", display: false }
      ],
      ignoredTags: ["script", "noscript", "style", "textarea", "pre", "code", "option"]
    });
  }
  if (window.mermaid) {
    var dark = matchMedia("(prefers-color-scheme: dark)").matches;
    mermaid.initialize({
      startOnLoad: false,
      theme: dark ? "dark" : "neutral",
      themeVariables: { fontSize: "13.5px" },
      flowchart: { curve: "basis", padding: 10, nodeSpacing: 28, rankSpacing: 38 }
    });
    var timer = null;
    function paint() {
      var nodes = [].filter.call(document.querySelectorAll("pre.mermaid"), function (n) {
        return !n.dataset.processed && n.offsetParent !== null;
      });
      if (nodes.length) mermaid.run({ nodes: nodes });
    }
    paint();
    document.addEventListener("click", function (e) {
      if (e.target.closest && e.target.closest("[data-set-lang]")) {
        clearTimeout(timer); timer = setTimeout(paint, 60);
      }
    });
  }
});
</script>"""


def _css_version():
    """样式表加 ?v= 指纹：改了 CSS 之后浏览器不至于还拿缓存里的旧版。"""
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "site", "style.css")
        with open(path, "rb") as fh:
            return hashlib.sha1(fh.read()).hexdigest()[:10]
    except Exception:
        return "1"


CSS_VER = _css_version()


def page(title, body, root="", desc="", titles=None, math=False, desc_en="",
         body_class=""):
    """titles=(中文标题, English title)。给了就说明这页是双语的，带上切换按钮。

    body_class 给 <body> 加类名。首页用 home、算子页用 article：宽屏时各自
    单独放开 --max（首页放版式，文章页放行宽并把右侧目录带回来贴着正文），
    其余清单页仍是 1120px 的长文行宽。
    """
    bilingual = bool(titles)
    lang_head, lang_foot, lang_attrs = "", "", ""
    if bilingual:
        lang_head = LANG_HEAD_JS + "\n"
        lang_foot = "\n" + LANG_FOOT_JS
        lang_attrs = ' data-title-zh="%s" data-title-en="%s"' % (
            html.escape(titles[0]), html.escape(titles[1]))
        if not desc_en:
            desc_en = desc
    return """<!DOCTYPE html>
<html lang="zh-CN"{attrs}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}" data-desc-zh="{desc}" data-desc-en="{desc_en}">
<meta property="og:title" content="{title}" data-title-zh="{title_zh}" data-title-en="{title_en}">
<meta property="og:description" content="{desc}" data-desc-zh="{desc}" data-desc-en="{desc_en}">
<link rel="stylesheet" href="{root}assets/style.css?v={cssver}">
<link rel="alternate" type="application/atom+xml" title="算子更新 / Operator feed" href="{root}feed.xml">
{math_head}{lang_head}</head>
<body{body_attr}>
<a class="skip" href="#main">{skip}</a>
{head}
<main id="main">
{body}
</main>
{foot}{lang_foot}
</body>
</html>
""".format(title=html.escape(title), body=body, desc=html.escape(desc),
           desc_en=html.escape(desc_en),
           title_zh=html.escape(titles[0] if bilingual else title),
           title_en=html.escape(titles[1] if bilingual else title),
           root=root, cssver=CSS_VER, head=head_html(root, bilingual),
           foot=foot_html(VERSION, root),
           attrs=lang_attrs, lang_head=lang_head, lang_foot=lang_foot,
           math_head=MATH_HEAD if math else "",
           skip=t("跳到正文", "Skip to content"),
           body_attr=(' class="%s"' % body_class) if body_class else "")


VERSION = "dev"


def is_deprecated(mark):
    """`.disabled` 里标了 DEPRECATED 的是永久废弃，否则只是临时停用。"""
    if not os.path.exists(mark):
        return False
    try:
        with open(mark, encoding="utf-8", errors="replace") as fh:
            return "DEPRECATED" in fh.read(400).upper()
    except OSError:
        return False


def _lab(zh, en, lang):
    """页头徽标在 `.l-zh` / `.l-en` 里面，再套一层 t() 就成了语言块嵌套。
    给了 lang 就只输出这一种；没给（卡片、清单表格这种整页双语的）才用 t()。"""
    if lang == "en":
        return en
    if lang == "zh":
        return zh
    return t(zh, en)


def off_badge(op, temporary="停用", temporary_en="Temporarily disabled", lang=None):
    if not op.get("disabled"):
        return ""
    if op.get("deprecated"):
        return '<span class="badge off">%s</span>' % _lab("已废弃", "Retired", lang)
    return '<span class="badge off">%s</span>' % _lab(temporary, temporary_en, lang)


def warn_badge(op, lang=None):
    """`docs` 层面的「不推荐」：算子照常编译发布，只是别拿它当首选。"""
    return '<span class="badge warn">%s</span>' % _lab("不推荐", "Not recommended", lang) \
        if op.get("discouraged") else ""


def wip_badge(op, lang=None):
    """「施工中」：算子能用、也照常发布，但参数和输出还会变，别写进批处理。"""
    return '<span class="badge wip">%s</span>' % _lab("施工中", "WIP", lang) \
        if op.get("wip") else ""


def wip_note(op, lang):
    """页头那条虚线提示。文案写在 `ops/<dir>/.wip` 里，`zh:` / `en:` 各一行；
    文件空着或没写前缀时回落一句通用的。"""
    if not op.get("wip"):
        return ""
    zh = en = ""
    try:
        with open(os.path.join(OPS, op["dir"], ".wip"), encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                low = s.lower()
                if low.startswith("zh:"):
                    zh = s[3:].strip()
                elif low.startswith("en:"):
                    en = s[3:].strip()
    except OSError:
        pass
    if not zh:
        zh = "这个算子的参数与输出还在收尾，版本之间可能变化。"
    if not en:
        en = "Parameters and output are still being wrapped up and may change between builds."
    return '\n  <p class="wip-note"><b>%s</b>　%s</p>' % (
        "Work in progress" if lang == "en" else "施工中",
        html.escape(en if lang == "en" else zh))


def en_blurb(op, n=90):
    """卡片上的一句话：优先用 tools/site/en 里手写的 blurb（比文件头
    purpose 的英文更紧凑、且每篇都有），其次回退到文件头的英文行。"""
    e = load_en(op)
    txt = (e or {}).get("blurb") or op["purpose_en"]
    return short(txt, n) if txt else short(op["purpose_text"], n)


def card(op):
    badge = off_badge(op) + warn_badge(op) + wip_badge(op)
    return """<a class="card" href="ops/{slug}.html">
  <div class="card-top">
    <span class="tag t-{g}">{tag}</span>
    <code>{oid}</code>
    {badge}
  </div>
  <h3>{menu}</h3>
  <p>{blurb}</p>
  <span class="more">{more}</span>
</a>""".format(slug=op["dir"], g=op["group"].lower(),
               tag=t(GROUP_ZH[op["group"]][1], GROUP_ZH[op["group"]][0]),
               oid=html.escape(op["id"]),
               badge=badge,
               menu=t(html.escape(op["menu"]), html.escape(en_name(op))),
               blurb=t(inline(short(op["purpose_text"])), inline(en_blurb(op))),
               more=t("读算法说明 →", "Read the notes →"))


def group_section(g, ops):
    members = [o for o in ops if o["group"] == g]
    if not members:
        return ""
    return """
<section class="group" id="g-{g}">
  <h3 class="group-title"><span class="tag t-{gl}">{tag}</span>
    <span class="group-en">{ge}</span><span class="count">{n}</span></h3>
  <p class="group-desc">{desc}</p>
  <div class="cards">
{cards}
  </div>
</section>""".format(g=g, gl=g.lower(),
                     tag=t(GROUP_ZH[g][1], GROUP_ZH[g][0]),
                     ge=t(GROUP_ZH[g][0], ""),
                     n=t("%d 个" % len(members), "%d" % len(members)),
                     desc=t(GROUP_DESC[g], GROUP_DESC_EN[g]),
                     cards="\n".join("    " + card(o) for o in members))


# --------------------------------------------------------------------------
# 页面
# --------------------------------------------------------------------------

def build_home(ops, stats, version, posts=None):
    """主页：两个方框 —— 算子一个、插件一个，各自带 Windows / Linux / macOS 整包。"""
    n_live = sum(1 for o in ops if not o.get("deprecated"))
    n_groups = len(SMG.GROUPS)
    n_plug = len(PLUGIN_SPECS)
    pb = stats.get("plugin_bundle") or {}
    pw, pl = pb.get("windows-x64") or {}, pb.get("linux-x64") or {}
    miss = stats.get("linux_missing") or []

    def dl(href, os_zh, os_en, meta_zh, meta_en, missing=False):
        return """<a class="dl-link{miss}" href="{href}">
        <span class="os">{os}</span>
        <span class="meta">{meta}</span>
        <span class="arrow" aria-hidden="true">↓</span>
      </a>""".format(href=href, miss=" is-missing" if missing else "",
                     os=t(os_zh, os_en), meta=t(meta_zh, meta_en))

    win_dl = dl("download/" + stats["zip_name"], "Windows x64", "Windows x64",
                "%d 个 .dll · %s MB" % (stats["win_files"], stats["zip_mb"]),
                "%d .dll · %s MB" % (stats["win_files"], stats["zip_mb"]))
    if stats.get("zip_linux_name"):
        lin_dl = dl("download/" + stats["zip_linux_name"], "Linux x86_64", "Linux x86_64",
                    "%d 个 .so · %s MB" % (stats["linux_files"], stats["zip_linux_mb"]),
                    "%d .so · %s MB" % (stats["linux_files"], stats["zip_linux_mb"]),
                    missing=bool(miss))
    else:
        lin_dl = dl("%s/tree/main/dist/linux-x64" % REPO, "Linux x86_64", "Linux x86_64",
                    "暂无预编译包，用 build.sh 自编", "no prebuilt yet — use build.sh")

    if stats.get("zip_mac_name"):
        mac_dl = dl("download/" + stats["zip_mac_name"], "macOS arm64", "macOS arm64",
                    "%d 个 .dylib · %s MB" % (stats["mac_files"], stats["zip_mac_mb"]),
                    "%d .dylib · %s MB" % (stats["mac_files"], stats["zip_mac_mb"]))
    else:
        # 还没合并 macOS 产物：指向 Actions，那里每次 push 都会编一份 artifact
        mac_dl = dl("%s/actions/workflows/build.yml" % REPO, "macOS arm64",
                    "macOS arm64",
                    "待合并 · 可从 Actions 下载",
                    "pending — grab it from Actions")

    pwin_dl = dl("download/" + pw["name"], "Windows x64", "Windows x64",
                 "%d 个 .py · %d 个模块 · %s MB" % (pw.get("py", n_plug), pw.get("mods", 0),
                                                 pw.get("mb", 0)),
                 "%d .py · %d modules · %s MB" % (pw.get("py", n_plug), pw.get("mods", 0),
                                                  pw.get("mb", 0))) if pw else ""
    plin_dl = dl("download/" + pl["name"], "Linux x86_64", "Linux x86_64",
                 "%d 个 .py · %d 个模块 · %s MB" % (pl.get("py", n_plug), pl.get("mods", 0),
                                                 pl.get("mb", 0)),
                 "%d .py · %d modules · %s MB" % (pl.get("py", n_plug), pl.get("mods", 0),
                                                  pl.get("mb", 0)),
                 missing=True) if pl else ""

    pm = pb.get("macos-arm64") or {}
    if pm:
        pmac_dl = dl("download/" + pm["name"], "macOS arm64", "macOS arm64",
                     "%d 个 .py · %d 个模块 · %s MB" % (pm.get("py", n_plug),
                                                     pm.get("mods", 0), pm.get("mb", 0)),
                     "%d .py · %d modules · %s MB" % (pm.get("py", n_plug),
                                                      pm.get("mods", 0), pm.get("mb", 0)))
    else:
        # 还没合并 macOS 产物时不能装作有包：给一条去 dist/mac 分支的路
        pmac_dl = dl("%s/actions/workflows/build.yml" % REPO, "macOS arm64",
                     "macOS arm64",
                     ".py 跨平台，模块等 Mac 产物",
                     "portable .py — modules pending")

    ops_miss = ""
    if miss:
        ops_miss = """<p class="door-note"><span class="l-zh">Linux 端少 %d 个分量模块（各空间的
      dual / compose 与 gray-to-component），要用就 <code>./build.sh</code> 自编；
      Windows 端 %d 个齐全。</span><span class="l-en">The Linux bundle is missing %d
      component modules (dual / compose for each space, plus gray-to-component) — build
      them with <code>./build.sh</code>. The Windows bundle has all %d.</span></p>""" % (
            len(miss), stats["win_files"], len(miss), stats["win_files"])

    plug_miss = ""
    if pl and pl.get("absent"):
        plug_miss = """<p class="door-note"><span class="l-zh">Linux 整包里没有那 %d 个分量模块，
      所以五个 <b>Split (Curves)</b> 插件要先自编再用；其余插件在 Linux 上装完即用。</span><span class="l-en">The Linux bundle leaves out those %d component
      modules, so the five <b>Split (Curves)</b> plug-ins need a local build first; every
      other plug-in works out of the box on Linux.</span></p>""" % (
            len(pl["absent"]), len(pl["absent"]))

    hero = """<section class="home-hero">
  <div class="home-glow" aria-hidden="true"></div>
  <p class="eyebrow">GIMP 3.x · GEGL 0.4 · GPL-3.0</p>
  <h1><span class="l-zh">GIMP 3 的 <span class="grad">GEGL 插件</span><br>两个包，一整套调色链</span><span class="l-en">The <span class="grad">GEGL plug-in set</span><br>for GIMP 3</span></h1>
  <p class="lede"><span class="l-zh">{n} 个 <code>lb:</code> 算子管算法，{p} 个 Python 插件管流程：
     把分量拆成层、把 alpha 画成曲线、把磨皮拆成高低频、把通道与蒙版互相倒。装完即用，
     全部能当非破坏滤镜挂在图层上，改参数不落像素。</span><span class="l-en">Two archives, the whole colour chain: {n} <code>lb:</code>
     GEGL operators for the maths, {p} Python plug-ins for the workflow: split a component into layers,
     draw alpha as a curve, separate skin into high and low frequency, flip channels and masks
     back and forth. Ready to use, all of it mounts as non-destructive filters.</span></p>
  <ul class="facts">
    <li><b>{n}</b> <span class="l-zh">个算子</span><span class="l-en">operators</span></li>
    <li><b>{p}</b> <span class="l-zh">个插件</span><span class="l-en">plug-ins</span></li>
    <li><b>{g}</b> <span class="l-zh">个分组</span><span class="l-en">groups</span></li>
    <li><b>0</b> <span class="l-zh">依赖 · 免编译</span><span class="l-en">deps · prebuilt</span></li>
  </ul>
</section>""".format(n=n_live, p=n_plug, g=n_groups)

    ab = stats.get("all_bundle") or {}
    if ab:
        # 平台列表跟着 dist/ 走：macOS 产物没合进来时别写进去
        if stats.get("mac_files"):
            ab_zh = ("Windows、Linux、macOS 三个平台的全部算子模块，加上 {py} 个插件，"
                     "一个包。解压后按系统挑目录，包里有 <code>开始这里.txt</code>。")
            ab_en = ("Every operator module for Windows, Linux and macOS plus all {py} "
                     "plug-ins in one archive, with a per-platform README inside.")
        else:
            ab_zh = ("Windows 和 Linux 的全部算子模块，加上 {py} 个插件，一个包。"
                     "解压后按系统挑目录，包里有 <code>开始这里.txt</code>。")
            ab_en = ("Every operator module for Windows and Linux plus all {py} plug-ins "
                     "in one archive, with a per-platform README inside.")
        all_dl = """<div class="all-dl">
    <a class="btn primary" href="download/{zip}">
      <span class="l-zh">一键下载全部</span><span class="l-en">Download everything</span>
      <span class="size">{mb} MB</span>
    </a>
    <p><span class="l-zh">{zh}</span><span class="l-en">{en}</span></p>
  </div>""".format(zip=ab["name"], mb=ab["mb"], py=ab["py"],
                   zh=ab_zh.format(py=ab["py"]), en=ab_en.format(py=ab["py"]))
    else:
        all_dl = ""

    doors = """<section class="doors" id="download">
  {all_dl}
  <article class="door door-ops" id="ops">
    <p class="door-kicker">01 · OPERATORS</p>
    <h2><span class="l-zh">GEGL 算子</span><span class="l-en">GEGL operators</span></h2>
    <p class="door-lead"><span class="l-zh">{n} 个算子，每个都是一个单文件 C 模块，一个模块一个滤镜。
     色阶、色彩平衡、自然饱和度、白平衡、通道混合、蒙版生成都在里面，按
     <b>Levels / Component / Tone / Color / Blend / Mask / Sharpen / Noise / Distort</b> 九组排在顶层菜单下。</span><span class="l-en">{n} operators, each a single-file C module and one filter. Levels, colour balance,
     vibrance, white balance, channel mixing, mask building, sharpening, noise and
     displacement, arranged in nine groups —
     <b>Levels / Component / Tone / Color / Blend / Mask / Sharpen / Noise / Distort</b> —
     under one top-level menu.</span></p>
    <div class="door-meta">
      <span><b>{win}</b> <span class="l-zh">个 Windows 模块</span><span class="l-en">Windows modules</span></span>
      <span><b>{lin}</b> <span class="l-zh">个 Linux 模块</span><span class="l-en">Linux modules</span></span>
      <span><b>{mac}</b> <span class="l-zh">个 macOS 模块</span><span class="l-en">macOS modules</span></span>
      <span><b>{g}</b> <span class="l-zh">个分组</span><span class="l-en">groups</span></span>
    </div>
    <div class="door-dl">{win_dl}{lin_dl}{mac_dl}</div>
    {miss}
    <div class="door-foot">
      <a href="ops.html"><span class="l-zh">看全部 {n} 个算子</span><span class="l-en">Browse all {n}</span> <span aria-hidden="true">→</span></a>
      <a class="sub" href="overview.html#download"><span class="l-zh">单个模块</span><span class="l-en">One module at a time</span></a>
    </div>
  </article>

  <article class="door door-plug" id="plugins">
    <p class="door-kicker">02 · PLUG-INS</p>
    <h2><span class="l-zh">Python 插件</span><span class="l-en">Python plug-ins</span></h2>
    <p class="door-lead"><span class="l-zh">{p} 个 Python 插件，负责把算子串成流程：五个色彩空间的分量
     拆层加三条曲线、Alpha 曲线、高低频 / 双曲线 / 中性灰磨皮、图层转选区与转通道，
     还有通道 / 选区 / 蒙版 / 路径十二个方向的互转。每个插件内部要用的算子模块已经打在包里。</span><span class="l-en">{p} Python plug-ins that string the operators into a workflow: component
     split-and-curve in five colour spaces, alpha curves, frequency-separation / dodge &amp;
     burn / neutral-grey / blue-channel retouching, layer-to-selection and layer-to-channel, plus the
     twelve-way channel / selection / mask / path conversion. The operator modules each one
     needs are already inside.</span></p>
    <div class="door-meta">
      <span><b>{p}</b> <span class="l-zh">个 .py</span><span class="l-en">scripts</span></span>
      <span><b>3</b> <span class="l-zh">组磨皮</span><span class="l-en">retouching sets</span></span>
      <span><b>2</b> <span class="l-zh">处入口</span><span class="l-en">menu entries</span></span>
    </div>
    <div class="door-dl">{pwin_dl}{plin_dl}{pmac_dl}</div>
    {pmiss}
    <div class="door-foot">
      <a href="plugins.html"><span class="l-zh">看全部 {p} 个插件</span><span class="l-en">Browse all {p}</span> <span aria-hidden="true">→</span></a>
      <a class="sub" href="guide.html"><span class="l-zh">怎么装</span><span class="l-en">How to install</span></a>
    </div>
  </article>
</section>""".format(n=n_live, p=n_plug, g=n_groups,
                     win=stats["win_files"], lin=stats["linux_files"],
                     mac=stats["mac_files"],
                     win_dl=win_dl, lin_dl=lin_dl, mac_dl=mac_dl, miss=ops_miss,
                     pwin_dl=pwin_dl, plin_dl=plin_dl, pmac_dl=pmac_dl,
                     pmiss=plug_miss, all_dl=all_dl)

    quick = """<section class="quick">
  <h2><span class="l-zh">两个目录，三个动作</span><span class="l-en">Two directories, three moves</span></h2>
  <ol class="quick-list">
    <li>
      <h3><span class="l-zh">模块进 GEGL</span><span class="l-en">Modules into GEGL</span></h3>
      <p><span class="l-zh">解压后把 <code>.dll</code> / <code>.so</code> / <code>.dylib</code> 整个扔进 GEGL 的模块目录，<code>locale/</code> 也一起放（中文语言包，不放就只有英文）。</span><span class="l-en">Unpack and drop every <code>.dll</code> / <code>.so</code> / <code>.dylib</code> into GEGL's module directory — together with <code>locale/</code>, the Chinese catalogue.</span></p>
      <pre><code>Windows  %LOCALAPPDATA%\\gegl-0.4\\plug-ins
Linux    ~/.local/share/gegl-0.4/plug-ins
macOS    ~/Library/Application Support/gegl-0.4/plug-ins</code></pre>
    </li>
    <li>
      <h3><span class="l-zh">.py 进 GIMP</span><span class="l-en">Scripts into GIMP</span></h3>
      <p><span class="l-zh">插件包里的 <code>.py</code> 放进 GIMP 的插件目录，两处都要放，缺一个就报「找不到过程」；<code>_shared/</code> 与 <code>locale/</code> 跟 <code>.py</code> 放同一层。</span><span class="l-en">The plug-in bundle's <code>.py</code> files go into GIMP's plug-in directory. Both places — miss one and the procedure won't be found. Keep <code>_shared/</code> and <code>locale/</code> at that same level.</span></p>
      <pre><code>Windows  %APPDATA%\\GIMP\\3.x\\plug-ins
Linux    ~/.config/GIMP/3.x/plug-ins
macOS    ~/Library/Application Support/GIMP/3.x/plug-ins</code></pre>
    </li>
    <li>
      <h3><span class="l-zh">重启 GIMP</span><span class="l-en">Restart GIMP</span></h3>
      <p><span class="l-zh">完全退出再打开，菜单栏顶层就有 <b>SuperMrWang</b>（和「颜色」「图层」平级）。</span><span class="l-en">Quit completely and reopen: <b>SuperMrWang</b> is now a top-level menu, a sibling of Colors and Layer.</span></p>
    </li>
  </ol>
  <p class="note"><span class="l-zh">macOS 包是 <b>arm64</b>（Apple Silicon）的，Intel Mac 要
     <code>brew install gegl &amp;&amp; ./build.sh</code> 自编；Homebrew 版 GIMP 与官方版读同一个
     目录，GEGL 0.4.60+ 在 macOS 只认 <code>.dylib</code> 不认 <code>.so</code>。
     装不上、菜单里看不到、和 GIMP 自带算子重名——排错写在
     <a href="guide.html">安装指南</a>；算法来源、误差表与三轮安装说明在
     <a href="overview.html">完整总览</a>。</span><span class="l-en">The macOS bundle is <b>arm64</b> (Apple Silicon); on an Intel Mac build
     your own with <code>brew install gegl &amp;&amp; ./build.sh</code>. Homebrew and
     official GIMP read the same directory, and GEGL 0.4.60+ on macOS loads
     <code>.dylib</code>, never <code>.so</code>. Won't install, missing from the menu,
     name clashes — see the <a href="guide.html">install guide</a>. Algorithm
     provenance, error tables and the long version live in the
     <a href="overview.html">full overview</a>.</span></p>
</section>"""

    prov_short = """<section class="provenance home-prov" id="provenance">
  <div class="prov-head">
    <p class="eyebrow"><span class="l-zh">来源 · 版权 · 商标</span><span class="l-en">Provenance · copyright · trademarks</span></p>
    <h2><span class="l-zh">这些算子是怎么来的</span><span class="l-en">Where these operators come from</span></h2>
  </div>
  <div class="prov-grid">
    <article class="prov-card">
      <h3><span class="l-zh">黑盒标定 + 公开数学</span><span class="l-en">Black-box calibration, plus published maths</span></h3>
      <p><span class="l-zh">多数按目标实现逐档采样、拟合公式，在 16 位精度上把残差压到几码以内——只看输入输出，
         不读对方代码；少数直接实现公开的数学定义。每篇算法说明都带误差表，以及「哪一段没能对上、
         偏差多大」，没说成「完全一致」的地方都是实测确实对不上。</span><span class="l-en">Most are fitted against a reference implementation sample by sample, residual
         pressed to a few code values at 16-bit — inputs and outputs only, no source reading;
         a few implement published definitions directly. Every algorithm note carries an error
         table and says which part does not match, and by how much.</span></p>
    </article>
    <article class="prov-card">
      <h3><span class="l-zh">全部原创，无厂商代码</span><span class="l-en">Original code, no vendor material</span></h3>
      <p><span class="l-zh">没有复制任何商业软件的源代码或二进制，没有反编译产物，也不调用任何厂商的专有接口或 SDK；
         菜单名与文案为本项目自定表述（<code>lb:</code>），不使用任何厂商 logo、图标或界面截图。
         <code>.cube</code>、Adobe RGB 这类标准名称仅作指示性引用，不表示隶属关系。
         本插件集与文档中提及的商业插件及其作者 / 发行方均无关联、无授权、无背书。</span><span class="l-en">No vendor source code or binaries were copied, nothing was decompiled, and no
         proprietary interface or SDK is called; names and copy are this project's own
         (<code>lb:</code>). No vendor logo, icon or UI screenshot is used — standard names such
         as <code>.cube</code> or Adobe RGB are nominative references only. This project is
         unaffiliated with, unlicensed by and unendorsed by the commercial plug-ins named
         in the documentation and their authors or publishers.</span></p>
    </article>
  </div>
  <p class="prov-more"><a href="overview.html#legal"><span class="l-zh">完整说明（含无关联声明、商标声明与处理方式）</span><span class="l-en">The full statement, including no affiliation and trademarks</span> <span aria-hidden="true">→</span></a></p>
</section>"""

    # 首屏：文字通栏在上，两个方块（算子 / 插件）左右并排；1000 以下两张卡
    # 自动叠成上下。
    top = """<div class="home-top">
%s
%s
</div>""" % (hero, doors)

    cards = ""
    if posts:
        cards = "\n".join("""    <a class="teaser-card" href="blog/{slug}.html">
      {thumb}
      <time datetime="{date}">{date_h}</time>
      <h3>{title}</h3>
      <p>{lede}</p>
    </a>""".format(slug=p["slug"], date=p["date"], date_h=p["date_h"],
                    thumb=('<span class="teaser-thumb"><img src="%s" alt="" '
                           'loading="lazy"></span>' % html.escape(p["cover"]))
                    if p["cover"] else "",
                    title=t(html.escape(p["title_zh"]), html.escape(p["title_en"])),
                    lede=t(html.escape(p["lede_zh"]), html.escape(p["lede_en"])))
                        for p in posts[:3])
    blog_teaser = """<section class="blog-teaser">
  <div class="teaser-head">
    <p class="eyebrow">03 · NOTES</p>
    <h2><span class="l-zh">博客</span><span class="l-en">Blog</span></h2>
    <p class="teaser-sub"><span class="l-zh">算法背后的取舍，中英双版</span><span class="l-en">The trade-offs behind the maths, in both languages</span></p>
    <a class="teaser-all" href="blog.html"><span class="l-zh">全部 %d 篇</span><span class="l-en">All %d posts</span> <span aria-hidden="true">→</span></a>
  </div>
  <div class="teaser-grid">
%s
  </div>
</section>""" % (len(posts), len(posts), cards)

    return page("gegl-color-ops · GIMP 3 的 GEGL 算子与插件",
                top + quick + blog_teaser + prov_short, body_class="home",
                desc="GIMP 3 的 %d 个 GEGL 色彩算子 + %d 个 Python 插件，"
                     "Windows / Linux / macOS 整包直接下载。" % (n_live, n_plug),
                desc_en="%d GEGL colour operators and %d Python plug-ins for GIMP 3, "
                        "with Windows / Linux / macOS bundles ready to download."
                        % (n_live, n_plug),
                titles=("gegl-color-ops · GIMP 3 的 GEGL 算子与插件",
                        "gegl-color-ops · GEGL operators and plug-ins for GIMP 3"))


def build_overview(ops, stats, version):
    n_live = sum(1 for o in ops if not o.get("deprecated"))
    n_dep = len(ops) - n_live
    dep_note = ('<span class="muted">%s</span>' %
                t("另有 %d 个已废弃，只作存档。" % n_dep,
                  "Plus %d retired, kept as an archive." % n_dep)) if n_dep else ""
    by_g = "\n".join(group_section(g, ops) for g in SMG.GROUPS)

    hero = """<section class="hero">
  <p class="eyebrow">GIMP 3.x · GEGL 0.4 · GPL-3.0</p>
  <h1><span class="l-zh">给 GIMP 3 的一整套<br><span class="grad">色彩算子</span></span><span class="l-en">A complete set of<br><span class="grad">colour operators</span> for GIMP 3</span></h1>
  <p class="lede"><span class="l-zh">{n} 个 <code>lb:</code> 前缀的 GEGL 算子，覆盖色阶、色彩平衡、自然饱和度、
     白平衡、通道混合、蒙版生成。每个都是单文件 C，装完即用，能当非破坏滤镜挂在图层上。</span><span class="l-en">{n} GEGL operators with the <code>lb:</code> prefix, covering levels, colour
     balance, vibrance, white balance, channel mixing and mask building. Each one is a
     single C file, works out of the box, and mounts on a layer as a non-destructive
     fx filter.</span>
     {dep}</p>
  <div class="cta">
    <a class="btn primary" href="#download"><span class="l-zh">下载预编译包</span><span class="l-en">Download a prebuilt bundle</span><span class="size">Win {size} MB</span></a>
    <a class="btn" href="#ops"><span class="l-zh">浏览 {n} 个算子</span><span class="l-en">Browse the {n} operators</span></a>
    <a class="btn ghost" href="guide.html"><span class="l-zh">怎么装</span><span class="l-en">How to install</span></a>
  </div>
  <ul class="facts">
    <li><b>{n}</b> <span class="l-zh">个算子</span><span class="l-en">operators</span></li>
    <li><b>6</b> <span class="l-zh">个分类</span><span class="l-en">categories</span></li>
    <li><b>0</b> <span class="l-zh">依赖 · 免编译包</span><span class="l-en">dependencies · prebuilt</span></li>
    <li><b>{files}</b> <span class="l-zh">个 Windows 模块已随仓库发布</span><span class="l-en">Windows modules shipped with the repo</span></li>
  </ul>
</section>""".format(n=n_live, dep=dep_note, size=stats["zip_mb"], files=stats["win_files"])

    steps = """<section class="steps" id="start">
  <h2><span class="l-zh">三分钟装上</span><span class="l-en">Set up in three minutes</span></h2>
  <ol class="step-list">
    <li>
      <h3><span class="l-zh">解开压缩包</span><span class="l-en">Unpack the archive</span></h3>
      <p><span class="l-zh">把包里的模块（Windows <code>.dll</code> / Linux <code>.so</code> / macOS <code>.dylib</code>）放进 GEGL 的用户插件目录，目录不存在就自己建一个：</span><span class="l-en">Drop the modules (Windows <code>.dll</code>, Linux <code>.so</code>, macOS <code>.dylib</code>) into GEGL's user plug-in directory — create it if it doesn't exist:</span></p>
      <pre><code>Windows  %LOCALAPPDATA%\\gegl-0.4\\plug-ins
Linux    ~/.local/share/gegl-0.4/plug-ins
macOS    ~/Library/Application Support/gegl-0.4/plug-ins</code></pre>
    </li>
    <li>
      <h3><span class="l-zh">重启 GIMP</span><span class="l-en">Restart GIMP</span></h3>
      <p><span class="l-zh">没有安装步骤，也没有注册表。GEGL 启动时扫描这个目录，GIMP 跟着加载。</span><span class="l-en">No installer, no registry. GEGL scans that directory at startup and GIMP picks the modules up.</span></p>
    </li>
    <li>
      <h3><span class="l-zh">在菜单里找</span><span class="l-en">Find them in the menu</span></h3>
      <p><span class="l-zh">菜单栏顶层就有 <code>SuperMrWang</code>（和「颜色」「图层」平级）：色阶家族收在一级目录
     <b>Levels</b> 子菜单里（Levels / LAB / HSL / HSB / LCH / CMYK / HSI），
     分量家族的 dual / compose 与 gray-to-component 收在一级目录 <b>Component</b> 里，
     其余按 Tone / Color / Blend / Mask / Sharpen / Noise / Distort 七组排开；
     也可以按 <code>/</code> 搜算子名直接调。</span><span class="l-en">The filters live in a top-level <code>SuperMrWang</code> menu: the levels family is
     grouped in a top-level <b>Levels</b> submenu (Levels / LAB / HSL / HSB / LCH /
     CMYK / HSI), the component family (dual / compose pairs and gray-to-component)
     in a top-level <b>Component</b> submenu, and the rest in seven groups —
     Tone / Color / Blend / Mask / Sharpen / Noise / Distort. You can also press
     <code>/</code> and search by operator name.</span></p>
    </li>
  </ol>
</section>""".format(files=stats["win_files"])

    if stats.get("zip_linux_name"):
        _miss = stats.get("linux_missing") or []
        _miss_zh = ("　注意：component 家族那 %d 个模块（各空间的 dual / compose 与 "
                    "gray-to-component）还没出包，要用就 <code>./build.sh</code> 自编"
                    "（Windows 端齐全）。" % len(_miss)) if _miss else ""
        _miss_en = (" Note: the %d component modules (dual / compose for each "
                    "space, plus gray-to-component) are not in this bundle yet — "
                    "build them with <code>./build.sh</code> (the Windows bundle "
                    "has them all)." % len(_miss)) if _miss else ""
        lin_body = """<p><span class="l-zh">{lin} 个 <code>.so</code>（{lsize} MB）。解到
         <code>~/.local/share/gegl-0.4/plug-ins</code>，重启 GIMP 即可。{misszh}</span><span class="l-en">{lin} <code>.so</code> files ({lsize} MB). Unpack into
         <code>~/.local/share/gegl-0.4/plug-ins</code> and restart GIMP.{missen}</span></p>
      <a class="btn" href="download/{lzip}">gegl-color-ops-linux-x64.zip</a>
      <p class="muted small">{chk}<code>SHA256 {lsha}</code></p>""".format(
            lin=stats["linux_files"], lsize=stats["zip_linux_mb"],
            lzip=stats["zip_linux_name"], lsha=stats["zip_linux_sha"][:32] + "…",
            misszh=_miss_zh, missen=_miss_en,
            chk=t("校验：", "Checksum: "))
    else:
        lin_body = """<p><span class="l-zh">暂时没有预编译包，跑 <code>./build.sh</code> 自己编（需要 GEGL 开发头文件）。</span><span class="l-en">No prebuilt bundle yet — build your own with <code>./build.sh</code> (needs GEGL development headers).</span></p>
      <a class="btn" href="{repo}/tree/main/dist/linux-x64"><span class="l-zh">看 Linux 目录</span><span class="l-en">Browse the Linux directory</span></a>""".format(repo=REPO)

    if stats.get("zip_mac_name"):
        mac_body = """<p><span class="l-zh">{mac} 个 <code>.dylib</code>（{msize} MB），Apple Silicon 专用。解到
         <code>~/Library/Application Support/gegl-0.4/plug-ins</code>，重启 GIMP 即可
         （GEGL 0.4.60+ 在 macOS 只认 <code>.dylib</code>，不是 <code>.so</code>）。</span><span class="l-en">{mac} <code>.dylib</code> files ({msize} MB), Apple Silicon only. Unpack into
         <code>~/Library/Application Support/gegl-0.4/plug-ins</code> and restart GIMP
         (GEGL 0.4.60+ on macOS loads <code>.dylib</code>, not <code>.so</code>).</span></p>
      <a class="btn" href="download/{mzip}">gegl-color-ops-macos-arm64.zip</a>
      <p class="muted small">{chk}<code>SHA256 {msha}</code></p>""".format(
            mac=stats["mac_files"], msize=stats["zip_mac_mb"],
            mzip=stats["zip_mac_name"], msha=stats["zip_mac_sha"][:32] + "…",
            chk=t("校验：", "Checksum: "))
    else:
        mac_body = """<p><span class="l-zh">预编译包还没合并进来。macOS 产物由一台 Apple Silicon 机器编译，
         跑 <code>./tools/dist_mac.sh</code> 后推到 <code>dist/mac</code> 分支；也可以自己
         <code>brew install gegl &amp;&amp; ./build.sh</code>。</span><span class="l-en">No bundle merged in yet. macOS builds come from a separate Apple Silicon
         machine: run <code>./tools/dist_mac.sh</code>, which pushes to the
         <code>dist/mac</code> branch. Or build your own with
         <code>brew install gegl &amp;&amp; ./build.sh</code>.</span></p>
      <a class="btn" href="{repo}/tree/dist/mac/dist/macos-arm64"><span class="l-zh">看 macOS 目录</span><span class="l-en">Browse the macOS directory</span></a>""".format(repo=REPO)

    download = """<section class="download" id="download">
  <h2><span class="l-zh">下载</span><span class="l-en">Download</span></h2>
  <div class="dl-grid">
    <div class="dl primary-dl">
      <div class="dl-head"><h3>Windows x64</h3><span class="pill">{rec}</span></div>
      <p><span class="l-zh">{n} 个 <code>.dll</code>（{size} MB）。解到
         <code>%LOCALAPPDATA%\\gegl-0.4\\plug-ins</code>，重启 GIMP 即可。</span><span class="l-en">{n} <code>.dll</code> files ({size} MB). Unpack into
         <code>%LOCALAPPDATA%\\gegl-0.4\\plug-ins</code> and restart GIMP.</span></p>
      <a class="btn primary" href="download/{zip}">gegl-color-ops-windows-x64.zip</a>
      <p class="muted small">{chk}<code>SHA256 {sha}</code></p>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>Linux x86_64</h3></div>
      {lin_body}
    </div>
    <div class="dl">
      <div class="dl-head"><h3>macOS arm64</h3></div>
      {mac_body}
    </div>
    <div class="dl">
      <div class="dl-head"><h3>{single}</h3></div>
      <p><span class="l-zh">只想试一个？每个算子的文章页底部有它自己的模块直链。模块之间
         互不依赖（只链接 GIMP 自带的 GEGL 与 babl），下一个就是完整的。
         也可以从仓库里挑：<code>dist/windows-x64/&lt;名字&gt;.dll</code>、
         <code>dist/linux-x64/&lt;名字&gt;.so</code>、
         <code>dist/macos-arm64/&lt;名字&gt;.dylib</code>。</span><span class="l-en">Just one? Every operator page links its own module at the bottom.
         Modules never depend on each other here — only on the GEGL and babl that
         ship with GIMP — so one file is complete. Or pick from the repo:
         <code>dist/windows-x64/&lt;name&gt;.dll</code>,
         <code>dist/linux-x64/&lt;name&gt;.so</code>,
         <code>dist/macos-arm64/&lt;name&gt;.dylib</code>.</span></p>
      <a class="btn ghost" href="{repo}/tree/main/dist/windows-x64">{browse}</a>
    </div>
    <div class="dl">
      <div class="dl-head"><h3>{pyplug}</h3><span class="pill">{pypill}</span></div>
      <p><span class="l-zh">Layer to Selection / Layer to Channel 以及 Retouch 里那些一键效果，
         每个插件一个包，<b>插件用到的算子模块已经打在包里</b>，下一次就齐。
         <code>.py</code> 进 GIMP 的 plug-ins，附带的模块进 GEGL 的 plug-ins。</span><span class="l-en">Layer to Selection / Layer to Channel and the one-click effects under
         Retouch: one zip each, and <b>the operator modules a plug-in needs are
         already inside</b>. The <code>.py</code> goes into GIMP's plug-ins, the
         bundled modules into GEGL's plug-ins.</span></p>
      <a class="btn ghost" href="plugins.html">{goplugins}</a>
    </div>
  </div>
  <p class="note"><span class="l-zh">装不上、菜单里看不到、和 GIMP 自带算子重名——都写在
     <a href="guide.html">安装指南</a> 的排错一节。源码编译走 <code>./build.sh</code> 或 meson，同样在那一页。</span><span class="l-en">Won't install, missing from the menu, name clashes with a built-in — the
     troubleshooting section of the <a href="guide.html">install guide</a> covers all of it.
     Building from source via <code>./build.sh</code> or meson is on the same page.</span></p>
</section>""".format(n=stats["win_files"], size=stats["zip_mb"], zip=stats["zip_name"],
                     sha=stats["zip_sha"][:32] + "…", lin_body=lin_body,
                     mac_body=mac_body,
                     repo=REPO, chk=t("校验：", "Checksum: "),
                     rec=t("推荐", "Recommended"),
                     single=t("单个算子", "A single operator"),
                     browse=t("浏览模块列表", "Browse the module list"),
                     pyplug=t("Python 插件", "Python plug-ins"),
                     pypill=t(".py · 免编译", ".py · no build"),
                     goplugins=t("去插件页下载", "Get them on the plug-ins page"))

    provenance = """<section class="provenance" id="legal">
  <div class="prov-head">
    <p class="eyebrow"><span class="l-zh">来源 · 版权 · 商标</span><span class="l-en">Provenance · copyright · trademarks</span></p>
    <h2><span class="l-zh">这些算子是怎么来的</span><span class="l-en">Where these operators come from</span></h2>
    <p class="section-lede"><span class="l-zh">每个算子都写清楚是标定来的还是按公开定义实现的，误差有多大；
       全部代码原创，不复制、不反编译、不调用厂商 SDK。</span><span class="l-en">Every operator says whether it was calibrated or implemented from a
       published definition, and how large the residual is; all code is original — nothing
       copied, nothing decompiled, no vendor SDK.</span></p>
  </div>

  <div class="prov-grid">
    <article class="prov-card" id="provenance">
      <h3><span class="l-zh">来源与标定方式</span><span class="l-en">Where the numbers come from</span></h3>
      <p><span class="l-zh">多数是按黑盒标定做的：拿目标实现（多为常见修图软件的调整图层）做对照，逐档采样、
     拟合公式，再在 16 位精度上把残差压到几码以内——只看输入输出，不读对方的代码。
     少数是直接实现公开的数学定义（Lab / LCh / HSL 色阶就是换了个色彩空间做同一件事）。</span><span class="l-en">Most were built by black-box calibration: sample a reference implementation
     (usually a well-known photo editor's adjustment layers) step by step, fit the
     formula, then press the residual down to a few code values at 16-bit precision —
     inputs and outputs only, no source reading. A few implement published mathematical
     definitions directly (the Lab / LCh / HSL levels are the same model in a different
     colour space).</span></p>
      <p><span class="l-zh">所以每篇算法说明里都有误差表、以及「哪一段没能对上、偏差多大」。没有说成
     「完全一致」的地方，都是实测过确实对不上——例如色温 / 色调对角线上的硬裁切。</span><span class="l-en">That's why every algorithm note carries an error table plus a note on which
     part didn't match and by how much. Anything not described as identical was measured
     and genuinely doesn't match — the hard clipping along the colour temperature / tint
     diagonals, for example.</span></p>
      <p><span class="l-zh">算法来源在文件头 <code>reference</code> 字段里逐条标注，源码与文档在同一个仓库。</span><span class="l-en">Sources are listed per operator in the <code>reference</code> field of each file
     header; source and docs share one repository.</span></p>
    </article>

    <article class="prov-card" id="trademarks">
      <h3><span class="l-zh">版权与商标</span><span class="l-en">Copyright &amp; trademarks</span></h3>
      <p><span class="l-zh">这里的算子都是自己写的：按公开的数学公式与可观察的行为实现，没有复制任何商业软件的
     源代码或二进制，没有反编译产物，也不调用任何厂商的专有接口或 SDK。</span><span class="l-en">Every operator here was written from scratch: implemented from published
     mathematics and observable behaviour, with no vendor source code or binaries
     copied, no decompilation, and no calls to proprietary interfaces or SDKs.</span></p>
      <p><span class="l-zh">菜单名、对话框标题、算子显示名与页面正文都是本项目自定表述（<code>lb:</code>
     命名空间），不使用任何厂商的 logo、图标或界面截图。仅对业界公开的格式与色空间规范
     沿用标准名称（如 <code>.cube</code> LUT、Adobe RGB），属于指示性引用，不表示与
     本项目存在隶属关系。站点截图是在 GIMP 里运行本项目算子的界面。</span><span class="l-en">Menu names, dialog titles, operator labels and page copy are this project's own
     wording (the <code>lb:</code> namespace); no vendor logo, icon or UI screenshot is
     used. Standard names of industry-published formats and colour spaces (such as
     <code>.cube</code> LUTs or Adobe RGB) are cited nominatively only and imply no
     affiliation. Site screenshots show this project's own operators running in GIMP.</span></p>
      <p id="no-affiliation"><span class="l-zh"><b>无关联声明</b>：本项目是独立自研的开源 GIMP 插件集合，
     与文档中提及的 TK9、Lumenzia、ARCPanel、ADP Pro、Lumi32、Raya Pro、The Pro Panel、
     Zone System Express、Artisan One、Art Panel Pro、TK Grayscale、TK Magic Mixer
     等商业 Photoshop 插件及其作者 / 发行方<b>无任何隶属、授权、背书、合作或关联关系</b>，
     也未使用其源代码、脚本、动作、预设、图标、文档或界面截图。文中提及这些名称仅用于说明
     所参照的功能类别或做客观的算法与功能对照，不构成「免费替代」「平替」或破解版之意。</span><span class="l-en"><b>No affiliation.</b> SuperMrWang is an independent, self-developed open-source
     GIMP plug-in collection. It is not affiliated with, endorsed by, licensed by, or
     sponsored by the authors or publishers of any commercial Photoshop plug-in named in
     this documentation — including TK9, Lumenzia, ARCPanel, ADP Pro, Lumi32, Raya Pro,
     The Pro Panel, Zone System Express, Artisan One, Art Panel Pro, TK Grayscale and
     TK Magic Mixer — and uses none of their source code, scripts, actions, presets,
     icons, documentation or UI screenshots. Product names appear only to identify the
     referenced functional category or to give an objective technical comparison; they
     do not imply a free replacement, clone or cracked version.</span></p>
      <p class="prov-final"><span class="l-zh">所有代码均为原创，依据公开数学与可观察行为自行实现，不使用任何厂商专有接口或
     SDK；名称与文案为本项目自定表述，标准格式与色空间名称仅作指示性引用，不构成隶属关系。
     如认为此处有不当使用，请开 issue，核实后会调整措辞或移除相关内容。</span><span class="l-en">All code here is original, written from published mathematics and observable
     behaviour, with no vendor-specific interfaces or SDKs. Names and copy are this
     project's own; standard format and colour-space names are cited nominatively only.
     This project is not affiliated with, endorsed by, or authorised by any vendor.
     If you believe something here is misused, open an issue and it will be reworded
     or removed once verified.</span></p>
    </article>
  </div>
</section>"""

    body = hero + steps + """
<section class="ops" id="ops">
  <h2>{n}</h2>
  <p class="section-lede"><span class="l-zh">按「找算子时的念头」分了九组，和 GIMP 菜单里的分组一致——
     七个色阶收在 Levels 一级目录里，分量家族收在 Component 一级目录里，
     锐化 / 杂色 / 扭曲三组在 2026-11 补齐。
     点任一算子进去看算法、参数与实测误差。</span><span class="l-en">Nine groups organised by the question you ask when hunting for an operator,
     matching the GIMP menu grouping — the levels family and the component family
     each sit in their own top-level submenu, and Sharpen / Noise / Distort joined
     them in November 2026. Open any operator for its algorithm, parameters and
     measured error.</span></p>
{by_g}
</section>""".format(n=t("%d 个算子" % n_live, "%d operators" % n_live), by_g=by_g) \
        + download + provenance

    return page("gegl-color-ops · GIMP 3 色彩算子集", body,
                desc="%d 个 GEGL 色彩算子，供 GIMP 3 使用：色阶、色彩平衡、自然饱和度、"
                     "白平衡、通道混合、蒙版。免编译包直接下载。" % n_live,
                titles=("gegl-color-ops · GIMP 3 色彩算子集",
                        "gegl-color-ops · colour operators for GIMP 3"))


def build_ops_index(ops, version):
    """算子清单：整页双语，表格每个单元格都过 t()。

    这页此前只有中文，EN 模式下点「Operators」会掉进一页纯中文还没有切换按钮，
    是整站语言切换最大的一个断点。
    """
    n_live = sum(1 for o in ops if not o.get("deprecated"))
    n_dep = len(ops) - n_live
    rows = []
    for g in SMG.GROUPS:
        members = [o for o in ops if o["group"] == g]
        if not members:
            continue
        # 分组说明原先整个塞在 <h2> 里，标题被撑成两行大字，读起来像口号；
        # 标题只留标签，说明单独一行。
        rows.append('<h2 id="g-%s"><span class="tag t-%s">%s</span></h2>'
                    % (g, g.lower(), t(GROUP_ZH[g][1], GROUP_ZH[g][0])))
        rows.append('<p class="group-desc">%s</p>'
                    % t(GROUP_DESC[g], GROUP_DESC_EN[g]))
        rows.append('<div class="table-wrap"><table class="op-table">')
        rows.append("<thead><tr><th>%s</th><th>GEGL id</th><th>%s</th>"
                    "<th>%s</th></tr></thead><tbody>"
                    % (t("菜单名", "Menu name"), t("类型", "Type"),
                       t("做什么", "What it does")))
        for o in members:
            off = (" " + off_badge(o) + warn_badge(o) + wip_badge(o)) \
                if (o["disabled"] or o["discouraged"] or o["wip"]) else ""
            rows.append('<tr><td><a href="ops/%s.html"><b>%s</b></a>%s</td>'
                        '<td><code>%s</code></td><td class="nowrap">%s</td><td>%s</td></tr>'
                        % (o["dir"],
                           t(html.escape(o["menu"]), html.escape(en_name(o))),
                           off, html.escape(o["id"]),
                           t(html.escape(o["type"]),
                             html.escape(TYPE_EN.get(o["type"], o["type"]))),
                           t(inline(short(o["purpose_zh"], 70)),
                             inline(short(en_blurb(o), 70)))))
        rows.append("</tbody></table></div>")

    dep_zh = ("其中 %d 个已废弃，只作存档、不提供下载。" % n_dep) if n_dep else ""
    dep_en = ("%d of them are retired: archive only, no download." % n_dep) if n_dep else ""
    body = """<section class="page-head">
  <p class="eyebrow"><a href="index.html">{home}</a> / {ops}</p>
  <h1>{n}</h1>
  <p class="lede">{lede}{dep}</p>
</section>
<section class="prose wide">
{rows}
</section>""".format(home=t("首页", "Home"), ops=t("算子清单", "Operators"),
                       n=t("%d 个算子" % n_live, "%d operators" % n_live),
                       lede=t("按 GIMP 菜单里的分组排列。点名字进算法说明。",
                              "Grouped the way the GIMP menu is. Open a name for the "
                              "algorithm notes."),
                       dep=t(dep_zh, dep_en) if (dep_zh or dep_en) else "",
                       rows="\n".join(rows))
    return page("算子清单 · gegl-color-ops", body,
                desc="全部算子的清单与一句话说明",
                titles=("算子清单 · gegl-color-ops", "Operators · gegl-color-ops"),
                desc_en="Every operator with a one-line description: levels, component "
                        "pairs, tone, colour, blend and mask.")


def build_menu_map(ops, version):
    """菜单结构图（网页版）：17 个一级组、35 对子菜单，每个叶子都链到文档页。

    数据来自 tools/menu_map.py（与 tools/check_menu.py 的配对校验共用），
    所以改了菜单结构只要那边通过自检，这页的链接就不会落到 404 上。
    视觉沿用「成对子菜单」海报：虚线框里 UI / OP 两行，平铺项是彩色小标签；
    区别是网页上每一项都是 <a>，加顶部搜索与分组跳转，窄屏自动单列。
    """
    def esc(s, quote=True):
        return html.escape(s, quote=quote)

    def ds(*parts):
        return esc(" ".join(str(p) for p in parts if p).lower(), quote=True)

    def chip_html(lf):
        return ('<a class="mm-leaf mm-%s" href="%s" data-s="%s">%s</a>'
                % (lf["kind"], esc(lf["href"]),
                   ds(lf["zh"], lf["en"], lf["href"],
                      lf.get("proc", ""), lf.get("dir", "")),
                   t(esc(lf["zh"]), esc(lf["en"]))))

    def row_html(kind, lf, pair):
        parts = [lf["zh"], lf["en"], lf["href"], lf.get("proc", ""),
                 lf.get("dir", ""), pair["zh"], pair["en"]]
        return ('<a class="mm-row" href="%s" data-s="%s"><span class="mm-tag %s">%s</span>'
                '<span class="mm-txt">%s</span></a>'
                % (esc(lf["href"]), ds(*parts), kind,
                   "UI" if kind == "ui" else "OP",
                   t(esc(lf["zh"]), esc(lf["en"]))))

    def pair_html(it):
        rows = [row_html("ui", lf, it) for lf in it["ui"]]
        rows += [row_html("op", lf, it) for lf in it["op"]]
        names = [it["zh"], it["en"]]
        for lf in it["ui"] + it["op"]:
            names += [lf["zh"], lf["en"]]
        return ('<div class="mm-pair" data-s="%s"><div class="mm-pname">'
                '<span class="mm-caret">▸</span>%s</div>%s</div>'
                % (ds(*names), t(esc(it["zh"]), esc(it["en"])), "".join(rows)))

    def render_block(items):
        out, leaves, pairs = [], [], []

        def flush():
            if pairs:
                out.append('<div class="mm-pairs">%s</div>' % "".join(pairs))
                pairs.clear()
            if leaves:
                out.append('<div class="mm-flat">%s</div>' % "".join(leaves))
                leaves.clear()

        for it in items:
            k = it["kind"]
            if k in ("op", "plug"):
                if pairs:
                    flush()
                leaves.append(chip_html(it))
            elif k == "pair":
                if leaves:
                    flush()
                pairs.append(pair_html(it))
            elif k == "cat":
                flush()
                out.append('<div class="mm-sub"><div class="mm-cat"><b>%s</b>'
                           '<small>%s</small></div>%s</div>'
                           % (t(esc(it["zh"]), esc(it["en"])),
                              t(esc(it["meta_zh"]), esc(it["meta_en"])),
                              render_block(it["items"])))
            elif k == "details":
                flush()
                out.append('<details class="mm-presets"><summary>'
                           '<span class="mm-caret">▸</span><b>%s</b><small>%s</small>'
                           '</summary><div class="mm-presets-body">%s</div></details>'
                           % (t(esc(it["zh"]), esc(it["en"])),
                              t(esc(it["meta_zh"]), esc(it["meta_en"])),
                              render_block(it["items"])))
        flush()
        return "".join(out)

    cards, jumps = [], []
    n_pairs = 0
    for g in MM.tree():
        np_, nf = MM.counts(g)
        n_pairs += np_
        gid = "mm-g-" + re.sub(r"[^a-z0-9]+", "-", g["name"].lower())
        if g.get("paired"):
            badge = '<span class="mm-badge paired">%s</span>' % t(
                "%d 对子菜单" % np_, "%d paired submenus" % np_)
        else:
            nc = sum(1 for it in g["items"] if it["kind"] in ("cat", "details"))
            if nc:
                # 未配对但有分类子目录（Convert 按起点、Retouch 的磨皮工具 / Classic）
                badge = '<span class="mm-badge">%s</span>' % t(
                    "%d 个子菜单 · %d 项" % (nc, nf),
                    "%d submenus · %d items" % (nc, nf))
            else:
                badge = '<span class="mm-badge">%s</span>' % t(
                    "保持平铺 · %d 项" % nf, "Flat · %d items" % nf)
        if g.get("subgrid"):
            # Curves：7 个色彩空间各占一块，两列排；Presets 的 <details> 单独一行
            cats = [it for it in g["items"] if it["kind"] == "cat"]
            rest = [it for it in g["items"] if it["kind"] != "cat"]
            sub = "".join(
                '<div class="mm-sub"><div class="mm-cat"><b>%s</b><small>%s</small></div>%s</div>'
                % (t(esc(it["zh"]), esc(it["en"])),
                   t(esc(it["meta_zh"]), esc(it["meta_en"])),
                   render_block(it["items"])) for it in cats)
            body = '<div class="mm-subgrid">%s</div>%s' % (sub, render_block(rest))
        else:
            body = render_block(g["items"])
        cards.append('<section class="mm-card" id="%s" data-group="%s">'
                     '<div class="mm-chead"><h2>%s</h2>%s</div>%s</section>'
                     % (gid, esc(g["name"]), t(esc(g["name"]), esc(g["en"])),
                        badge, body))
        jumps.append('<a href="#%s"%s>%s</a>'
                     % (gid, ' class="pair"' if g.get("paired") else "",
                        t(esc(g["name"]), esc(g["en"]))))

    leaves = list(MM.iter_leaves())
    n_groups = len(MM.tree())
    n_ops = sum(1 for lf in leaves if lf["kind"] == "op")
    n_plug = sum(1 for lf in leaves if lf["kind"] == "plug")

    legend = ("<div class=\"mm-legend\">"
              "<span class=\"mm-lg\"><span class=\"mm-tag ui\">UI</span>%s</span>"
              "<span class=\"mm-lg\"><span class=\"mm-tag op\">OP</span>%s</span>"
              "<span class=\"mm-lg\"><span class=\"mm-dash\"></span>%s</span>"
              "<span class=\"mm-lg\"><span class=\"mm-dot op\"></span><span class=\"mm-dot pl\"></span>%s</span>"
              "<span class=\"mm-lg mm-lg-muted\">%s</span>"
              "</div>" % (
                  t("Python 界面插件", "Python UI plug-in"),
                  t("它驱动的 GEGL 算子", "the GEGL operator it drives"),
                  t("新增的「工具名」子菜单 —— 打开就是一对",
                    "new tool-name submenu — opens as a pair"),
                  t("没有配对的算子 / 单插件，保持平铺",
                    "unpaired operators / single plug-ins stay flat"),
                  t("每一项都可点进文档页", "every entry links to its docs"),
              ))

    script = """<script>
(function () {
  var q = document.getElementById("mm-q");
  if (!q) return;
  var hint = document.getElementById("mm-hint");
  var details = [].slice.call(document.querySelectorAll(".mm-presets"));
  var leaves = [].slice.call(document.querySelectorAll(".mm-card a.mm-leaf, .mm-card a.mm-row"));
  var boxes = [].slice.call(document.querySelectorAll(".mm-card, .mm-flat, .mm-pair, .mm-sub, .mm-presets"));
  var total = leaves.length;
  function show(el, on) { el.classList.toggle("mm-hide", !on); }
  function apply() {
    var v = (q.value || "").trim().toLowerCase();
    if (!v) {
      for (var i = 0; i < leaves.length; i++) show(leaves[i], true);
      for (var j = 0; j < boxes.length; j++) show(boxes[j], true);
      for (var d = 0; d < details.length; d++) details[d].open = false;
      hint.textContent = "";
      return;
    }
    var hits = 0;
    for (var i = 0; i < leaves.length; i++) {
      var hit = leaves[i].getAttribute("data-s").indexOf(v) >= 0;
      if (hit) hits++;
      show(leaves[i], hit);
    }
    for (var j = 0; j < boxes.length; j++) {
      show(boxes[j], !!boxes[j].querySelector("a.mm-leaf:not(.mm-hide), a.mm-row:not(.mm-hide)"));
    }
    for (var d = 0; d < details.length; d++)
      details[d].open = !!details[d].querySelector("a.mm-leaf:not(.mm-hide)");
    hint.textContent = hits + " / " + total;
  }
  q.addEventListener("input", apply);
  q.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { q.value = ""; apply(); q.blur(); }
  });
  document.addEventListener("keydown", function (e) {
    var tag = (document.activeElement && document.activeElement.tagName) || "";
    if (e.key === "/" && document.activeElement !== q && !/INPUT|TEXTAREA|SELECT/.test(tag)) {
      e.preventDefault();
      q.focus();
    }
  });
})();
</script>"""

    body = """<section class="page-head">
  <p class="eyebrow"><a href="index.html">{home}</a> / {menu}</p>
  <h1>{h1}</h1>
  <p class="lede">{lede}</p>
  <ul class="facts">
    <li><b>{n_groups}</b>{f1}</li>
    <li><b>{n_pairs}</b>{f2}</li>
    <li><b>{n_ops}</b>{f3}</li>
    <li><b>{n_plug}</b>{f4}</li>
  </ul>
</section>
<div class="mm-toolbar">
  <label class="mm-search"><span class="mm-q-ico" aria-hidden="true"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><line x1="16" y1="16" x2="21" y2="21"/></svg></span>
    <input id="mm-q" type="search" placeholder="筛选 / Filter…" autocomplete="off" aria-label="筛选菜单项 / Filter menu">
  </label>
  <span class="mm-hint" id="mm-hint" aria-live="polite"></span>
  {legend}
</div>
<nav class="mm-jump" aria-label="跳转到分组 / Jump to a group">{jumps}</nav>
<div class="mm-groups">
{cards}
</div>
{script}""".format(
        home=t("首页", "Home"), menu=t("菜单结构图", "Menu map"),
        h1=t("菜单结构图", "Menu map"),
        lede=t("GIMP 菜单栏 <b>SuperMrWang</b> 下的全部条目，按 2026-12 的成对子菜单重构排。"
               "带界面的 Python 插件和它驱动的 GEGL 算子收进同一个「工具名」子菜单，"
               "打开就是一对；没有配对的保持平铺。<b>点任何一项直接进它的文档页</b>，"
               "顶部可以搜索或按分组跳转。",
               "Every entry under <b>SuperMrWang</b> in the GIMP menu bar, laid out the "
               "way the December 2026 pairing put it. Each Python plug-in with a UI and "
               "the GEGL operator it drives now share one tool-name submenu, so opening "
               "it gives you a pair; everything unpaired stays flat. <b>Every entry links "
               "to its docs page</b> — use the search box or the group chips above."),
        f1=t(" 个一级分组", " top-level groups"),
        f2=t(" 对子菜单", " paired submenus"),
        f3=t(" 个 GEGL 算子", " GEGL operators"),
        f4=t(" 个插件入口", " plug-in entries"),
        legend=legend,
        jumps="".join(jumps),
        cards="".join(cards),
        script=script,
        n_groups=n_groups, n_pairs=n_pairs, n_ops=n_ops, n_plug=n_plug,
    )
    return page("菜单结构图 · gegl-color-ops", body,
                desc="SuperMrWang 的 GIMP 菜单结构：17 个分组、35 对 UI 插件 + 算子子菜单，每个条目都链到文档",
                titles=("菜单结构图 · gegl-color-ops", "Menu map · gegl-color-ops"),
                desc_en="The SuperMrWang GIMP menu map: 17 groups, 35 paired UI plug-in + "
                        "operator submenus, every entry linked to its docs page.",
                body_class="menu-map")


def split_legacy_intro(md):
    """把 README 里的「旧版插件文档」切出来。

    ops/ 下有九个 README 还带着最初作为独立插件时的说明：编译命令按旧目录结构写、
    菜单路径带 WB 后缀、全文没有一句算法。这些内容与现在的算子对不上，直接铺在
    页面上只会误导。切出来单放进 <details> 折叠，正文只留当前说明。

    旧文档的边界很规整：正文是 `## English` → `## 中文` 这一段双语安装说明；
    它前面紧邻的「本文件是该滤镜的原始说明文档」提示与 `# GEGL_GIMP_PLUGIN_*`
    标题也算旧文档。有些 README（xyz-multiply / hsl-bands）在提示之后还写了当前
    实现说明，所以不能简单地「从文件头切到文件尾」。

    返回 (正文 md, 旧文档 md 或 None)。
    """
    m_en = re.search(r"^##\s+English\s*$", md, re.M)
    if not m_en:
        return md, None

    # 起点：English 之前紧邻的一串「提示 / GEGL_GIMP_PLUGIN 标题 / 图片 / 分隔线」
    # 算旧文档；遇到别的行（正文、其它引用块、代码块）就停 —— hsl-bands 的
    # 实现说明、xyz-multiply 的整段当前文档都紧在 English 前面，不能一起折叠。
    _LEAD = (r"(?:[ \t]*\n"
             r"|!\[[^\]]*\]\([^)]*\)[ \t]*\n"
             r"|#\s+GEGL_GIMP_PLUGIN_[^\n]*\n"
             r"|---[ \t]*\n"
             r"|>\s*本文件是该滤镜的(?:原始)?说明文档[^\n]*\n(?:>[^\n]*\n)*)*")
    m_lead = re.search(r"(?:\A|\n)(" + _LEAD + r")\Z", md[:m_en.start()])
    start = len(md[:m_en.start()]) if not m_lead else m_en.start() - len(m_lead.group(1))

    # 终点：《## 中文》那一节的末尾（其后第一个二级标题，或文件结束）
    base = m_en.end()
    zh = re.search(r"^##\s+中文\s*$", md[base:], re.M)
    if zh:
        base += zh.end()
    nxt = re.search(r"^##\s+", md[base:], re.M)
    end = base + nxt.start() if nxt else len(md)

    # 只有真的是旧插件文档才折成「原始介绍」；有的 README 的 English 段是当前
    # 说明的正经翻译（color-balance 的英文里还带着算法），那该走 en-block，
    # 不能贴上「已过时」的标签。判据：旧文档是「English + 中文」双语的安装说明。
    region = md[m_en.start():end]
    lead = md[start:m_en.start()]
    if not (re.search(r"^##\s+中文\s*$", region, re.M) and
            ("build_linux.sh" in region or "How to Open the Plugin" in region)):
        return md, None

    legacy = md[start:end]
    tail = re.sub(r"\A\s*---[ \t]*\n", "", md[end:])
    head = md[:start]
    legacy = re.sub(r"\n+---[ \t]*\s*$", "", legacy.rstrip("\n")).strip("\n")

    return (head + "\n\n" + tail).strip("\n"), (legacy or None)


_EN_CACHE = {}


def _cap(s):
    """英文 blurb 原稿多以「the classic editor's …」开头，单独当 lede / 卡片文案时
    需要句首大写；只动第一个字母，中英文都安全。"""
    return (s[:1].upper() + s[1:]) if s[:1].islower() else s


def load_en(op):
    """读 tools/site/en/<dir>.md：front matter 给 name / blurb，其后是正文 md。

    英文版按整页切换，所以单独放文件，而不是塞进 README —— README 是给仓库读者
    看的双语安装说明，跟这里的「当前算法说明」不是一回事。
    """
    d = op["dir"]
    if d in _EN_CACHE:
        return _EN_CACHE[d]
    p = os.path.join(EN_DIR, d + ".md")
    ent = None
    if os.path.exists(p):
        txt = open(p, encoding="utf-8").read().replace("\r\n", "\n")
        meta, body = {}, txt
        m = re.match(r"\A---\n(.*?)\n---\n", txt, re.S)
        if m:
            for line in m.group(1).split("\n"):
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip()
            body = txt[m.end():]
        ent = {"name": meta.get("name") or op["menu"],
               "blurb": _cap(meta.get("blurb") or ""),
               "md": body.strip("\n")}
    _EN_CACHE[d] = ent
    return ent


def en_name(op):
    e = load_en(op)
    return e["name"] if e else op["menu"]


def split_legacy_bilingual(md):
    """旧文档是「## English … ## 中文 …」双语的，按语言切成两份各自折叠。"""
    m = re.search(r"^##\s+中文\s*$", md, re.M)
    if not m:
        return md.strip("\n"), ""
    en = md[:m.start()]
    zh = md[m.end():]
    en = re.sub(r"^##\s+English\s*$\n?", "", en, flags=re.M)
    # 开头那两行中文提示（「构建命令按旧目录结构书写」）只对中文读者有意义
    en = re.sub(r"^>[^\n]*\n", "", en, flags=re.M)
    return zh.strip("\n"), en.strip("\n")


TYPE_EN = {
    "逐像素": "per-pixel",
    "整块区域": "area",
    "邻域区域": "neighbourhood",
    "双输入 · 逐像素": "two inputs · per-pixel",
    "双输入": "two inputs",
    "生成器": "generator",
}


def download_html(op, lang):
    en = lang == "en"
    if op.get("deprecated"):
        if en:
            return """<div class="op-dl">
  <div>
    <h3>Retired — no download</h3>
    <p>This operator is no longer compiled or shipped. For per-channel grading use
       the <a href="hsl-levels.html">HSL</a>, <a href="hsb-levels.html">HSB</a>,
       <a href="lch-levels.html">LCh</a>, <a href="cmyk-levels.html">CMYK</a> and
       <a href="hsi-levels.html">HSI</a> levels instead — one step, no
       decompose-then-encode round trip. The source stays in
       <code>ops/gray-to-component/</code>; the reason is in the
       <code>.disabled</code> file there.</p>
  </div>
</div>"""
        return """<div class="op-dl">
  <div>
    <h3>已废弃，不提供下载</h3>
    <p>这个算子不再编译，也不再进安装包。分量调色改用
       <a href="hsl-levels.html">HSL</a>、<a href="hsb-levels.html">HSB</a>、
       <a href="lch-levels.html">LCh</a>、<a href="cmyk-levels.html">CMYK</a>、
       <a href="hsi-levels.html">HSI</a> 色阶，一步调完，不用先分解再编码。
       源码仍保留在仓库 <code>ops/gray-to-component/</code>，废弃原因见那里的
       <code>.disabled</code>。</p>
  </div>
</div>"""

    f = op["module"]
    lines, btns = [], []
    if op["has_dll"]:
        if en:
            lines.append('Windows module <code>%s.dll</code>, drop it into '
                         '<code>%%LOCALAPPDATA%%\\gegl-0.4\\plug-ins</code>' % f)
        else:
            lines.append('Windows 模块 <code>%s.dll</code>，放进 '
                         '<code>%%LOCALAPPDATA%%\\gegl-0.4\\plug-ins</code>' % f)
        btns.append('<a class="btn" href="%s/%s.dll">%s %s.dll'
                    '<span class="size">Windows x64</span></a>'
                    % (RAW, f, "Download" if en else "下载", f))
    if op["has_so"]:
        if en:
            lines.append('Linux module <code>%s.so</code>, drop it into '
                         '<code>~/.local/share/gegl-0.4/plug-ins</code>' % f)
        else:
            lines.append('Linux 模块 <code>%s.so</code>，放进 '
                         '<code>~/.local/share/gegl-0.4/plug-ins</code>' % f)
        btns.append('<a class="btn ghost" href="%s/%s.so">%s %s.so'
                    '<span class="size">Linux x86_64</span></a>'
                    % (LIN_RAW, f, "Download" if en else "下载", f))
    if op["has_dylib"]:
        if en:
            lines.append('macOS module <code>%s.dylib</code>, drop it into '
                         '<code>~/Library/Application Support/gegl-0.4/plug-ins</code>' % f)
        else:
            lines.append('macOS 模块 <code>%s.dylib</code>，放进 '
                         '<code>~/Library/Application Support/gegl-0.4/plug-ins</code>' % f)
        btns.append('<a class="btn ghost" href="%s/%s.dylib">%s %s.dylib'
                    '<span class="size">macOS arm64</span></a>'
                    % (MAC_RAW, f, "Download" if en else "下载", f))
    if not lines:
        lines.append('This module is not in the prebuilt bundle yet — build it with '
                     '<code>./build.sh</code>' if en else
                     '这一版还没把这个模块打进预编译包，可以 <code>./build.sh</code> 自己编一个')
    if en:
        head = "Just this one"
        tail = ('%s, then restart GIMP. Every module here is a standalone GEGL '
                'module: it links only against the GEGL and babl that ship with '
                'GIMP, never against another module of this project, so one '
                'download is all it needs. The full bundle is on the '
                '<a href="../index.html#download">download page</a>.') % "; ".join(lines)
    else:
        head = "只要这一个"
        tail = ('%s，然后重启 GIMP。这里的每个模块都是独立的 GEGL 模块，只链接 GIMP '
                '自带的 GEGL 与 babl，不依赖本项目里的其它模块——下这一个就够用，'
                '不会缺东西。要一次装齐，用'
                '<a href="../index.html#download">整包</a>。') % "；".join(lines)
    return """<div class="op-dl">
  <div>
    <h3>%s</h3>
    <p>%s</p>
  </div>
  <div class="btns">%s</div>
</div>""" % (head, tail, "".join(btns))


def pager_html(op, lang):
    en = lang == "en"
    nav = ['<nav class="pager">']
    if op["prev"]:
        nav.append('<a class="prev" href="%s.html"><span>%s</span>%s</a>'
                   % (op["prev"]["dir"], "Previous" if en else "上一个",
                      html.escape(en_name(op["prev"]) if en else op["prev"]["menu"])))
    else:
        nav.append("<span></span>")
    if op["next"]:
        nav.append('<a class="next" href="%s.html"><span>%s</span>%s</a>'
                   % (op["next"]["dir"], "Next" if en else "下一个",
                      html.escape(en_name(op["next"]) if en else op["next"]["menu"])))
    nav.append("</nav>")
    return "".join(nav)


_SHOTS = {}


def shots():
    """算子对比图每张的参数说明，由 tools/make_op_shots.py 写到 site/shots.json。

    参数只在生成脚本里写一次，页面从这儿读 —— 免得改了参数表忘了改文案。
    """
    if not _SHOTS:
        path = os.path.join(SRC, "shots.json")
        try:
            with open(path, encoding="utf-8") as fh:
                _SHOTS.update(json.load(fh))
        except Exception:
            pass
    return _SHOTS


_PLUGIN_SHOTS = {}


def plugin_shots():
    """插件页那张「真实对话框」截图的说明，由 tools/make_plugin_shots*.py 写到
    site/plugin_shots.json。同样只写一次，页面读。"""
    if not _PLUGIN_SHOTS:
        path = os.path.join(SRC, "plugin_shots.json")
        try:
            with open(path, encoding="utf-8") as fh:
                _PLUGIN_SHOTS.update(json.load(fh))
        except Exception:
            pass
    return _PLUGIN_SHOTS


def build_article(op, version):
    md = open(op["readme"], encoding="utf-8").read()
    en = load_en(op)
    md, legacy_md = split_legacy_intro(md)
    if en:
        md = strip_en_sections(md)
        md = strip_en_blocks(md)
    # 去掉 README 自带的标题和「本文件是说明文档」的提示，页面头部自己给。
    # 这两样有时夹在当前说明前面（hsl-bands），所以按行清，不限定在文件头。
    md = re.sub(r"^>\s*本文件是该滤镜的(?:原始)?说明文档[^\n]*\n"
                r"(?:>\s*统一构建方式[^\n]*\n)?\s*", "", md, flags=re.M)
    md = re.sub(r"^#\s+GEGL_GIMP_PLUGIN_[^\n]*\n+", "", md, flags=re.M)
    md = re.sub(r"\A\s*#\s+[^\n]*\n+", "", md)
    md = re.sub(r"\A\s*!\[[^\]]*\]\([^)]*\)\s*\n+", "", md)
    # 「不推荐使用」的提示由模板在页头渲染，正文开头的同一条 blockquote 去掉，别重复
    md = re.sub(r"\A\s*>\s*\*\*不推荐[^\n]*\n(?:>[^\n]*\n)*\s*", "", md)

    # README 里的图片都写 `assets/xxx.png`；图片实际被拷到 assets/ops/<dir>/ 下，
    # 所以先把 assets/ 前缀去掉，再让转换器统一加前缀
    md = re.sub(r"\]\(assets/", "](", md)
    img_prefix = "../assets/ops/%s/" % op["dir"]

    # 老做法是把 README 末尾的 `## English` 折成一个 <details>；现在英文版是整页
    # 切换的，内容统一在 tools/site/en/<dir>.md。这里只摘掉那一段英文，后面若还有
    # 别的二级标题（color-balance 的「参考 / References」）要留着。
    m = re.search(r"^##\s+English\s*$", md, re.M)
    if m:
        nxt = re.search(r"^##\s+", md[m.end():], re.M)
        cut_end = m.end() + nxt.start() if nxt else len(md)
        md = md[:m.start()] + md[cut_end:]

    body_html, toc = convert(md, image_prefix=img_prefix,
                             link_base=REPO + "/blob/main/")
    body_html = body_html.replace('src="assets/', 'src="%s' % img_prefix)

    if en:
        en_html, en_toc = convert(en["md"], image_prefix=img_prefix,
                                  link_base=REPO + "/blob/main/")
        en_html = en_html.replace('src="assets/', 'src="%s' % img_prefix)
    else:
        en_html, en_toc = "", []

    legacy_zh, legacy_en = (None, None)
    if legacy_md:
        legacy_zh, legacy_en = split_legacy_bilingual(legacy_md)

    def legacy_details(lang):
        src = legacy_zh if lang == "zh" else legacy_en
        if not src:
            return ""
        # 旧文档里的图片也写 `assets/xxx.png`，和正文一样先剥前缀，否则
        # image_prefix 会拼成 assets/ops/<dir>/assets/xxx.png（死链）。
        src = re.sub(r"\]\(assets/", "](", src)
        h, _ = convert(src, image_prefix=img_prefix,
                       link_base=REPO + "/blob/main/")
        h = h.replace('src="assets/', 'src="%s' % img_prefix)
        summary = ('原始介绍<span class="muted">（这个滤镜作为独立插件时的旧文档：'
                   '编译命令按旧目录结构书写，菜单路径也已改名；算法说明以本页上方为准）'
                   '</span>' if lang == "zh" else
                   'Original plugin docs<span class="muted"> — written when this was a '
                   'standalone plug-in: the build commands assume the old directory '
                   'layout and the menu paths have changed. The algorithm notes above '
                   'supersede it.</span>')
        return ('<details class="legacy-intro"><summary>%s</summary>%s</details>'
                % (summary, h))

    def toc_block(items, lang):
        if not items:
            return ""
        lis = "\n".join('<li class="l%d"><a href="#%s">%s</a></li>'
                        % (lv, anc, html.escape(tl)) for lv, anc, tl in items)
        return """<aside class="toc">
  <p class="toc-title">%s</p>
  <ul>%s</ul>
</aside>""" % ("On this page" if lang == "en" else "本页目录", lis)

    def head_block(lang):
        en_ = lang == "en"
        badges = (off_badge(op, "临时停用", "Temporarily disabled", lang)
                  + warn_badge(op, lang) + wip_badge(op, lang)) \
            if (op["disabled"] or op["discouraged"] or op["wip"]) else ""
        meta = """<div class="meta">
    <code>%s</code>
    <span class="tag t-%s">%s</span>
    <span>%s</span>%s
  </div>""" % (html.escape(op["id"]), op["group"].lower(),
              GROUP_ZH[op["group"]][0 if en_ else 1],
              TYPE_EN.get(op["type"], op["type"]) if en_ else html.escape(op["type"]),
              badges)
        if en_:
            eyebrow = ('<a href="../index.html">Home</a> / <a href="../ops.html">'
                       'Operators</a> / %s' % GROUP_ZH[op["group"]][0])
            name, blurb = en["name"], en.get("blurb") or ""
        else:
            eyebrow = ('<a href="../index.html">首页</a> / <a href="../ops.html">算子</a> / '
                       '%s' % GROUP_ZH[op["group"]][1])
            name, blurb = op["menu"], op["purpose_html"]
        return """<section class="page-head">
  <p class="eyebrow">%s</p>
  <h1>%s</h1>
  %s%s%s
  <p class="lede">%s</p>
</section>""" % (eyebrow, html.escape(name), meta, wip_note(op, lang),
                warn_en if en_ else warn_zh, blurb)

    def figure_html(lang):
        """页面顶部的效果对比图：左原图、右同一张测试卡的输出。

        图是 tools/make_op_shots.py 生成的，参数说明从 site/shots.json 读。
        没有图的算子（多输入、要坐标串的）就整块不出现，不留空框。
        """
        meta = shots().get(op["dir"])
        if not meta:
            return ""
        if not os.path.exists(os.path.join(op["assets"], "shot.png")):
            return ""
        if lang == "en":
            cap = ("Left: the shared test card. Right: the same card through "
                   "<code>%s</code> — %s." % (html.escape(op["id"]),
                                              meta.get("en", "")))
        else:
            cap = ("左：原图　右：同一张测试卡经 <code>%s</code> 处理后的输出"
                   " —— %s。" % (html.escape(op["id"]), meta.get("zh", "")))
        return """<figure class="shot">
  <img src="../assets/ops/%s/shot.png" width="950" height="323" loading="lazy"
       alt="%s">
  <figcaption>%s</figcaption>
</figure>
""" % (op["dir"], "原图 / 结果 · original / result", cap)

    def one_lang(lang):
        en_ = lang == "en"
        art = (en_html if en_ else body_html) + download_html(op, lang) \
            + pager_html(op, lang) + legacy_details(lang)
        # 插图放在两栏布局外面：塞进 prose 只有 736 px 宽，两格各 350，
        # Original / Result 的小字就糊了。全宽给到 950，正好是图的原尺寸。
        return """%s%s<div class="article-layout">
  <article class="prose">
%s
  </article>
  %s
</div>""" % (head_block(lang), figure_html(lang), art,
              toc_block(en_toc if en_ else toc, lang))

    if op.get("deprecated"):
        warn_zh = ('\n  <p class="dep-note"><b>已废弃</b>　本算子不再编译、不进安装包，'
                   '本页仅作存档。现在每个色彩模式都有自己的分量色阶，不需要「灰度 → '
                   '彩色编码 → 混合模式」这套三步走。</p>')
        warn_en = ('\n  <p class="dep-note"><b>Retired</b> — no longer built or shipped; '
                   'this page is an archive. Every colour model now has its own component '
                   'levels, so the old decompose → colour-encode → blend-mode route is '
                   'obsolete.</p>')
    elif op.get("discouraged"):
        warn_zh = ('\n  <p class="slow-note"><b>不推荐日常使用</b>　邻域双边加 4 次高斯，'
                   '半径 30 时每像素约 1.4 µs：2048×1536 默认参数净耗时 0.7 s、含解码 '
                   '2.1 s，在 GIMP 里拖一次滑杆就重算一遍整图。整体明暗改用 '
                   '<a href="levels.html">色阶</a> / <a href="lab-levels.html">LAB 色阶</a>；'
                   '确实需要「周围亮就少提」的局部行为再回来用它，半径压到 10–15 会快很多。'
                   '详见 <code>ops/shadows-highlights/.discouraged</code>。</p>')
        warn_en = ('\n  <p class="slow-note"><b>Not recommended for daily use</b> — '
                   'bilateral over four Gaussian passes costs about 1.4 µs per pixel at '
                   'radius 30: 0.7 s for a 2048×1536 image at defaults, 2.1 s including '
                   'decode, and every slider drag in GIMP recomputes the whole image. For '
                   'overall brightness use <a href="levels.html">Levels</a> / '
                   '<a href="lab-levels.html">LAB Levels</a>; come back here only when you '
                   'need the local “lift less where the surroundings are bright” '
                   'behaviour, and drop the radius to 10–15 for a big speedup. See '
                   '<code>ops/shadows-highlights/.discouraged</code>.</p>')
    else:
        warn_zh = warn_en = ""

    if en:
        body = ('<div class="l-zh">%s</div>\n<div class="l-en">%s</div>'
                % (one_lang("zh"), one_lang("en")))
        titles = ("%s · gegl-color-ops" % op["menu"],
                  "%s · gegl-color-ops" % en["name"])
    else:
        body = one_lang("zh")
        titles = None

    title = "%s · %s" % (op["menu"], "gegl-color-ops")
    return page(title, body, root="../", desc=op["purpose_text"][:120], titles=titles,
                math=True, body_class="article")


# --------------------------------------------------------------------------
# 博客：正文是长文，不放 README —— README 是算子参考，博客讲的是「为什么」
# 中文源在 tools/site/blog/<slug>.md，英文源在 tools/site/en/blog/<slug>.md，
# 两边同名，front matter 给 title / date / lede / tags。
# --------------------------------------------------------------------------

BLOG_DIR = os.path.join(SRC, "blog")
BLOG_EN_DIR = os.path.join(EN_DIR, "blog")


def _front_matter(path):
    txt = open(path, encoding="utf-8").read().replace("\r\n", "\n")
    meta, body = {}, txt
    m = re.match(r"\A---\n(.*?)\n---\n", txt, re.S)
    if m:
        for line in m.group(1).split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = v.strip()
        body = txt[m.end():]
    return meta, body.strip("\n")


def _read_minutes(md):
    """粗估阅读时间：中文按 420 字/分，英文单词按 220 词/分。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", md))
    words = len(re.findall(r"[A-Za-z][A-Za-z'-]+", md)) / 2.2
    return max(1, int(round(cjk / 420.0 + words / 220.0)))


def load_posts():
    posts = []
    if not os.path.isdir(BLOG_DIR):
        return posts
    for f in sorted(os.listdir(BLOG_DIR)):
        if not f.endswith(".md"):
            continue
        slug = f[:-3]
        zh, zh_md = _front_matter(os.path.join(BLOG_DIR, f))
        en_path = os.path.join(BLOG_EN_DIR, f)
        en, en_md = (_front_matter(en_path) if os.path.exists(en_path)
                     else ({}, ""))
        date = zh.get("date") or "2026-11-01"
        posts.append({
            "slug": slug,
            "date": date,
            "date_h": date.replace("-", "."),
            "title_zh": zh.get("title") or slug,
            "title_en": en.get("title") or zh.get("title") or slug,
            "lede_zh": zh.get("lede") or "",
            "lede_en": en.get("lede") or zh.get("lede") or "",
            "tags_zh": [s.strip() for s in (zh.get("tags") or "").split(",") if s.strip()],
            "tags_en": [s.strip() for s in (en.get("tags") or zh.get("tags") or "").split(",") if s.strip()],
            "md_zh": zh_md,
            "md_en": en_md,
            "cover": zh.get("cover") or en.get("cover") or "",
            "min_zh": _read_minutes(zh_md),
            "min_en": _read_minutes(en_md or zh_md),
        })
    posts.sort(key=lambda p: (p["date"], p["slug"]), reverse=True)
    return posts


def _post_tags(post, lang):
    names = post["tags_en"] if lang == "en" else post["tags_zh"]
    return "".join('<span class="tag">%s</span>' % html.escape(s) for s in names)


def build_post(post, prev=None, nxt=None):
    zh_html, zh_toc = convert(post["md_zh"])
    en_html, en_toc = (convert(post["md_en"]) if post["md_en"] else ("", []))

    def toc_block(items, lang):
        if not items:
            return ""
        lis = "\n".join('<li class="l%d"><a href="#%s">%s</a></li>'
                        % (lv, anc, html.escape(tl)) for lv, anc, tl in items)
        return """<aside class="toc">
  <p class="toc-title">%s</p>
  <ul>%s</ul>
</aside>""" % ("On this page" if lang == "en" else "本页目录", lis)

    def jump_block(items, lang):
        """标题下面那条「速览」胶囊。

        目录（.toc）在 1040px 以下会被 CSS 收掉，窄窗口 / 手机就完全没法跳转；
        这条胶囊在所有宽度都显示，是那些尺寸下唯一的分节入口。标签要短：
        原文标题带「二、」和「，后半句」，直接用会撑成两行。
        """
        top = [it for it in items if it[0] == 2]
        if len(top) < 2:
            return ""
        links = []
        for _lv, anc, tl in top:
            label = re.sub(r"^[一二三四五六七八九十百]+、\s*", "", tl).strip()
            label = re.sub(r"^\d+[.、]\s*", "", label).strip()
            # 「路线①：Lab 色阶」→「① Lab 色阶」：八条挤一行，前缀太占地方
            label = re.sub(r"^路线\s*", "", label)
            label = re.sub(r"^([①②③④⑤⑥⑦⑧⑨⑩\d]+)\s*[：:]\s*", r"\1 ", label)
            # 副标题（「，…」或「——…」，英文用半角）一律砍掉：不砍的话各条
            # 长短不齐，一行里有的占两倍宽，看着像没做完
            label = re.split(r"[，,]\s*|\s*——\s*|\s+—\s+", label)[0].strip()
            # 中文一个字占两个西文字宽，同一个字符上限对英文太狠
            limit = 44 if sum(c.isascii() for c in label) > len(label) * 0.6 else 22
            if len(label) > limit:
                label = label[:limit - 1].rstrip() + "…"
            links.append('<a href="#%s">%s</a>' % (anc, html.escape(label)))
        return ('<nav class="jumpnav" aria-label="%s"><span class="jumpnav-label">%s</span>%s</nav>'
                % ("On this page" if lang == "en" else "本页速览",
                   "Jump to" if lang == "en" else "速览",
                   "".join(links)))

    def pager(lang):
        en_ = lang == "en"
        back = ('<a class="prev" href="../blog.html"><span>%s</span>%s</a>'
                % ("All posts" if en_ else "全部文章",
                   "Back to the blog" if en_ else "回到博客列表"))
        links = [back]
        if nxt:
            links.append('<a class="next" href="%s.html"><span>%s</span>%s</a>'
                         % (nxt["slug"], "Newer" if en_ else "较新",
                            html.escape(nxt["title_en"] if en_ else nxt["title_zh"])))
        return '<nav class="pager">%s</nav>' % "".join(links)

    def head_block(lang):
        en_ = lang == "en"
        title = post["title_en"] if en_ else post["title_zh"]
        lede = post["lede_en"] if en_ else post["lede_zh"]
        meta = """<div class="meta">
    <span class="post-date"><time datetime="%s">%s</time></span>
    <span>%s</span>%s
  </div>""" % (post["date"], post["date_h"],
              ("%d min read" % post["min_en"]) if en_ else
              ("约 %d 分钟" % post["min_zh"]),
              _post_tags(post, lang))
        eyebrow = ('<a href="../index.html">Home</a> / <a href="../blog.html">Blog</a>'
                   if en_ else
                   '<a href="../index.html">首页</a> / <a href="../blog.html">博客</a>')
        return """<section class="page-head">
  <p class="eyebrow">%s</p>
  <h1>%s</h1>
  %s
  <p class="lede">%s</p>
</section>""" % (eyebrow, html.escape(title), meta, lede)

    def one_lang(lang):
        en_ = lang == "en"
        art = (en_html if en_ else zh_html) + pager(lang)
        return """%s%s<div class="article-layout">
  <article class="prose">
%s
  </article>
  %s
</div>""" % (head_block(lang),
              jump_block(en_toc if en_ else zh_toc, lang),
              art, toc_block(en_toc if en_ else zh_toc, lang))

    body = ('<div class="l-zh">%s</div>\n<div class="l-en">%s</div>'
            % (one_lang("zh"), one_lang("en")))
    return page("%s · 博客" % post["title_zh"], body, root="../",
                desc=post["lede_zh"][:140], desc_en=post["lede_en"][:160],
                titles=("%s · gegl-color-ops 博客" % post["title_zh"],
                        "%s · gegl-color-ops blog" % post["title_en"]),
                math=True, body_class="article")


def build_blog(posts):
    rows = []
    for p in posts:
        thumb = ('<a class="post-thumb" href="blog/%s.html" aria-hidden="true" '
                 'tabindex="-1"><img src="%s" alt="" loading="lazy"></a>'
                 % (p["slug"], html.escape(p["cover"]))) if p["cover"] else ""
        rows.append("""  <article class="post-row{row_cls}">
    <div class="post-when">
      <time datetime="{date}">{date_h}</time>
      <span class="muted">{mins}</span>
    </div>
    <div class="post-body">
      <h2><a href="blog/{slug}.html">{title}</a></h2>
      <p class="lede">{lede}</p>
      <div class="post-tags"><span class="l-zh">{tags_zh}</span><span class="l-en">{tags_en}</span></div>
    </div>
    {thumb}
  </article>""".format(date=p["date"], date_h=p["date_h"],
                       mins=t("约 %d 分钟" % p["min_zh"], "%d min read" % p["min_en"]),
                       slug=p["slug"], thumb=thumb,
                       row_cls="" if thumb else " no-thumb",
                       title=t(html.escape(p["title_zh"]), html.escape(p["title_en"])),
                       lede=t(p["lede_zh"], p["lede_en"]),
                       tags_zh=_post_tags(p, "zh"), tags_en=_post_tags(p, "en")))

    hero = """<section class="hero blog-hero">
  <p class="eyebrow">NOTES</p>
  <h1><span class="l-zh">写代码的时候<br><span class="grad">顺手想明白的事</span></span><span class="l-en">The things we had to<br><span class="grad">work out properly</span></span></h1>
  <p class="lede"><span class="l-zh">算子页讲的是「参数是什么、误差多大」，这里讲「为什么最后这么写」：
     一个滤镜在目标软件里为什么让人别扭、公式在哪一步失真、哪一处看着能用其实一直在
     偷偷改画布。每篇都对着仓库里的实现和自检脚本写。</span><span class="l-en">The operator pages say what the parameters are and how large the error is.
     These posts are about why the code ended up the way it did: what makes a filter awkward
     in the reference editor, where the formula loses fidelity, and which part only looks
     correct while quietly moving the canvas. Each one is written against the implementation
     and the self-check scripts in the repository.</span></p>
  <p class="blog-meta"><span class="l-zh">共 %d 篇 · 中英双版</span><span class="l-en">%d posts, both languages</span></p>
</section>""" % (len(posts), len(posts))

    listing = """<section class="post-list">
%s
</section>""" % ("\n".join(rows) if rows else
                  '<p class="muted">%s</p>' % t("还没有文章。", "No posts yet."))

    return page("博客 · gegl-color-ops",
                hero + listing, desc="GEGL 算子背后的算法笔记：置换、锐化、杂色。",
                desc_en="Notes on the algorithms behind the operators: displacement, "
                        "sharpening, noise.",
                titles=("博客 · gegl-color-ops", "Blog · gegl-color-ops"))


def build_guide(version, stats):
    """安装与排错：整页双语。

    这页原来是纯中文硬编码，英文用户从下载页点「Install」会掉进一页中文。
    现在中英各一份正文，共用同一套 stats 数字。
    """
    n, l, m = stats["win_files"], stats["linux_files"], stats["mac_files"]
    if stats["linux_missing"]:
        miss = len(stats["linux_missing"])
        lm_zh = ("component 家族那 %d 个模块（hsv / hsl / lab / lch / hsi 各自的 dual 与 "
                 "compose，再加 gray-to-component）还没出包，可以 <code>./build.sh</code> "
                 "自己编" % miss)
        lm_en = ("the %d modules of the component family (dual and compose for hsv / hsl / "
                 "lab / lch / hsi, plus gray-to-component) are not in the bundle yet — "
                 "build them with <code>./build.sh</code>" % miss)
    else:
        lm_zh = "与 Windows 一致"
        lm_en = "same as Windows"

    # 平台齐全度：模板里别再写死「Windows / Linux」或具体模块数
    if n == l == m and m:
        mods_zh = "三个平台的包各 <b>%d 个模块齐全</b>" % n
        mods_en = "all three bundles ship <b>all %d modules</b>" % n
        dl_zh = "三个平台的全部模块"
        dl_en = "every module for all three platforms"
    elif n == l:
        mods_zh = ("Windows 与 Linux 的包各 <b>%d 个模块齐全</b>；macOS 产物还没合并进来，"
                   "可以从 Actions 取" % n)
        mods_en = ("the Windows and Linux bundles each ship <b>all %d modules</b>; the macOS "
                   "build is not merged yet — grab it from Actions" % n)
        dl_zh = "Windows 与 Linux 的全部模块"
        dl_en = "every module for Windows and Linux"
    else:
        mods_zh = "Windows 包 <b>%d 个模块齐全</b>；Linux 包 %d 个，%s" % (n, l, lm_zh)
        mods_en = ("the Windows bundle has <b>all %d modules</b>; the Linux bundle has "
                   "%d — %s" % (n, l, lm_en))
        dl_zh = "Windows 与 Linux 的全部模块"
        dl_en = "every module for Windows and Linux"

    zh = """<section class="page-head">
  <p class="eyebrow"><a href="index.html">首页</a> / 安装</p>
  <h1>安装与排错</h1>
  <p class="lede">没有安装程序，也没有注册表：把模块文件放进 GEGL 的插件目录，重启 GIMP 就完事。</p>
</section>
<article class="prose wide">
  <p class="note"><b>不想一个个挑？</b>首页那个
     <a href="index.html#download">一键下载全部</a> 就是{dl}
     加 {py} 个插件，一个包，解压后按系统挑目录。</p>
  <h2 id="req">环境要求</h2>
  <ul>
    <li><b>GIMP 3.x</b>（3.0 / 3.2 实测），自带 GEGL 0.4。</li>
    <li>Windows x64 用 <code>.dll</code>，Linux x86_64 用 <code>.so</code>，
        macOS arm64 用 <code>.dylib</code>；{mods}。</li>
    <li>不需要 Python 运行时——算子是 C 编译的 GEGL 模块。</li>
  </ul>

  <h2 id="install">安装</h2>
  <p>把压缩包解开，把里面的模块文件（<code>.dll</code> / <code>.so</code>）全部放进
     用户插件目录（目录不存在就新建）：</p>
  <div class="table-wrap"><table>
    <thead><tr><th>系统</th><th>目录</th></tr></thead>
    <tbody>
      <tr><td>Windows</td><td><code>%LOCALAPPDATA%\\gegl-0.4\\plug-ins</code></td></tr>
      <tr><td>Linux</td><td><code>~/.local/share/gegl-0.4/plug-ins</code></td></tr>
      <tr><td>macOS</td><td><code>~/Library/Application Support/gegl-0.4/plug-ins</code></td></tr>
    </tbody>
  </table></div>
  <p>然后<b>完全退出 GIMP 再打开</b>（不是关窗口）。模块只在启动时扫描一次。</p>
  <p>确认加载成功，可以在命令行问 GEGL：</p>
  <pre><code>gegl --info lb:hsl-levels</code></pre>
  <p>能打印出参数表就说明注册上了。GIMP 自带的 <code>gegl</code> 在安装目录的
     <code>bin/</code> 里，Windows 上通常是 <code>C:\\Program Files\\GIMP 3\\bin\\gegl.exe</code>。</p>

  <h3>别忘了包里那个 <code>locale</code> 目录</h3>
  <p>下载包里除了模块，还有 <code>locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code>——
     那就是中文语言包。解压时<b>连目录一起</b>放进 <code>gegl-0.4/plug-ins</code>，
     最终是 <code>plug-ins/locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code>。
     漏了它不会报错：算子照常工作，只是菜单名和参数说明回落到英文。</p>
  <p>Python 插件包同理：GIMP 的插件目录里除了 <code>.py</code>，还要有
     <code>_shared/</code>（翻译取值 <code>lb_i18n.py</code> + 参数对话框
     <code>lb_dialog.py</code>）和 <code>locale/</code>（语言包），
     即 <code>plug-ins/_shared/</code> 与 <code>plug-ins/locale/</code>。
     少了 <code>lb_dialog.py</code> 不会报错，但点菜单会直接用默认值跑、
     不弹参数框。</p>
  <p>只有 <b>AI 局部重绘</b>还要额外一样东西：本机的 ComfyUI。它的下载包里带
     <code>ai-setup/</code>，双击一次 <code>setup-ai.bat</code> 就把 ComfyUI、torch
     和一份底模装好（约 10 GB，无人值守）；之后在
     <a href="plugins/ai-inpaint.html">SuperMrWang → AI → AI Environment…</a>
     里点 Start ComfyUI。其余插件不需要它。</p>

  <h2 id="lang">界面语言</h2>
  <p>翻译跟着 <b>GIMP 的界面语言</b>走，不跟操作系统走：</p>
  <ul>
    <li><b>GIMP 3</b>：编辑 → 首选项 → 界面 → 语言，选「中文（简体）」，完全退出再打开。</li>
    <li>命令行验证：<code>LANG=en_US.UTF-8 gimp</code> 出英文、<code>LANG=zh_CN.UTF-8 gimp</code>
        出中文（Linux / macOS）；Windows 可以先 <code>set LANGUAGE=zh_CN</code> 再启动 GIMP。</li>
    <li>只想单独试一份语言包：<code>LB_LOCALEDIR=/path/to/locale gimp</code>。</li>
  </ul>
  <p>切完语言菜单名可能还停在旧语言：GIMP 把插件的菜单名缓存进 <code>pluginrc</code>，
     里面存的是<b>已经翻译好的字符串</b>，不带语言标记，所以切语言它不会自己失效。
     关掉 GIMP，删掉 <code>%APPDATA%\\GIMP\\3.x\\pluginrc</code>
     （Linux 是 <code>~/.config/GIMP/3.x/pluginrc</code>）再启动即可。
     算子那边不受影响——它们每次启动都重新取。</p>

  <h2 id="use">怎么用</h2>
  <p>菜单栏顶层多了 <code>SuperMrWang</code>（和「颜色」「图层」平级），算子按
     <b>Levels</b>（色阶家族）/ <b>Component</b>（dual + compose 与 gray-to-component）/
     <b>Tone</b> / <b>Color</b> / <b>Blend</b> / <b>Mask</b> 归组；Python 插件另占
     <b>Convert</b>（按起点分 Channel / Selection / Mask / Path / Layer：图层 → 选区 / 通道 / 拆分量等）、<b>Mask</b>（Alpha Curves、Color Range）、
     <b>Blend</b>（应用图像、计算）、<b>Retouch</b>（五个分量曲线 + 三个磨皮）。
     图层右键菜单用同一套 Convert / Mask / Retouch，只列对单层能用的。
     也可以在 <code>/</code>（搜索动作）里直接输算子名。</p>
  <p>绝大多数算子是 <b>Point</b> 或 <b>Filter</b> 类型，GIMP 会把它们当非破坏性 fx
     挂在图层上——参数随时能改，原像素不动。双输入算子（应用图像 / 计算）目前只能合并应用。</p>

  <h2 id="stack">同一图层有多条滤镜时，「以插件界面编辑」认哪一条</h2>
  <p>在滤镜列表里双击一条滤镜，GIMP 打开的是按算子属性自动拼出来的通用框（那个框在 GIMP
     内部生成，插件接管不了）。<b>以插件界面编辑</b>（滤镜菜单和图层菜单的顶层，
     与 SuperMrWang 组平级）补的就是这一步：它扫这一层的滤镜栈，认出算子是哪个，
     再把对应的插件对话框拉起来，参数由插件自己读回。</p>
  <p>认的是 <b>算子名</b>，不是某一条滤镜对象。所以结果取决于这一层上有几个不同的算子：</p>
  <ul>
    <li><b>不同算子各一条</b>——比如 <code>lb:hsi-levels</code>、<code>lb:hsy-levels</code>、
        <code>lb:lab-levels</code> 各挂一条：算子名互不相同，一条对一条。列表里点哪个，
        读的就是哪条的参数，改也改在那条上，互不干扰。</li>
    <li><b>同一个算子两条</b>——比如两条 <code>lb:lab-curves</code>：列表里两行的滤镜名
        与算子名完全一样，点哪行都落到<b>滤镜列表里靠上的那条</b>（后加的在上面）。
        下面那条从我们的对话框<b>够不到</b>，但它的参数不会被破坏，只是改不了。</li>
  </ul>
  <p>要改同名里靠下那条，就在滤镜列表里双击它，用 GIMP 的通用算子框改。顺带一句：同一个
     色彩空间挂两条曲线本身也不划算——叠两条等于把同一套映射连做两次；要两种效果，换一个
     空间（Lab / LCh / HSV / HSB / HSI / HSY / CMYK 各一条）或复制图层各挂一条，都比同名叠着更可控。</p>

  <h2 id="size">对话框的大小</h2>
  <p>色阶、曲线、黑白、通道混合器这些对话框的高度统一成<b>当前显示器可用高度的一半</b>
     （扣掉任务栏），宽度由内容自己撑开。这样从一个家族切到另一个，确定/取消按钮基本
     停在同一高度，不用每次重新找。</p>
  <p>这个高度只是<b>开局值</b>：拖边框可以放大，也可以收回到内容需要的最小尺寸；再小就由
     控件本身挡着，不会把按钮压没。曲线拉大时绘图区跟着长，这一点和其它家族一致。</p>
  <p>把框拖到另一块屏时，高度会按新屏重算一次（1080p 上是 516，拖到 768p 上变成 364），
     免得底部按钮出屏。两种情况下不会动：一是在同一块屏内移动；二是你之前自己拖过边框
     ——手工调过的尺寸以你的为准，程序不再插手。内容本身就比目标高的（黑白、分离色调、
     清晰度/去朦胧），保留自然高度，不会被压扁。</p>

  <h2 id="build">自己编（可选）</h2>
  <p>需要 GIMP 3 自带的 GEGL 开发头文件与 gcc（Windows 上 MSYS2 的 mingw64 工具链即可）：</p>
  <pre><code>git clone {repo}.git
cd gegl-color-ops
./build.sh              # 产物在 build/
./install.sh --verify   # 顺带拷进插件目录并逐个验证注册</code></pre>
  <p>Linux / macOS 也可以用 meson：</p>
  <pre><code>export PKG_CONFIG_PATH="/path/to/gimp/lib/pkgconfig"
meson setup build-meson &amp;&amp; ninja -C build-meson</code></pre>

  <h2 id="trouble">排错</h2>
  <h3>菜单里看不到</h3>
  <ul>
    <li>路径对不对：必须是 <code>gegl-0.4/plug-ins</code>，不是 GIMP 的 <code>plug-ins</code>。</li>
    <li>有没有重启：GIMP 启动后才扫描，热拷进去不生效。</li>
    <li><b>只看到一部分算子</b>：先数模块数——整包是 <b>{n} 个</b>。旧包（11 月 19 日之前
        的 Linux / macOS 快照是 47 个，更早的 Windows 包只有 43 个）缺的是后来加的
        锐化 / 杂色 / 置换 / 观察层那一批。重装一次整包，或源码目录里跑
        <code>./install.sh --no-build --verify</code>（装 <code>build/</code> 里现成的产物，
        再用 <code>gegl --info</code> 逐个确认注册）。</li>
    <li>位数/依赖：用 GIMP 自带的那份 GEGL 运行时，别混用系统里另一套 GEGL。</li>
    <li>用 <code>gegl --info lb:xxx</code> 单独验：命令行能看到、GIMP 看不到，通常是 GIMP 版本太旧。</li>
  </ul>
  <h3>同一个算子出现两次 / 报重复注册</h3>
  <p>插件目录里同时存在旧文件名的模块（早期是 12 个独立仓库，文件名不一样）。
     删掉旧名字的 <code>.dll</code> 即可，详见仓库 <code>README.md</code> 的「与旧布局的对应关系」。</p>
  <h3>打开旧图提示未知参数</h3>
  <p>算子升级时偶尔会删掉合并过的参数，旧 XCF 里存的值会丢。加载只警告、不报错，
     但要重新调一次。升级前建议先另存一份。</p>
  <h3>菜单和参数说明是英文的</h3>
  <ul>
    <li>语言包没放对：确认 <code>plug-ins/locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code>
        在（算子和插件共用这一份）。</li>
    <li>GIMP 界面语言不是中文：翻译跟界面语言走，不是跟系统语言，见上面「界面语言」。</li>
    <li>插件菜单名没刷新：删掉 <code>pluginrc</code> 再启动，那里缓存了上一次的语言。</li>
  </ul>

  <h2 id="code">精度里的「码」是什么</h2>
  <p>算子页和插件页里到处写着「恒等往返 0.0002 码」「残差 0.30 码」——<b>1 码就是 8 位
     图上的一个台阶</b>：0–255 共 256 级，相邻两级之间的差就是 1 码，等于
     <b>1/255 ≈ 0.392%</b>。所以「0.0002 码」的意思是：结果的编码值比原图最多差
     0.0002 个台阶，也就是 RGB 128 变成 128.0002。</p>
  <p>为什么用这把尺子：浮点误差本身没有直观意义（1e-7 是好是坏取决于位深和做过多少次
     运算），换成「折算成 8 位输出会差几级」之后，所有空间、所有位深都可以横向比，
     而且直接对上肉眼的分辨极限。</p>
  <div class="table-wrap"><table>
    <thead><tr><th>数值</th><th>意味着什么</th></tr></thead>
    <tbody>
      <tr><td><b>0.0002 码</b></td><td>1 码的 1/5000，浮点上的一次干净往返</td></tr>
      <tr><td><b>0.0053 码</b></td><td>1 码的 1/190，多层编码累积后的量级，仍不可见</td></tr>
      <tr><td><b>0.49 码</b></td><td>8 位量化本身的下限——任何一次输出 8 位图都躲不掉</td></tr>
      <tr><td><b>1 码</b></td><td>肉眼几乎不可见，并排才勉强看出</td></tr>
      <tr><td><b>3–4 码</b></td><td>开始能看出差异，渐变面上可能看到色带边界</td></tr>
      <tr><td><b>8 码以上</b></td><td>明显偏色或偏亮</td></tr>
    </tbody>
  </table></div>
  <p><b>它衡量的是「输出会不会变」，不是「人眼觉不觉得变」。</b>这里取的是 sRGB 编码值
     （R′G′B′）的最大绝对差——最坏的那个像素、最坏的那个通道，不是平均值。编码空间
     不是感知均匀的：暗部的 1 码比亮部的 1 码更扎眼，要讨论「看起来差多少」得换到
     Lab 里算 ΔE。所以同一份结果，码数是工程判据，ΔE 才是观感判据。</p>
  <p>顺带一提：小于 0.5 码的差异在 8 位图上落不到不同像素上去（四舍五入会抹平它），
     只会在浮点工程图、或者连续叠加几十次同类运算时慢慢显形。这就是为什么插件页里
     会同时给「32 位浮点」和「8 位」两组数字。</p>

  <h2 id="curves">曲线为什么全是「平滑」，而且不吃精度</h2>
  <p>插件里给你调的那几条曲线，一律是 GIMP 的 <b>SMOOTH</b>（平滑样条），控制点
     只有三到五个：<code>(0,0) (128,128) (255,255)</code> 这样的对角三点，或者
     提亮/压暗曲线的五个点。另一种写法 <b>FREE</b>「手绘」看着更自由，其实是把
     256 个采样点一个个塞进去：打开属性面板是一串密密麻麻的点，想动某一段得先在
     一堆点里找准是哪一个，手一拖整条线就歪。三个抓手没有这个问题。</p>
  <p>早先我以为「平滑必然要付精度代价」，实测下来这个结论是错的。<b>关键在于控制点
     落在哪</b>：曲线内部只认 0…255 的整数档，<code>x</code> 也一样。写
     <code>0.5</code> 表示 127.5/255，正好卡在两档中间，GIMP 会把它挪到某一侧，
     于是这条「对角直线」并不真的过对角——恒等状态下差半码，8 位图上还会把相邻两档
     并成一级（256 级只剩 217 级）。改成 <code>128/255</code>（踩在格点上）之后，
     恒等往返实测 <b>0.0002 码</b>、256 级一级不少，与铺满采样点的老写法完全一致。
     控制点仍然只有三个，照样拖得动。</p>
  <p>顺带解答一个常见的想法：<b>先铺 256 个采样点、再在面板里点「平滑」</b>行不行？
     行，结果也是 0 误差——因为 GIMP 转换时把控制点放在了 <code>32/255</code> 的
     格点上，等于它替你踩了格子。但它把 256 个点重新拟合成 <b>9 个</b>控制点，原来的
     采样表被丢掉，而且这一步不可逆：手绘时留的硬拐角会被磨圆，想找回原样只能重画。
     我们直接生成踩格点的三个点，省掉这一步，也不丢任何东西。</p>
  <p>两类曲线分得很清：给人调的走平滑样条；机器自己用的<b>编码表</b>（比如把
     L* 0–100 铺满灰阶、把色相 0–360° 缩进 0–255）仍然是采样点——它的形状是算
     出来的，不是画出来的，也不需要抓手。</p>
  <p>实测对照（同一张图、同样的恒等曲线，旧写法 FREE 256 点 vs 现写法 SMOOTH 三点）：</p>
  <div class="table-wrap"><table>
    <thead><tr><th>插件</th><th>FREE 256 点</th><th>SMOOTH 三点（踩格点）</th><th>8 位</th></tr></thead>
    <tbody>
      <tr><td>HSV</td><td>0.00015 码</td><td>0.00015 码</td><td>0.49 码</td></tr>
      <tr><td>HSL</td><td>0.00012 码</td><td>0.00012 码</td><td>0.49 码</td></tr>
      <tr><td>Lab</td><td>0.00243 码</td><td>0.00243 码</td><td>0.49 码</td></tr>
      <tr><td>LCh</td><td>0.00049 码</td><td>0.00049 码</td><td>0.49 码</td></tr>
      <tr><td>HSI</td><td>0.00014 码</td><td>0.00014 码</td><td>0.50 码</td></tr>
    </tbody>
  </table></div>
  <p>两列数字一模一样。8 位的 0.49 码是量化本身，跟曲线无关。</p>

  <h2 id="faq">常见问题</h2>
  <h3>和经典图像编辑器的调整图层结果一致吗？</h3>
  <p>多数算子的目标是「肉眼与 8 位输出一致」。实测残差写在每篇算法说明里，
     通常是中位 0–4 码；有明确对不上的段落时也会说明（例如 经典图像编辑器 在个别对角线上的硬裁切）。</p>
  <h3>为什么叫 <code>lb:</code> 前缀？</h3>
  <p>GEGL 的 id 必须唯一。前缀避免和 GIMP 自带算子撞名——撞了会静默加载失败，
     所以这个工程里所有 id 和 GType 名都带前缀。</p>
  <h3>会进 GIMP 官方仓库吗？</h3>
  <p>不会。这是独立的第三方算子集，按 GPL-3.0 发布，自己装进用户插件目录即可。</p>
</article>""".format(repo=REPO, n=n, l=l, lm=lm_zh, py=len(PLUGIN_SPECS),
                     mods=mods_zh, dl=dl_zh)

    en = """<section class="page-head">
  <p class="eyebrow"><a href="index.html">Home</a> / Install</p>
  <h1>Install &amp; troubleshooting</h1>
  <p class="lede">No installer, no registry: drop the module files into GEGL's plug-in
     directory and restart GIMP. That is the whole procedure.</p>
</section>
<article class="prose wide">
  <p class="note"><b>Don't want to pick?</b> The
     <a href="index.html#download">Download everything</a> button on the home page
     gives you {dl} plus all {py} plug-ins in one archive.</p>
  <h2 id="req">Requirements</h2>
  <ul>
    <li><b>GIMP 3.x</b> (tested on 3.0 and 3.2), which ships GEGL 0.4.</li>
    <li>Prebuilt <code>.dll</code> for Windows x64, <code>.so</code> for Linux x86_64,
        <code>.dylib</code> for macOS arm64; {mods}.</li>
    <li>No Python runtime needed: the operators are GEGL modules compiled from C.</li>
  </ul>

  <h2 id="install">Installing</h2>
  <p>Unpack the archive and copy every module file (<code>.dll</code> / <code>.so</code>)
     into the user plug-in directory (create it if it does not exist):</p>
  <div class="table-wrap"><table>
    <thead><tr><th>System</th><th>Directory</th></tr></thead>
    <tbody>
      <tr><td>Windows</td><td><code>%LOCALAPPDATA%\\gegl-0.4\\plug-ins</code></td></tr>
      <tr><td>Linux</td><td><code>~/.local/share/gegl-0.4/plug-ins</code></td></tr>
      <tr><td>macOS</td><td><code>~/Library/Application Support/gegl-0.4/plug-ins</code></td></tr>
    </tbody>
  </table></div>
  <p>Then <b>quit GIMP completely and start it again</b> (closing the window is not
     enough). Directories are scanned once, at startup.</p>
  <p>To confirm the modules loaded, ask GEGL from a terminal:</p>
  <pre><code>gegl --info lb:hsl-levels</code></pre>
  <p>If it prints the property list, the operator is registered. GIMP's own
     <code>gegl</code> lives in the <code>bin/</code> folder of its install directory —
     on Windows usually <code>C:\\Program Files\\GIMP 3\\bin\\gegl.exe</code>.</p>

  <h3>Do not leave the <code>locale</code> folder behind</h3>
  <p>Besides the modules, the archive contains
     <code>locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code> — the Chinese catalogue.
     Keep the directory when unpacking, so it ends up as
     <code>plug-ins/locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code>. Nothing breaks
     if you drop it: the operators still work, the menu names and parameter blurbs just
     fall back to English.</p>
  <p>Same for the Python plug-in archives: next to the <code>.py</code> files GIMP's
     plug-in folder needs <code>_shared/</code> (the translation lookup
     <code>lb_i18n.py</code> plus the dialog helper <code>lb_dialog.py</code>) and
     <code>locale/</code> (the catalogue), i.e. <code>plug-ins/_shared/</code>
     and <code>plug-ins/locale/</code>. Without <code>lb_dialog.py</code> nothing
     errors out, but the menu entry runs with defaults and never shows its
     parameter dialog.</p>
  <p>Only <b>AI Inpaint</b> needs one more thing: a local ComfyUI. Its zip carries an
     <code>ai-setup/</code> folder — run <code>setup-ai.bat</code> once and it installs
     ComfyUI, torch and one checkpoint (~10 GB, unattended); afterwards press Start
     ComfyUI in <a href="plugins/ai-inpaint.html">SuperMrWang → AI → AI Environment…</a>.
     No other plug-in needs it.</p>

  <h2 id="lang">Interface language</h2>
  <p>The translation follows <b>GIMP's interface language</b>, not the operating
     system:</p>
  <ul>
    <li><b>GIMP 3</b>: Edit → Preferences → Interface → Language, pick Chinese
        (Simplified), quit completely and start again.</li>
    <li>From a terminal: <code>LANG=en_US.UTF-8 gimp</code> gives English and
        <code>LANG=zh_CN.UTF-8 gimp</code> Chinese (Linux / macOS). On Windows run
        <code>set LANGUAGE=zh_CN</code> before starting GIMP.</li>
    <li>To point at one specific catalogue directory:
        <code>LB_LOCALEDIR=/path/to/locale gimp</code>.</li>
  </ul>
  <p>Menu labels may stay in the old language after switching: GIMP caches plug-in menu
     names in <code>pluginrc</code> as <b>already-translated strings</b> with no language
     tag, so a language change does not invalidate them. Quit GIMP, delete
     <code>%APPDATA%\\GIMP\\3.x\\pluginrc</code> (Linux:
     <code>~/.config/GIMP/3.x/pluginrc</code>) and start it again. Operators are not
     affected — they resolve their strings on every start.</p>

  <h2 id="use">Using it</h2>
  <p>A top-level <code>SuperMrWang</code> menu appears next to Colors and Layers.
     Operators are grouped as <b>Levels</b> (the levels family), <b>Component</b>
     (dual + compose plus gray-to-component), <b>Tone</b>, <b>Color</b>, <b>Blend</b>
     and <b>Mask</b>; the Python plug-ins take <b>Convert</b> (split by source into
     Channel / Selection / Mask / Path / Layer: layer → selection / channel, or one
     split into R/G/B/A), <b>Mask</b> (Alpha Curves, Color Range), <b>Blend</b> (Apply Image,
     Calculations) and <b>Retouch</b> (five component curves plus three retouching
     tools). The layer context menu uses the same Convert / Mask / Retouch split and
     only lists what works on a single layer. You can also type an operator name into
     the action search (<code>/</code>).</p>
  <p>Almost every operator is a <b>Point</b> or <b>Filter</b> op, so GIMP attaches it to
     the layer as a non-destructive fx — parameters stay editable and the pixels are not
     touched. The two-input operators (Apply Image and Calculations) can only be applied
     destructively for now.</p>

  <h2 id="stack">Several filters on one layer: which one does "Edit as Plug-in" open</h2>
  <p>Double-clicking a filter in the filter list gives you GIMP's generic options dialog,
     built from the operator's properties. That dialog is assembled inside GIMP and a
     plug-in cannot replace it. <b>Edit as Plug-in</b> (top level of the Filters and
     Layer menus, alongside the SuperMrWang group) fills that gap: it walks the layer's
     filter stack, works out which operator each filter is, and opens the matching
     plug-in dialog, which reads its own parameters back.</p>
  <p>The lookup is by <b>operator name</b>, not by filter object, so what you get depends
     on how many different operators the layer carries:</p>
  <ul>
    <li><b>One filter per operator</b> — say <code>lb:hsi-levels</code>,
        <code>lb:hsy-levels</code> and <code>lb:lab-levels</code>: three distinct names,
        one to one. Whichever row you pick, that filter's settings are read and written,
        and the others stay untouched.</li>
    <li><b>Two filters of the same operator</b> — say two <code>lb:lab-curves</code>:
        both rows show the same filter name and the same operator name, and either choice
        lands on <b>whichever sits higher in the filter list</b> (the newer one). The
        lower one cannot be reached from our dialog; its settings are not damaged, just
        uneditable from there.</li>
  </ul>
  <p>To edit the lower one, double-click it in the filter list and use GIMP's own
     operator options. Worth saying too: stacking two curves of the same colour space is
     not a good deal anyway — it applies the same mapping twice. For two different looks,
     use two spaces (one each in Lab / LCh / HSV / HSB / HSI / HSY / CMYK) or put one on a copied layer.</p>

  <h2 id="size">How big the dialogs are</h2>
  <p>Levels, curves, black &amp; white, channel mixer and the rest all open at <b>half the
     usable height of the current monitor</b> (task bar excluded), with the width left to
     the content. Switching family to family, the OK and Cancel buttons stay roughly at the
     same height instead of moving around.</p>
  <p>That is only the <b>starting size</b>: drag the border to make the window bigger, or
     shrink it back to whatever the controls need — it will not go smaller and squash the
     buttons. Curves grows its plot area with the window, like the other families.</p>
  <p>Drag a dialog to the other monitor and its height is recomputed once for that screen
     (516 on a 1080p screen becomes 364 on a 768p one), so the buttons do not slip below the
     screen edge. It stays put in two cases: moving within the same monitor, and any window
     you already resized by hand — once you have set a size, the plug-in leaves it alone.
     Families whose content is genuinely taller than the target (black &amp; white, split
     tone, clarity/dehaze) keep their natural height rather than being squeezed.</p>

  <h2 id="build">Building from source (optional)</h2>
  <p>You need GIMP 3's GEGL development headers and gcc (MSYS2's mingw64 toolchain is
     enough on Windows):</p>
  <pre><code>git clone {repo}.git
cd gegl-color-ops
./build.sh              # output lands in build/
./install.sh --verify   # also copies everything into place and checks each op</code></pre>
  <p>Linux and macOS can use meson instead:</p>
  <pre><code>export PKG_CONFIG_PATH="/path/to/gimp/lib/pkgconfig"
meson setup build-meson &amp;&amp; ninja -C build-meson</code></pre>

  <h2 id="trouble">Troubleshooting</h2>
  <h3>Nothing shows up in the menu</h3>
  <ul>
    <li>Check the path: it must be <code>gegl-0.4/plug-ins</code>, not GIMP's own
        <code>plug-ins</code>.</li>
    <li>Did you restart? The scan happens at startup, so copying files in while GIMP
        runs does nothing.</li>
    <li><b>Only part of the operators show up</b>: count the modules first — a full
        bundle has <b>{n}</b>. Older snapshots (Linux / macOS before 19 Nov: 47, early
        Windows bundles: 43) lack the later sharpening / noise / displacement / observe
        batch. Reinstall the bundle, or run <code>./install.sh --no-build --verify</code>
        in the source tree (installs what is already in <code>build/</code>, then checks
        each one with <code>gegl --info</code>).</li>
    <li>Architecture and dependencies: use the GEGL runtime that ships with GIMP, not a
        second GEGL from the system.</li>
    <li>Verify with <code>gegl --info lb:xxx</code>: visible on the command line but
        missing inside GIMP usually means the GIMP version is too old.</li>
  </ul>
  <h3>The same operator appears twice / duplicate registration errors</h3>
  <p>An old module with a different file name is still in the plug-in directory (early
     on these were 12 separate repositories with unrelated names). Delete the old
     <code>.dll</code>; the mapping is listed in the repository's <code>README.md</code>
     under "relationship to the old layout".</p>
  <h3>Opening an old image warns about unknown properties</h3>
  <p>Upgrades occasionally remove properties that were merged into others, and the values
     stored in old XCFs are then dropped. Loading only warns, never fails, but you have to
     set those parameters again. Save a copy before upgrading.</p>
  <h3>Menus and parameter blurbs are in English</h3>
  <ul>
    <li>The catalogue is not where it should be: check that
        <code>plug-ins/locale/zh_CN/LC_MESSAGES/gegl-color-ops.mo</code> exists (operators
        and plug-ins share that one file).</li>
    <li>GIMP's interface language is not Chinese: the translation follows the interface
        language, not the system locale — see "Interface language" above.</li>
    <li>Plug-in menu labels were not refreshed: delete <code>pluginrc</code> and start
        GIMP again, it still holds the previous language.</li>
  </ul>

  <h2 id="code">What a "code" is</h2>
  <p>The operator and plug-in pages keep quoting figures like "identity round trip 0.0002
     codes" or "residual 0.30 codes". <b>One code is one step on an 8-bit image</b>: 0–255
     is 256 levels, so the gap between neighbours is 1 code, or <b>1/255 ≈ 0.392%</b>.
     "0.0002 codes" therefore means the encoded result differs from the source by at most
     0.0002 of a step — RGB 128 comes back as 128.0002.</p>
  <p>Why that yardstick: floating-point error on its own says nothing (whether 1e-7 is
     good depends on bit depth and how many operations ran). Expressed as "how many 8-bit
     levels would this change", every colour space and bit depth becomes comparable, and
     the number lines up with what the eye can resolve.</p>
  <div class="table-wrap"><table>
    <thead><tr><th>Value</th><th>What it means</th></tr></thead>
    <tbody>
      <tr><td><b>0.0002 codes</b></td><td>1/5000 of a step — a clean float round trip</td></tr>
      <tr><td><b>0.0053 codes</b></td><td>1/190 of a step — the scale after several encode passes, still invisible</td></tr>
      <tr><td><b>0.49 codes</b></td><td>the floor set by 8-bit quantisation; no 8-bit output escapes it</td></tr>
      <tr><td><b>1 code</b></td><td>barely visible, and only side by side</td></tr>
      <tr><td><b>3–4 codes</b></td><td>visible; banding may show on gradients</td></tr>
      <tr><td><b>8 codes and up</b></td><td>an obvious colour or brightness shift</td></tr>
    </tbody>
  </table></div>
  <p><b>It measures whether the output changed, not whether an eye would notice.</b> The
     figure is the maximum absolute difference in sRGB encoded values (R′G′B′) — the worst
     pixel, the worst channel, never an average. The encoding space is not perceptually
     uniform: one code in the shadows is more visible than one code in the highlights, so
     "how different does it look" has to be computed as ΔE in Lab. Codes are the
     engineering criterion; ΔE is the perceptual one.</p>
  <p>Worth adding: a difference below 0.5 codes cannot land on a different pixel in an
     8-bit image (rounding swallows it). It only shows up in float working images, or after
     stacking dozens of similar operations. That is why the plug-in pages quote both a
     32-bit float and an 8-bit number.</p>

  <h2 id="curves">Why the curves are all SMOOTH, and why that costs no precision</h2>
  <p>Every curve handed to you in the plug-ins is GIMP's <b>SMOOTH</b> spline with three to
     five control points: a diagonal of <code>(0,0) (128,128) (255,255)</code>, or the five
     points of a dodge/burn curve. The other form, <b>FREE</b> "hand-drawn", looks more
     flexible but is really 256 sample points pushed in one at a time: the property panel
     becomes a wall of dots, editing one segment means finding the right dot first, and one
     slip drags the whole line. Three handles do not have that problem.</p>
  <p>I used to assume "smoothing must cost precision". Measured, that is wrong. <b>What
     matters is where the control points sit</b>: the curve only knows integer levels
     0…255, and so does <code>x</code>. Writing <code>0.5</code> means 127.5/255, exactly
     between two levels; GIMP nudges it to one side, so the "diagonal" does not actually
     pass through the diagonal — the identity is half a code off, and in 8-bit two adjacent
     levels collapse into one (256 levels become 217). Put the point on
     <code>128/255</code> (on the grid) and the identity round trip measures <b>0.0002
     codes</b> with all 256 levels intact — identical to the old fully-sampled form, with
     three handles instead of 256 dots.</p>
  <p>And a common idea: <b>lay down 256 sample points, then hit "smooth" in the panel</b>?
     That works too, also with zero error — GIMP places the converted control points on the
     <code>32/255</code> grid for you. But it refits those 256 points into <b>9</b> control
     points and throws the original table away, irreversibly: hard corners you drew get
     rounded, and the only way back is to redraw. Generating the three on-grid points
     directly skips that step and loses nothing.</p>
  <p>The two kinds of curve are kept strictly apart: anything a person drags is a smooth
     spline; the <b>encoding tables</b> the machine uses for itself (L* 0–100 across the
     greyscale, hue 0–360° squeezed into 0–255) stay sampled — their shape is computed, not
     drawn, and they need no handles.</p>
  <p>Measured side by side (same image, same identity curve, old FREE 256 points vs the
     current SMOOTH three points):</p>
  <div class="table-wrap"><table>
    <thead><tr><th>Plug-in</th><th>FREE, 256 points</th><th>SMOOTH, 3 points on grid</th><th>8-bit</th></tr></thead>
    <tbody>
      <tr><td>HSV</td><td>0.00015 codes</td><td>0.00015 codes</td><td>0.49 codes</td></tr>
      <tr><td>HSL</td><td>0.00012 codes</td><td>0.00012 codes</td><td>0.49 codes</td></tr>
      <tr><td>Lab</td><td>0.00243 codes</td><td>0.00243 codes</td><td>0.49 codes</td></tr>
      <tr><td>LCh</td><td>0.00049 codes</td><td>0.00049 codes</td><td>0.49 codes</td></tr>
      <tr><td>HSI</td><td>0.00014 codes</td><td>0.00014 codes</td><td>0.50 codes</td></tr>
    </tbody>
  </table></div>
  <p>The two columns are identical. The 0.49 codes in the 8-bit column is quantisation
     itself, unrelated to the curve.</p>

  <h2 id="faq">FAQ</h2>
  <h3>Do the results match the classic editor's adjustment layers?</h3>
  <p>Most operators aim for "the same 8-bit output, to the eye". The measured residual is
     quoted in every algorithm page, usually 0–4 codes at the median; where something
     genuinely differs, the page says so (for example the classic editor's hard clipping on
     a few diagonals).</p>
  <h3>Why the <code>lb:</code> prefix?</h3>
  <p>GEGL ids have to be unique. The prefix avoids colliding with GIMP's own operators —
     a collision fails silently at load time — so every id and GType name in this project
     carries it.</p>
  <h3>Will this go into GIMP's official repository?</h3>
  <p>No. It is an independent third-party operator set, released under GPL-3.0, installed
     into your own user plug-in directory.</p>
</article>""".format(repo=REPO, n=n, l=l, lm=lm_en, py=len(PLUGIN_SPECS),
                     mods=mods_en, dl=dl_en)

    body = '<div class="l-zh">%s</div>\n<div class="l-en">%s</div>' % (zh, en)
    return page("安装与排错 · gegl-color-ops", body,
                desc="GIMP 3 GEGL 算子安装、验证与排错",
                titles=("安装与排错 · gegl-color-ops",
                        "Install & troubleshooting · gegl-color-ops"),
                desc_en="Installing, verifying and troubleshooting the GEGL operators "
                        "for GIMP 3.")


# 每个 Python 插件：一个 .py 加上它内部依赖的算子模块。清单放在模块级，
# 是因为主页的「插件整包」也要用它，不能再抄一遍。
def spec_files(sp):
    """一个插件包里该带的顶层 .py。

    多数插件只有一个文件；curves-presets 把预设表拆到 presets_data.py 里
    （那边不 import gi，纯 Python 回归才能直接跑），所以规格里用 files
    补一条。漏掉的话包是「能下、能装、点菜单就 ImportError」。
    """
    return [sp["py"]] + list(sp.get("files") or [])


def spec_paths(sp):
    """(绝对路径, 包内文件名) 对。

    色阶那支一个包要装八个 .py（RGB 一份 + 七个分量空间），它们分住在
    plugin/levels-xxx/ 各自的目录里，单靠 src_dir 拼不出来——所以规格里
    用 extra 列「仓库相对路径 + 包内文件名」。不带 extra 的插件走原来那条路，
    一个字节都不变。
    """
    out = [(os.path.join(sp["src_dir"], f), f) for f in spec_files(sp)]
    for rel, arc in (sp.get("extra") or []):
        out.append((os.path.join(ROOT, rel), arc))
    return out


PLUGIN_SPECS = [
        dict(key="selection", ops=[],
             name="gegl-color-ops-plugin-layer-to-selection.zip",
             src_dir=os.path.join(ROOT, "plugin", "layer-to-selection"),
             py="layer-to-selection.py", menu="Layer to Selection",
             menus="    图层右键 → SuperMrWang → Convert → Layer → Layer to Selection\n"
                   "    SuperMrWang → Convert → Layer → Layer to Selection",
             desc="Layer to Selection：右键任意图层，把它转成当前选区"
                  "（Gray/R/G/B/Alpha、四种组合方式、可反相）。",
             pdb="lb-plugin-layer-to-selection(image, layer, channel, invert, operation)"),
        dict(key="channel", ops=[],
             name="gegl-color-ops-plugin-layer-to-channel.zip",
             src_dir=os.path.join(ROOT, "plugin", "layer-to-channel"),
             py="layer-to-channel.py", menu="Layer to Channel",
             menus="    图层右键 → SuperMrWang → Convert → Layer → Layer to Channel\n"
                   "    SuperMrWang → Convert → Layer → Layer to Channel",
             desc="Layer to Channel：右键任意图层，把它变成一条新的 Alpha 通道"
                  "（恒为灰度：彩色图层先按亮度转灰度，再把灰度值写进通道）。",
             pdb="lb-plugin-layer-to-channel(image, layer, invert, name)"),
        dict(key="split", ops=[],
             name="gegl-color-ops-plugin-split-channels.zip",
             src_dir=os.path.join(ROOT, "plugin", "split-channels"),
             py="split-channels.py", menu="Split Channels",
             menus="    图层右键 → SuperMrWang → Convert → Layer → Split Channels\n"
                   "    SuperMrWang → Convert → Layer → Split Channels",
             desc="Split Channels：右键任意图层，一次拆出 R / G / B / Alpha 四条"
                  "通道（灰度图只出 Gray），原图层自动隐藏留作对照，通道恒为画布"
                  "大小、偏移图层界外补黑。",
             pdb="lb-plugin-split-channels(image, layer, include-alpha, hide-source, prefix)"),
        dict(key="hsv", ops=["hsv-dual", "hsv-compose"],
             name="gegl-color-ops-plugin-hsv-split-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "hsv", "hsv-split-curves"),
             py="hsv-split-curves.py", menu="HSV Split (Curves, UI)",
             menus="    SuperMrWang → Curves → HSV → HSV Split (Curves, UI) · single\n"
                   "    SuperMrWang → Curves → HSV → HSV Split (Curves, UI) · multi\n"
                   "    图层右键 → SuperMrWang → Curves → HSV → 同上两条",
             desc="HSV Split (Curves)：在 HSV 空间里调曲线。一张数据图同时携带"
                  "S、V、H（红=S、绿=V、蓝=H/360），三条曲线各管一个分量，再由"
                  "lb:hsv-compose 一起算回颜色。恒等曲线时逐像素还原原图。",
             pdb="lb-plugin-hsv-split-curves(image, drawables, group)\n"
                 "lb-plugin-hsv-split-curves-multi(image, drawables, group)"),
        dict(key="lch", ops=["lch-dual", "lch-compose"],
             name="gegl-color-ops-plugin-lch-split-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "lch", "lch-split-curves"),
             py="lch-split-curves.py", menu="LCh Split (Curves, UI)",
             menus="    SuperMrWang → Curves → LCh → LCh Split (Curves, UI) · single\n"
                   "    SuperMrWang → Curves → LCh → LCh Split (Curves, UI) · multi\n"
                   "    图层右键 → SuperMrWang → Curves → LCh → 同上两条",
             desc="LCh Split (Curves)：在 CIE LCh 里调曲线。一张数据图同时携带"
                  "L*、C*、h（红=L/100、绿=C/140、蓝=h/360），三条曲线各管一个"
                  "分量。极坐标，所以调彩度不动色相、调色相不动彩度。",
             pdb="lb-plugin-lch-split-curves(image, drawables, group)\n"
                 "lb-plugin-lch-split-curves-multi(image, drawables, group)"),
        dict(key="hsl", ops=["hsl-dual", "hsl-compose"],
             name="gegl-color-ops-plugin-hsl-split-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "hsl", "hsl-split-curves"),
             py="hsl-split-curves.py", menu="HSL Split (Curves, UI)",
             menus="    SuperMrWang → Curves → HSL → HSL Split (Curves, UI) · single\n"
                   "    SuperMrWang → Curves → HSL → HSL Split (Curves, UI) · multi\n"
                   "    图层右键 → SuperMrWang → Curves → HSL → 同上两条",
             desc="HSL Split (Curves)：在 HSL 空间里调曲线。GIMP 没有 HSL 分量混合"
                  "模式，插件用 lb:hsl-dual / lb:hsl-compose 把 S、L、H 打包进一张"
                  "数据图（红=S、绿=L、蓝=H/360），三条曲线各管一个分量。"
                  "恒等曲线时逐像素还原原图。",
             pdb="lb-plugin-hsl-split-curves(image, drawables, group)\n"
                 "lb-plugin-hsl-split-curves-multi(image, drawables, group)"),
        dict(key="lab", ops=["lab-dual", "lab-compose"],
             name="gegl-color-ops-plugin-lab-split-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "lab", "lab-split-curves"),
             py="lab-split-curves.py", menu="Lab Split (Curves, UI)",
             menus="    SuperMrWang → Curves → Lab → Lab Split (Curves, UI) · single\n"
                   "    SuperMrWang → Curves → Lab → Lab Split (Curves, UI) · multi\n"
                   "    图层右键 → SuperMrWang → Curves → Lab → 同上两条",
             desc="Lab Split (Curves)：在 CIE Lab 空间里调曲线。一张数据图同时携带"
                  "a、b、L*（红=a、绿=b、蓝=L*/100），三条曲线各管一个分量，再由"
                  "lb:lab-compose 一起算回颜色。恒等曲线时逐像素还原原图。",
             pdb="lb-plugin-lab-split-curves(image, drawables, group)\n"
                 "lb-plugin-lab-split-curves-multi(image, drawables, group)"),
        dict(key="hsi", ops=["hsi-dual", "hsi-compose"],
             name="gegl-color-ops-plugin-hsi-split-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "hsi", "hsi-split-curves"),
             py="hsi-split-curves.py", menu="HSI Split (Curves, UI)",
             menus="    SuperMrWang → Curves → HSI → HSI Split (Curves, UI) · single\n"
                   "    图层右键 → SuperMrWang → Curves → HSI → HSI Split (Curves, UI)",
             desc="HSI Split (Curves)：在 HSI 空间里调曲线。HSI 的 I 是 (R+G+B)/3，"
                  "GIMP 的六条分量模式一条也对不上；插件用 lb:hsi-dual / "
                  "lb:hsi-compose 把 S、I、色相挤进一张数据图（红=S、绿=I、蓝=H/360），"
                  "三条曲线各管一个分量。恒等曲线时精确还原。",
             pdb="lb-plugin-hsi-split-curves(image, drawables, group)"),
        dict(key="frequency", ops=[],
             name="gegl-color-ops-plugin-frequency-separation.zip",
             src_dir=os.path.join(ROOT, "plugin", "frequency-separation"),
             py="frequency-separation.py", menu="高低频磨皮 (Frequency Separation)",
             menus="    SuperMrWang → Retouch → Frequency Separation → 高低频磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Frequency Separation → 高低频磨皮",
             desc="高低频磨皮：一次生成低频（高斯模糊，管影调与颜色）与高频"
                  "（颗粒合并 + 高通，管细节与质感）两层，恒等时合成就是原图。"
                  "在低频层抹平色块、在高频层修细节，互不干扰。",
             pdb="lb-plugin-frequency-separation(image, drawables, radius, group)"),
        dict(key="dodge", ops=[],
             name="gegl-color-ops-plugin-dodge-burn.zip",
             src_dir=os.path.join(ROOT, "plugin", "dodge-burn"),
             py="dodge-burn.py", menu="双曲线磨皮 (Dodge & Burn)",
             menus="    SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮",
             desc="双曲线磨皮：生成提亮、压暗两条曲线层，蒙版全黑。用白色柔边"
                  "画笔在蒙版上涂抹，涂到哪里就提亮/压暗到哪里，没涂的地方与"
                  "原图逐像素相同。",
             pdb="lb-plugin-dodge-burn(image, drawables, amount, group)"),
        dict(key="channel-smooth", ops=[],
             name="gegl-color-ops-plugin-channel-smooth.zip",
             src_dir=os.path.join(ROOT, "plugin", "channel-smooth"),
             py="channel-smooth.py", menu="蓝通道磨皮 (Channel Smooth)",
             menus="    SuperMrWang → Retouch → Classic → 蓝通道磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 蓝通道磨皮",
             desc="蓝通道磨皮：从蓝通道的局部突变找出痘印色斑，自动磨掉，平坦皮肤"
                  "一点不动。生成一张带高斯模糊滤镜和瑕疵蒙版的磨皮层，半径和蒙版"
                  "都可继续编辑。",
             pdb="lb-plugin-channel-smooth(image, drawables, radius, detect, "
                 "threshold, gain, group)"),
        dict(key="smart-smooth", ops=[],
             name="gegl-color-ops-plugin-smart-smooth.zip",
             src_dir=os.path.join(ROOT, "plugin", "smart-smooth"),
             py="smart-smooth.py", menu="智能磨皮 (Smart Skin Smooth)",
             menus="    SuperMrWang → Retouch → Classic → 智能磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 智能磨皮",
             desc="智能磨皮：先用 YCrCb 认出皮肤，再只在皮肤上找局部纹理突变，"
                  "背景、衣服完全不动；眉毛眼睛靠大边缘护栏保留。生成一张带高斯"
                  "模糊滤镜和肤色蒙版的磨皮层，半径和蒙版都可继续编辑。",
             pdb="lb-plugin-smart-smooth(image, drawables, radius, threshold, "
                 "gain, skin, preserve, group)"),
        dict(key="surface-blur", ops=[],
             name="gegl-color-ops-plugin-surface-blur.zip",
             src_dir=os.path.join(ROOT, "plugin", "surface-blur"),
             py="surface-blur.py", menu="表面磨皮 (Surface Blur)",
             menus="    SuperMrWang → Retouch → Classic → 表面磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 表面磨皮",
             desc="表面磨皮：双边滤波只模糊低对比度区域、保住眉毛眼睛等强边缘。"
                  "默认用 YCrCb 肤色选区只磨皮肤、背景不动，可切整层。生成一张带"
                  "滤镜和可编辑蒙版的磨皮层，半径与边缘保护随时可改。",
             pdb="lb-plugin-surface-blur(image, drawables, radius, preserve, "
                 "skin-only, strictness, group)"),
        dict(key="texture-restore", ops=[],
             name="gegl-color-ops-plugin-texture-restore.zip",
             src_dir=os.path.join(ROOT, "plugin", "texture-restore"),
             py="texture-restore.py", menu="质感还原 (Texture Restore)",
             menus="    SuperMrWang → Retouch → Classic → 质感还原\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 质感还原",
             desc="质感还原：磨皮后把细纹理叠回去防塑料脸。幅度小的毛孔保留、"
                  "幅度大的痘印压掉；生成磨皮层 + 颗粒合并质感层，两张蒙版和"
                  "所有滤镜都可继续编辑。",
             pdb="lb-plugin-texture-restore(image, drawables, radius, detail, "
                 "texture, pore, protect, skin-only, strictness, group)"),
        dict(key="three-band", ops=[],
             name="gegl-color-ops-plugin-three-band.zip",
             src_dir=os.path.join(ROOT, "plugin", "three-band"),
             py="three-band.py", menu="三频分离 (Three-band Separation)",
             menus="    SuperMrWang → Retouch → Classic → 三频分离\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 三频分离",
             desc="三频分离：把图拆成低频色调、中频光影、高频细节三层，叠回去严格等于原图。"
                  "中频层中性灰打底，白笔提亮黑笔压暗，修光影不动颜色和毛孔。",
             pdb="lb-plugin-three-band(image, drawables, r-large, r-mid, "
                 "skin-only, strictness, group)"),
        dict(key="highpass-sharpen", ops=[],
             name="gegl-color-ops-plugin-highpass-sharpen.zip",
             src_dir=os.path.join(ROOT, "plugin", "highpass-sharpen"),
             py="highpass-sharpen.py", menu="高反差保留锐化 (High-pass Sharpen)",
             menus="    SuperMrWang → Retouch → Classic → 高反差保留锐化\n"
                   "    图层右键 → SuperMrWang → Retouch → Classic → 高反差保留锐化",
             desc="高反差保留锐化：复制层 + 高通滤镜 + 叠加/柔光，只推边缘局部反差，平坦区不动。"
                  "蒙版默认保护已磨皮的皮肤，只锐五官发丝；蒙版和滤镜都可继续编辑。",
             pdb="lb-plugin-highpass-sharpen(image, drawables, radius, softlight, "
                 "protect-skin, strictness, group)"),
        dict(key="grey", ops=[],
             name="gegl-color-ops-plugin-neutral-grey.zip",
             src_dir=os.path.join(ROOT, "plugin", "neutral-grey"),
             py="neutral-grey.py", menu="中性灰磨皮 (Neutral Grey)",
             menus="    SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮\n"
                   "    图层右键 → SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮",
             desc="中性灰磨皮：加一张 50% 灰的柔光层，恒等时与原图逐像素相同。"
                  "白色画笔提亮、黑色画笔压暗，反复涂抹把皮肤推平。",
             pdb="lb-plugin-neutral-grey(image, drawables, group)"),
        dict(key="observe", ops=[],
             name="gegl-color-ops-plugin-observe.zip",
             src_dir=os.path.join(ROOT, "plugin", "observe"),
             py="observe.py",
             menu="观察层 (Inspection Layers)",
             menus="    SuperMrWang → Observe → 黑白 / 陡峭曲线 / 波浪曲线 / 饱和度 / 阈值 / 海报化\n"
                   "    图层右键 → SuperMrWang → Observe → 同上",
             desc="观察层：六种一键建好的观察副本（黑白、陡峭曲线、波浪曲线、饱和度、"
                  "阈值、海报化）。用图层滤镜实现，参数随时能改、删掉图层就干净，原图不动。",
             pdb="lb-plugin-observe-* 六个过程，全部零参数"),
        dict(key="histogram-scope", ops=[],
             name="gegl-color-ops-plugin-histogram-scope.zip",
             src_dir=os.path.join(ROOT, "plugin", "histogram-scope"),
             py="histogram-scope.py",
             menu="直方图观察 (Histogram Scope)",
             menus="    SuperMrWang → Observe → 直方图观察…\n"
                   "    图层右键 → SuperMrWang → Observe → 同上",
             desc="直方图观察：同一张图切到九个色彩空间看分布——RGB、HSV、HSL、HSI、"
                  "HSY、Lab、LCh、XYZ、CMYK。RGB 里挤成一团的两块颜色，到 Lab 的 a* "
                  "轴上可能是分开的；HSL 里明度全堆在 50% 附近，换到 HSV 就散开了。"
                  "鼠标停在某一桶上，底部直接给出那批像素的平均色和占比。叠加模式"
                  "共享纵轴比大小，分栏模式各自归一化看形状；色相走环形统计，中位数"
                  "和分位数在环上没有定义所以显示「—」。",
             pdb="lb-plugin-histogram-scope(image, drawable, space)"),
        dict(key="color-scope", ops=[],
             name="gegl-color-ops-plugin-color-scope.zip",
             src_dir=os.path.join(ROOT, "plugin", "color-scope"),
             py="color-scope.py",
             menu="色彩空间示波器 (Color Scope)",
             menus="    SuperMrWang → Observe → 色彩空间示波器（Lab 点云）…",
             desc="色彩空间示波器：把整张图的每个像素搬进 CIELAB，画成一团能转的"
                  "三维点云——左右是 a*（绿–品红），上下是 L*（明暗），进屏幕深浅的是 "
                  "b*（蓝–黄）。外面那个歪的虚线框是 sRGB 色域边界：一个 RGB 立方体"
                  "转到 Lab 里就不再是立方体，所以它本来就该歪。点按深度排序后半透明"
                  "叠加，密集处自然变亮；再聚类成几团，每团用最接近的中文色名标出"
                  "它占了画面多少。拖拽旋转、滚轮缩放，满意的角度可以「插入为图层」"
                  "当素材。",
             shared=["scope_math.py", "mask_io.py"],
             pdb="lb-plugin-color-scope(image, drawable, count, view)"),
        dict(key="super-palette", ops=[],
             name="gegl-color-ops-plugin-super-palette.zip",
             src_dir=os.path.join(ROOT, "plugin", "super-palette"),
             py="super-palette.py",
             menu="超级色板 (Super Palette)",
             menus="    SuperMrWang → Tools → 超级色板…",
             desc="超级色板：一个开着不关的取色面板。选一个基色，立刻铺出同一色系的"
                  "一整套颜色（默认 8 档明度 × 2 档浓淡，共 16 格）；点哪一格，GIMP "
                  "的前景色就变成哪一格——画笔、填充、渐变全都跟着走。左键设前景色、"
                  "右键设背景色、Shift+左键复制色值。四种色系（单色 / 类似色 / 互补色 "
                  "/ 三角色）、四档数量。配色在 Lab 里沿明度走，彩度按色域封顶并跟随"
                  "基色，所以浅灰蓝出来整排浅灰蓝，不会变成一排荧光蓝。窗口是非模态"
                  "的：关掉之前一直在，再次点菜单只是把它提到前面。",
             shared=["palette_math.py", "scope_math.py"],
             pdb="lb-plugin-super-palette(image, drawable, mode, count,\n"
                 "    from_foreground, base)"),
        dict(key="ring-palette", ops=[],
             name="gegl-color-ops-plugin-ring-palette.zip",
             src_dir=os.path.join(ROOT, "plugin", "ring-palette"),
             py="ring-palette.py",
             menu="环形色板 (Ring Palette)",
             menus="    SuperMrWang → Tools → 环形色板…",
             desc="环形色板：一个常驻的色相环。角度是色相、半径是彩度，环上每一处"
                  "都是一个颜色。点环上任意位置就取到那个颜色当基色，并铺出一整套"
                  "同气质的颜色——马卡龙（粉彩全色相）、莫兰迪（灰调）、单色、类似色、"
                  "三角色。这套颜色会以圆点的形式摆回环上（角度=色相、半径=彩度）；"
                  "按住环拖动，整套点绕环旋转、色相一起偏移，等于换了一整套色系。"
                  "环下方是方块取色点，随旋转实时刷新，左键设前景色、右键设背景色。"
                  "环面按明度缓存成贴图，拖动时一格都不重画，所以拖起来是顺的。",
             shared=["ring_math.py", "palette_math.py", "scope_math.py"],
             pdb="lb-plugin-ring-palette(image, drawable, mode, count,\n"
                 "    rot, chroma, from_foreground, base)"),
        dict(key="cmyk-primary", ops=["cmyk-primary-correction"],
             name="gegl-color-ops-plugin-cmyk-primary-correction.zip",
             src_dir=os.path.join(ROOT, "plugin", "cmyk-primary-correction"),
             py="cmyk-primary-correction.py",
             menu="可选颜色 (Selective Color, UI)",
             menus="    SuperMrWang → Color → Look → 可选颜色（UI）",
             desc="可选颜色：红 / 黄 / 绿 / 青 / 蓝 / 洋红 / 白 / 中性 / 黑九组色域"
                  "各记一套青色 / 洋红 / 黄色 / 黑色，九组同时作用，切换组不丢值。"
                  "3×3 色块选色带（改过的格子右上角有个小点），下面四个滑块 "
                  "−100…+100，右侧数值框双向同步；相对 / 绝对两种模式。"
                  "结果是可重编辑的活滤镜，重开对话框把九组读回来接着改。",
             shared=["lb_style.py", "mask_io.py"],
             pdb="lb-plugin-cmyk-primary-correction(image, drawable, params, output)"),
        dict(key="color-equalizer", ops=["lch-pull"],
             name="gegl-color-ops-plugin-color-equalizer.zip",
             src_dir=os.path.join(ROOT, "plugin", "color-equalizer"),
             py="color-equalizer.py",
             menu="色彩均衡器 (Color Equalizer, UI)",
             menus="    SuperMrWang → Color → Hue → 色彩均衡器（UI）",
             desc="色彩均衡器：照 darktable Color Equalizer 做的三条长条 —— "
                  "色相 / 饱和度 / 明度，底图各画各的（色相斜彩虹 / 饱和度竖向"
                  "灰→彩 / 明度竖向黑→亮），每条 8 个等距节点。"
                  "左键拖节点改值、右键归零，底部「节点位置」在 ±22.5° 内把 8 个"
                  "节点一起平移；「取色」用 GIMP 画布吸管点一个颜色就自动把节点"
                  "位置挪到让节点压住它（LCh 色相）。节点间周期单调三次插值；"
                  "打开即实时预览，应用后是图层上的 lb:lch-pull 活滤镜，状态寄存"
                  "于数据，重开读回。",
             shared=["lb_style.py", "live_canvas.py", "equalizer_math.py"],
             pdb="lb-plugin-color-equalizer(image, drawable, params, output)"),
        dict(key="hue-saturation", ops=["hue-saturation"],
             name="gegl-color-ops-plugin-hue-saturation.zip",
             src_dir=os.path.join(ROOT, "plugin", "hue-saturation"),
             py="hue-saturation.py",
             menu="色相/饱和度 (Hue/Saturation, UI)",
             menus="    SuperMrWang → Color → Hue → 色相/饱和度（UI）",
             desc="色相 / 饱和度：全图一套色相 / 饱和度 / 明度，红 / 黄 / 绿 / 青 / "
                  "蓝 / 洋红六个色环区间各记一套，七组同时作用。顶上一排色块选组，"
                  "三个滑块（色相 ±180 度、饱和度与明度 ±100）与数值框双向同步。"
                  "底部两条色带：上带原色相、下带调完的结果；中间四个三角定影响范围"
                  "——实心内三角是完全受影响的起止，空心外三角是羽化边界，左右各一对，"
                  "可以直接拖。默认 15/45，相邻组在中点各 0.5 接上，重叠处两套调整相加。"
                  "结果是可重编辑的活滤镜。",
             shared=["lb_style.py", "mask_io.py"],
             pdb="lb-plugin-hue-saturation(image, drawable, params, output)"),
        dict(key="hsl-bands", ops=["hsl-bands"],
             name="gegl-color-ops-plugin-hsl-bands.zip",
             src_dir=os.path.join(ROOT, "plugin", "hsl-bands"),
             py="hsl-bands.py",
             menu="HSL 八段色相 (HSL 8 Bands, UI)",
             menus="    SuperMrWang → Color → Hue → HSL 8 Bands → HSL 8 Bands（UI）",
             desc="HSL 八段色相：RAW 编辑器风格的 HSL 面板，红 / 橙 / 黄 / 绿 / 青 / "
                  "蓝 / 紫 / 洋红八个色相段各记一套 色相 / 饱和度 / 明度（−100…+100），"
                  "顶上一排色块选段（改过的格子右上角有小点），三个滑块与数值框双向"
                  "同步。中间色相带：上带原色相、下带按算子同一套 HSV 公式算出的结果，"
                  "选中段在缝隙里有一条横杠标出范围。全局羽化 0…50 与饱和度下限 "
                  "0…100。打开即实时预览，应用后是图层上的活滤镜，重开读回。",
             shared=["lb_style.py", "live_canvas.py"],
             pdb="lb-plugin-hsl-bands(image, drawable, params, output)"),
        dict(key="gradient-map", ops=["gradient-map"],
             name="gegl-color-ops-plugin-gradient-map.zip",
             src_dir=os.path.join(ROOT, "plugin", "gradient-map"),
             py="gradient-map.py",
             menu="渐变映射 (Gradient Map, UI)",
             menus="    SuperMrWang → Color → Look → Gradient Map → Gradient Map（UI）",
             desc="渐变映射：GIMP 自带渐变映射的非破坏性版本。直接读 GIMP 自己的"
                  "渐变列表（gradients_get_list，自带 + 用户渐变，每行带小色带预览，"
                  "默认选中当前上下文渐变），选中即用 get_uniform_samples(64) 采样、"
                  "压缩掉共线点写成 stops 串。亮度来源（Rec.709 / Lab L* / RGB 平均）、"
                  "插值（线性 / 平滑）、强度 0…100%、反转。打开即实时预览，应用后是"
                  "图层上的活滤镜，重开读回（按色标反查渐变名），色标随 XCF 保存。",
             shared=["lb_style.py", "live_canvas.py"],
             pdb="lb-plugin-gradient-map(image, drawable, params, output)"),
        dict(key="gradient-editor", ops=[],
             name="gegl-color-ops-plugin-gradient-editor.zip",
             src_dir=os.path.join(ROOT, "plugin", "gradient-editor"),
             py="gradient-editor.py",
             menu="渐变编辑器 (Gradient Editor)",
             menus="    SuperMrWang → Tools → 渐变编辑器…",
             desc="渐变编辑器：Photoshop 风格的独立渐变编辑窗口。下方一排颜色标、"
                  "上方一排不透明度标，点色带加标、拖动改位置、选中后改位置 / 颜色 / "
                  "不透明度、双击改色、右键或 Delete 删除；棋盘格预览。可从 GIMP 渐变"
                  "列表载入起点、按前景→背景新建、反转。保存写进 GIMP 用户渐变目录的"
                  "原生 .ggr 文件并刷新渐变列表（同名按 Name 覆盖），立即成为当前上下文"
                  "渐变。",
             shared=["lb_style.py", "gradient_edit.py"],
             pdb="lb-plugin-gradient-editor(image, drawable, params)"),
        dict(key="agx", ops=["agx"],
             name="gegl-color-ops-plugin-agx.zip",
             src_dir=os.path.join(ROOT, "plugin", "agx"),
             py="agx.py",
             menu="AgX 色调映射 (AgX, UI)",
             menus="    SuperMrWang → Color → Look → AgX → AgX（UI）",
             desc="AgX 色调映射：Blender / darktable 风格的场景色调映射，做成非破坏"
                  "活滤镜。原色内缩（Blender AgX Log 矩阵，按比例插值）→ 逐通道对数"
                  "曝光 + 缩放 sigmoid 三段曲线（toe / 线性段 / shoulder，18% 枢轴）→ "
                  "编码域饱和度 → 保留色相（环形最短差混回）→ 外扩；高光平滑褪色、"
                  "不硬偏色。四个预设（AgX Base / Punchy / Smooth / Neutral），滑块："
                  "曝光 / 对比度 / 白点 / 黑点 / 饱和度 / 保留色相 / 原色内缩 / 强度，"
                  "toe / shoulder power 保留在状态串与滤镜；自绘真实色调曲线。打开即"
                  "实时预览，应用后挂活滤镜重开读回，也可写入本层。",
             shared=["lb_style.py", "live_canvas.py"],
             pdb="lb-plugin-agx(image, drawable, params, output)"),
        dict(key="replace-color", ops=["replace-color"],
             name="gegl-color-ops-plugin-replace-color.zip",
             src_dir=os.path.join(ROOT, "plugin", "replace-color"),
             py="replace-color.py",
             menu="替换颜色 (Replace Color, UI)",
             menus="    SuperMrWang → Color → Grade → Replace Color → 替换颜色（UI）",
             desc="替换颜色：Photoshop 的替换颜色做成非破坏活滤镜。取样色 + 模糊度"
                  "在 CIELAB 里按 ΔE76 圈出一片相似颜色（外半径 2 + 0.40·f、内半径 "
                  "0.30 倍，smoothstep 软过渡），只对选区做色相环绕 / 饱和度倍率 / "
                  "明度向黑或白按比例移动；对话框上方色带显示「取样色 → 结果色」与"
                  "十六进制值，5 根滑块 + 取色按钮。打开即实时预览，应用后挂活滤镜"
                  "重开读回，也可写入本层。",
             shared=["lb_style.py", "live_canvas.py"],
             pdb="lb-plugin-replace-color(image, drawable, params, output)"),
        dict(key="point-color", ops=["point-color"],
             name="gegl-color-ops-plugin-point-color.zip",
             src_dir=os.path.join(ROOT, "plugin", "point-color"),
             py="point-color.py",
             menu="点颜色 (Point Color, UI)",
             menus="    SuperMrWang → Color → Grade → Point Color → 点颜色（UI）",
             desc="点颜色：RAW 编辑器的点颜色做成非破坏活滤镜。吸管取一个颜色，"
                  "按色相 / 饱和度 / 明度三条独立范围（各 0..100）与平滑度圈出"
                  "同气质的一片颜色，再只对这片颜色做色相 / 饱和度 / 明度偏移"
                  "（各 ±100）与数量；对话框上方色带显示「取样色 → 结果色」，"
                  "8 根滑块 + 取色按钮。打开即实时预览，应用后挂活滤镜重开读回，"
                  "也可写入本层。",
             shared=["lb_style.py", "live_canvas.py"],
             pdb="lb-plugin-point-color(image, drawable, params, output)"),
        dict(key="pixel-value-mask", ops=[],
             name="gegl-color-ops-plugin-pixel-value-mask.zip",
             src_dir=os.path.join(ROOT, "plugin", "pixel-value-mask"),
             py="pixel-value-mask.py", menu="Pixel Value Masks",
             menus="    SuperMrWang → Mask → 像素值蒙版（Pixel Value Masks）…",
             desc="像素值蒙版：水漫金山（水位法）自羽化蒙版，借 TK9 Multi-Mask 的 "
                  "SOURCE→MASK→MODIFY→OUTPUT 流程与源分类，但核心算法为黑白点水位 + "
                  "smoothstep 岸坡，与 TK9 的幂次自乘不同（详见插件页对照表）。按明度 / "
                  "红绿蓝通道 / 色相 / 饱和度 / 自然饱和度 / alpha 生成 12 档预设，"
                  "支持第二蒙版加减交并差组合，输出为图层蒙版 / 选区 / Alpha 通道 / "
                  "新灰度层。",
             shared=["lb_style.py", "lb_i18n.py"],
             pdb="lb-plugin-pixel-value-mask(image, drawable, params, output)"),
        dict(key="blend-range-curve", ops=[],
             name="gegl-color-ops-plugin-blend-range-curve.zip",
             src_dir=os.path.join(ROOT, "plugin", "blend-range-curve"),
             py="blend-range-curve.py", menu="Blend Range Curve",
             menus="    SuperMrWang → Mask → 混合范围曲线（Blend Range Curve）…",
             desc="混合范围曲线：借鉴 Affinity「Blend Ranges」用曲线控制可见度的思路，"
                  "横轴源色调、纵轴可见度；PS 四段滑杆只是 6 点折线特例，平滑模式由公共"
                  "曲线内核（Fritsch–Carlson 单调三次 Hermite）求值。第一版为 Source "
                  "单曲线，5 种源、11 个预设、4 种输出，可鼠标加点拖动或右键删点。",
             shared=["lb_style.py", "lb_i18n.py", "curve_math.py"],
             pdb="lb-plugin-blend-range-curve(image, drawable, params, output)"),
        dict(key="combo", ops=[],
             name="gegl-color-ops-plugin-combo.zip",
             src_dir=os.path.join(ROOT, "plugin", "combo"),
             py="combo.py", menu="Combo",
             menus="    SuperMrWang → Tools → Combo → 组合面板…",
             desc="Combo：把 GIMP 常用操作收进一个面板——图层 15 项、选区 9 项、"
                  "蒙版 8 项、变换 8 项、图像 11 项和颜色 4 项，共 55 个按钮。点一下就作用于"
                  "当前顶层图层或整幅图像，每步一个 undo group；同样可用 PDB 的 action 参数"
                  "非交互调用。",
             shared=["lb_style.py"],
             pdb="lb-plugin-combo(image, drawable, action)"),
        dict(key="luminosity", ops=[],
             name="gegl-color-ops-plugin-luminosity-mask.zip",
             src_dir=os.path.join(ROOT, "plugin", "luminosity-mask"),
             py="luminosity-mask.py",
             menu="明度蒙版 (Luminosity Masks)",
             menus="    SuperMrWang → Luminosity Masks → 生成七条明度通道\n"
                   "    图层右键 → SuperMrWang → Luminosity Masks → 同上",
             desc="明度蒙版：按亮度生成七条通道（亮部/暗部各 3 档 + 中间调）。"
                  "双击通道即变选区，重跑会先删掉上一批，不会越积越多。",
             pdb="lb-plugin-luminosity-mask(image, drawables)"),
        dict(key="ai-inpaint", ops=[],
             name="gegl-color-ops-plugin-ai-inpaint.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-inpaint"),
             py="ai-inpaint.py",
             menu="AI 局部重绘 (AI Inpaint)",
             menus="    SuperMrWang → AI → AI Inpaint…（简版：只问画什么）\n"
                   "    SuperMrWang → AI → AI Inpaint (Advanced)…（全参数）\n"
                   "    SuperMrWang → AI → AI Select by Name…（按名称自动选区）\n"
                   "    SuperMrWang → AI → AI Environment…（装 / 起 ComfyUI，看底模）",
             desc="AI 局部重绘：框一块地方、写一句提示词，交给本机 ComfyUI（Stable "
                  "Diffusion）重画，结果当新图层贴回原位，羽化选区做图层蒙版。同包还带"
                  "一个「AI 环境」入口：没装 ComfyUI 的人可以从那里一键装、一键起。",
             shared=["ai_client.py", "comfy_launcher.py", "prompt_tools.py",
                     "mask_io.py", "quality.py", "candidate_picker.py"],
             setup=True,
             pdb="lb-plugin-ai-inpaint(image, drawables, prompt, preset, negative,\n"
                 "    variations, pick)\n"
                 "lb-plugin-ai-inpaint-advanced(image, drawables, prompt, preset,\n"
                 "    negative, variations, pick, server, checkpoint, steps, cfg,\n"
                 "    seed, denoise, grow, grow-mask-by, feather, timeout,\n"
                 "    keep-mask, scale)\n"
                 "lb-plugin-ai-env(image)"),
        dict(key="ai-expand", ops=[],
             name="gegl-color-ops-plugin-ai-expand.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-outpaint"),
             py="ai-outpaint.py",
             menu="AI 扩图 (AI Expand / Outpaint)",
             menus="    SuperMrWang → AI → AI Expand (Outpaint)…\n"
                   "    SuperMrWang → AI → AI Expand (Outpaint, Advanced)…",
             desc="AI 扩图：把画布往外扩一圈，让本机 ComfyUI 把新长出来的地方画满，"
                  "原图一个像素都不动（扩出来的那一圈用羽化蒙版挡住原图）。走的是和"
                  "AI 填充同一条 inpaint 管道，不新增任何节点。",
             shared=["ai_client.py", "comfy_launcher.py", "comfy_ui.py",
                     "mask_io.py", "quality.py", "candidate_picker.py"],
             pdb="lb-plugin-ai-expand(image, drawables, prompt, negative, edges,\n"
                 "    amount, variations, pick)\n"
                 "lb-plugin-ai-expand-advanced(image, drawables, prompt, negative,\n"
                 "    edges, amount, variations, pick, server, checkpoint, steps,\n"
                 "    cfg, seed, feather, timeout)"),
        dict(key="ai-upscale", ops=[],
             name="gegl-color-ops-plugin-ai-upscale.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-upscale"),
             py="ai-upscale.py",
             menu="AI 超分放大 (AI Upscale)",
             menus="    SuperMrWang → AI → AI Upscale…",
             desc="AI 超分放大：用放大网络（4x-UltraSharp 一类）把图层放大 2~4 倍，"
                  "放大的是细节不是插值出来的糊。结果是新图层，原层原样留着。节点是"
                  "ComfyUI 自带的，只需要一个 64 MB 的权重。",
             shared=["ai_client.py", "comfy_launcher.py", "comfy_ui.py"],
             pdb="lb-plugin-ai-upscale(image, drawables, model, factor, server,\n"
                 "    timeout)"),
        dict(key="cutout", ops=[],
             name="gegl-color-ops-plugin-cutout.zip",
             src_dir=os.path.join(ROOT, "plugin", "cutout"),
             py="cutout.py",
             menu="抠图 / 移除背景 (Cut Out)",
             menus="    SuperMrWang → Mask → 抠图 / 移除背景（本地）\n"
                   "    SuperMrWang → Mask → 抠图 / 移除背景（AI）",
             desc="抠图 / 移除背景：两条路——AI（本机 ComfyUI 的 RMBG-2.0，发丝级）"
                  "与本地（四边泛洪，纯色/渐变背景毫秒级）。结果是羽化蒙版 + 可选的"
                  "纯色或图片背景，原图层像素不动。",
             shared=["ai_client.py", "comfy_launcher.py", "cutout_math.py"],
             pdb="lb-plugin-cutout-local(image, drawable, threshold, seeds, shrink,\n"
                 "    feather, background, color, bg-file, keep-mask, use-selection)\n"
                 "lb-plugin-cutout-ai(image, drawable, model, resolution, sensitivity,\n"
                 "    refine, shrink, feather, background, color, bg-file, keep-mask)"),
        dict(key="select-subject", ops=[],
             name="gegl-color-ops-plugin-select-subject.zip",
             src_dir=os.path.join(ROOT, "plugin", "select-subject"),
             py="select-subject.py",
             menu="选择主体 (Select Subject)",
             menus="    SuperMrWang → Mask → 选择主体（AI）…",
             desc="选择主体：AI 认出整幅主体之后按连通域拆成实例——一个主体一层，"
                  "全部装进同一个图层组，各自一张蒙版。软边直接取原 alpha（发丝"
                  "半透明不丢），两张蒙版互不重叠；只有一个主体时原地加蒙版，"
                  "不复制。粘连的主体可以用「分开粘连」咬断。",
             shared=["ai_client.py", "comfy_launcher.py", "cutout_math.py",
                     "subject_math.py", "mask_io.py"],
             pdb="lb-plugin-select-subject(image, drawables, model, resolution, "
                 "sensitivity,\n    refine, mode, margin, gap, min-area, "
                 "max-subjects, feather,\n    hide-source, keep-selection)"),
        dict(key="refine", ops=[],
             name="gegl-color-ops-plugin-refine-mask.zip",
             src_dir=os.path.join(ROOT, "plugin", "refine-mask"),
             py="refine-mask.py",
             menu="选择并遮住 (Select and Mask)",
             menus="    SuperMrWang → Mask → 选择并遮住（精修边缘）…",
             desc="选择并遮住：把「差不多」的蒙版修成能用的蒙版——边缘吸附、平滑、"
                  "羽化、对比度、移动边缘、去色边，六根滑杆带实时预览（棋盘格/白/"
                  "黑/红蒙版），结果可落成图层蒙版、透明新图层、选区或通道。",
             shared=["refine_math.py", "mask_io.py"],
             pdb="lb-plugin-refine-mask(image, drawables, radius, smart, smooth,\n"
                 "    feather, contrast, shift, decontaminate, output, work-size)"),
        dict(key="bg-eraser", ops=[],
             name="gegl-color-ops-plugin-bg-eraser.zip",
             src_dir=os.path.join(ROOT, "plugin", "bg-eraser"),
             py="bg-eraser.py",
             menu="背景橡皮擦 (Background Eraser)",
             menus="    SuperMrWang → Mask → 背景橡皮擦…",
             desc="背景橡皮擦：按颜色一次擦掉纯色背景（影棚白底、证件照、绿幕、"
                  "商品图）。容差按「每通道差几级」给刻度，软边是按颜色差过渡"
                  "而不是羽化；只擦与画布边框连通的那片，主体内部同色的小块不会"
                  "被擦穿。输出擦掉像素、图层蒙版或选区。",
             shared=["key_math.py", "mask_io.py", "refine_math.py"],
             pdb="lb-plugin-bg-eraser(image, drawables, tolerance, softness, "
                 "protect,\n    contiguous, sample, output, work-size)"),
        dict(key="curves", ops=["lab-curves", "lch-curves", "hsv-curves",
                                "hsb-curves", "hsi-curves", "hsy-curves",
                                "cmyk-curves", "lch-pull"],
             name="gegl-color-ops-plugin-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves"),
             py="curves.py",
             # 对话框里的预设下拉直接 import 这张表（不 import gi，纯数据）。
             # 路径按源码里的相对位置打进包里，curves.py 会去 presets/curves-presets
             # 找，和源码树、整包布局都是同一条规则。
             files=["presets/curves-presets/presets_data.py"],
             menu="曲线 (Curves, UI)",
             menus="    SuperMrWang → Curves → RGB → 曲线 (Curves, UI)…",
             desc="曲线：七个空间各一条任意曲线（外加 LCh 牵引），自绘编辑器可直接在图上加点、拖点、"
                  "右键删点，预览随拖动实时更新。像素计算全在 GEGL 算子那一侧，"
                  "所以对话框画出来的曲线和最终结果必然是同一条。色相分量是"
                  "<b>偏移曲线</b>（0.5 = 不偏），整体旋转不会在 0°/360° 留接缝。"
                  "结果是图层上的活滤镜，重开对话框能读回来接着改。",
             shared=["curve_math.py", "mask_io.py"],
             pdb="lb-plugin-curves-lab(image, drawable, curves, output)\n"
                 "    lb-plugin-curves-lch / -hsv / -hsb / -hsi / -hsy / -cmyk 同签名"),
        dict(key="stack-denoise", ops=[],
             name="gegl-color-ops-plugin-stack-denoise.zip",
             src_dir=os.path.join(ROOT, "plugin", "stack-denoise"),
             py="stack-denoise.py", menu="堆栈降噪 (Stack Denoise)",
             menus="    SuperMrWang → Noise → 堆栈降噪\n"
                   "    图层右键 → SuperMrWang → Noise → 堆栈降噪",
             desc="堆栈降噪：把连拍的 N 张作为图层叠进来，一次点击合成一张新层。"
                  "平均模式噪点按 √N 衰减（8 张掉到 1/2.8），中值模式能直接抹掉"
                  "移动的路人。带按亮度投影互相关的平移对齐，手持连拍也能堆。",
             pdb="lb-plugin-stack-denoise(image, mode, align)"),
        dict(key="curves-presets", ops=[],
             name="gegl-color-ops-plugin-curves-presets.zip",
             src_dir=os.path.join(ROOT, "plugin", "curves", "presets",
                                  "curves-presets"),
             py="curves-presets.py", files=["presets_data.py"],
             menu="曲线预设 (Curve presets)",
             menus="    SuperMrWang → Curves → Presets → Tone / Color cast / Hue / By hue\n"
                   "    图层右键 → SuperMrWang → Curves → Presets → 同上",
             desc="曲线预设：26 个常用曲线形状做成菜单，点一下直接挂到图层上。"
                  "四组：影调（S 曲线 / 褪色 / 低调…）、偏色（暖 / 冷 / 偏绿 / 偏洋红 / "
                  "去一半饱和）、色相旋转（±15° / 互补 / 只转绿蓝红）、按色相定向"
                  "（天空、肤色、叶子、去某色）。挂的是和曲线对话框<b>同一条活滤镜</b>——"
                  "原像素不动，Ctrl+Z 撤得掉，点完再打开对话框能接着微调。",
             shared=["curve_math.py", "curve_apply.py"],
             pdb="lb-plugin-curves-preset-<key>(image, drawable)\n"
                 "    26 个过程，见插件页的预设表"),
        dict(key="warp", ops=[],
             name="gegl-color-ops-plugin-puppet-warp.zip",
             src_dir=os.path.join(ROOT, "plugin", "puppet-warp"),
             py="puppet-warp.py",
             menu="木偶变形 (Puppet Warp, UI)",
             menus="    SuperMrWang → Distort → 木偶变形（网格变形，UI）…",
             desc="木偶变形：在图层上点钉子、拖钉子把内容拽过去，钉子之间平滑过渡，"
                  "影响半径之外一个字节都不重采样。刚性（MLS 相似）/ 自由（MLS 仿射）"
                  "/ ARAP 三档——ARAP 大角度弯折不压扁，要 numpy。带网格叠加与实时预览；"
                  "钉子也能用参数传，脚本可以完整复现。",
             shared=["warp_math.py", "arap.py", "mask_io.py", "refine_math.py",
                     "native_warp.py", "preview_geom.py"],
             pdb="lb-plugin-puppet-warp(image, drawables, pins, mode, radius, output)"),
        dict(key="mesh-warp", ops=[],
             name="gegl-color-ops-plugin-mesh-warp.zip",
             src_dir=os.path.join(ROOT, "plugin", "mesh-warp"),
             py="mesh-warp.py",
             menu="自由变形 (Free Transform, UI)",
             menus="    SuperMrWang → Distort → 自由变形（网格 + 把手，UI）…",
             desc="自由变形：图层上盖一张贝塞尔网格，拖交点改形状；选中交点会露出"
                  "两个把手，拖把手把网格线弯成曲线，鼓包、收腰、翻边这类直线格子"
                  "做不到的形状都能出来。格数横竖分开设（各 1～12），实时预览，网格能用参数"
                  "传给脚本复现。",
             shared=["mesh_warp.py", "warp_math.py", "mask_io.py",
                     "refine_math.py", "native_warp.py",
                     "preview_geom.py"],
             pdb="lb-plugin-mesh-warp(image, drawables, mesh, output)"),
        dict(key="layer-style", ops=[],
             name="gegl-color-ops-plugin-layer-style.zip",
             src_dir=os.path.join(ROOT, "plugin", "layer-style"),
             py="layer-style.py",
             menu="图层样式 (Layer Style)",
             menus="    SuperMrWang → Layer → 图层样式…",
             desc="图层样式：投影 / 内阴影 / 外发光 / 内发光 / 斜面和浮雕（五种样式）/ "
                  "光泽 / 颜色·渐变·图案叠加 / 描边（外·内·居中），十个效果各有自己的"
                  "混合模式、颜色、角度、距离、大小、等高线。UI 只对应 lb:layer-style "
                  "这一个算子：应用后在图层上挂一条活滤镜，非破坏、随时重开编辑，"
                  "预览和结果走同一个算子、逐像素一致（改参数实时重绘，不再有拖动卡顿）。"
                  "预设库内置 15 个精选样式（基础/经典/特效三组，含玻璃、长投影、"
                  "霓虹、金属雕刻、网页按钮），点一下套用，还能把当前样式存到本地下次读取。",
             shared=["layer_style.py", "style_presets.py", "style_gegl_map.py",
                     "style_gegl_render.py", "mask_io.py", "refine_math.py"],
             pdb="lb-plugin-layer-style(image, drawables, style)"),
        dict(key="vanishing-point", ops=[],
             name="gegl-color-ops-plugin-vanishing-point.zip",
             src_dir=os.path.join(ROOT, "plugin", "vanishing-point"),
             py="vanishing-point.py",
             menu="消失点 (Vanishing Point)",
             menus="    SuperMrWang → Distort → 消失点（透视平面）…",
             desc="消失点：拖一个四边形标出画面里的透视平面，网格按世界坐标等距铺开、"
                  "自然朝消失点收敛。能沿边拖出相邻平面（垂直或同向），能把整张图透视"
                  "贴上去，也能把这块画面拉正成矩形图层；还能把平面折成一级级台阶，"
                  "同一张图沿台阶连续铺上去。",
             shared=["perspective.py", "scene3d.py", "mask_io.py",
                    "refine_math.py"],
             pdb="lb-plugin-vanishing-point(image, drawables, planes, mode, "
                 "along, output, stairs)"),
        dict(key="ai-frequency", ops=[],
             name="gegl-color-ops-plugin-ai-frequency-separation.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-frequency-separation"),
             py="ai-frequency-separation.py",
             menu="高低频磨皮（AI 预修）(Frequency Separation, AI prep)",
             menus="    SuperMrWang → Retouch → Frequency Separation → 高低频磨皮（AI 预修）\n"
                   "    图层右键 → SuperMrWang → Retouch → Frequency Separation → 高低频磨皮（AI 预修）",
             desc="高低频磨皮（AI 预修）：结构和原版一样，但两层的内容是一张已经"
                  "修过一遍的参考图（ComfyUI 低重绘，或本地降采样低通），合成结果"
                  "就是那张参考图——打开文件时色块已铺平、痘印已淡掉。",
             shared=["retouch_prep.py", "retouch_math.py", "ai_client.py",
                     "comfy_launcher.py", "prompt_tools.py"],
             pdb="lb-plugin-ai-frequency-separation(image, drawables, prompt, source, "
                 "radius, denoise, server, checkpoint, steps, group)"),
        dict(key="ai-dodge", ops=[],
             name="gegl-color-ops-plugin-ai-dodge-burn.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-dodge-burn"),
             py="ai-dodge-burn.py",
             menu="双曲线磨皮（AI 预修）(Dodge & Burn, AI prep)",
             menus="    SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮（AI 预修）\n"
                   "    图层右键 → SuperMrWang → Retouch → Dodge & Burn → 双曲线磨皮（AI 预修）",
             desc="双曲线磨皮（AI 预修）：提亮 / 压暗两条曲线的蒙版按「参考图与原图"
                  "的亮度差」预先涂好七成，浓度按每个像素自己的亮度反算。打开就能"
                  "接着补几笔。",
             shared=["retouch_prep.py", "retouch_math.py", "ai_client.py",
                     "comfy_launcher.py", "prompt_tools.py"],
             pdb="lb-plugin-ai-dodge-burn(image, drawables, prompt, source, amount, "
                 "prepaint, radius, denoise, server, checkpoint, steps, group)"),
        dict(key="ai-grey", ops=[],
             name="gegl-color-ops-plugin-ai-neutral-grey.zip",
             src_dir=os.path.join(ROOT, "plugin", "ai-neutral-grey"),
             py="ai-neutral-grey.py",
             menu="中性灰磨皮（AI 预修）(Neutral Grey, AI prep)",
             menus="    SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮（AI 预修）\n"
                   "    图层右键 → SuperMrWang → Retouch → Neutral Grey → 中性灰磨皮（AI 预修）",
             desc="中性灰磨皮（AI 预修）：那张 50% 灰的柔光层不再是平的 128——按参考图"
                  "反解出每个像素该有的灰度，已做一轮中性灰。白笔继续提亮、黑笔压暗、"
                  "#808080 擦回去。",
             shared=["retouch_prep.py", "retouch_math.py", "ai_client.py",
                     "comfy_launcher.py", "prompt_tools.py"],
             pdb="lb-plugin-ai-neutral-grey(image, drawables, prompt, source, prepaint, "
                 "radius, denoise, server, checkpoint, steps, group)"),
        dict(key="alpha-curves", ops=["channel-range-to-alpha"],
             name="gegl-color-ops-plugin-alpha-curves.zip",
             src_dir=os.path.join(ROOT, "plugin", "alpha-curves"),
             py="alpha-curves.py", menu="Alpha Curves（透明通道曲线，UI）",
             menus="    SuperMrWang → Mask → Alpha Curves (UI)\n"
                   "    图层右键 → SuperMrWang → Retouch → Alpha Curves (UI)",
             desc="Alpha Curves：先把选定颜色通道写进 alpha，再接一条可以随便"
                  "画的曲线（gimp:curves，通道 = Alpha）。两条都是非破坏滤镜，"
                  "梯形、S 形、任意起伏都行。",
             pdb="lb-plugin-alpha-curves(image, drawables, channel, shape)"),
        dict(key="color-range", ops=["color-mask-select"],
             name="gegl-color-ops-plugin-color-range.zip",
             src_dir=os.path.join(ROOT, "plugin", "color-range"),
             py="color-range.py", menu="Color Range（色彩范围，UI）",
             menus="    SuperMrWang → Mask → Color Range (UI)\n"
                   "    图层右键 → SuperMrWang → Color Range (UI)",
             desc="Color Range：色彩范围的定制对话框。选哪种颜色就只显示那种颜色"
                  "的参数，高光 192 / 阴影 64 / 中间调 64–192 各自归位；"
                  "红色叠加实时预览，确定后蒙版写进 alpha。",
             pdb="lb-plugin-color-range(image, drawables)"),
        dict(key="channel-to-mask", ops=[],
             name="gegl-color-ops-plugin-channel-to-mask.zip",
             src_dir=os.path.join(ROOT, "plugin", "channel-to-mask"),
             py="channel-to-mask.py", menu="Channel to Mask（通道转图层蒙版）",
             menus="    SuperMrWang → Mask → Channel to Mask...\n"
                   "    图层右键 → SuperMrWang → Mask → Channel to Mask...",
             desc="Channel to Mask：把通道面板里选中的那条通道，挂成所选图层的"
                  "图层蒙版。多选图层一次挂齐，可反相；已有蒙版则覆盖内容，"
                  "再跑一次就是刷新。与 Layer to Channel 互为反向操作。",
             pdb="lb-plugin-channel-to-mask(image, drawables, channel-name, invert)"),
        dict(key="convert", ops=[],
             name="gegl-color-ops-plugin-convert.zip",
             src_dir=os.path.join(ROOT, "plugin", "convert"),
             py="convert.py", menu="Convert（通道 / 选区 / 蒙版 / 路径 十二向转换）",
             menus="    SuperMrWang → Convert → Channel → Channel to Selection / to Mask / to Path\n"
                   "    SuperMrWang → Convert → Selection / Mask / Path → 从该起点出发的各项\n"
                   "    图层右键 → SuperMrWang → Convert → 同样按起点分组\n"
                   "    通道右键 / 路径右键 → SuperMrWang → Convert（已按源过滤，平铺）",
             desc="Convert：通道、选区、蒙版、路径四者两两互转，十二个方向各一个菜单项，"
                  "按起点分 Channel / Selection / Mask / Path 四个子菜单，"
                  "零参数、点一下直接执行。源全从上下文取：通道 / 路径面板选中那条、"
                  "当前选区、当前图层的蒙版。原生缺的「蒙版 → 通道」「通道 / 蒙版 ↔ 路径」"
                  "也补成一步；路径只管几何，位图进路径按 50% 等值线取轮廓。",
             pdb="lb-plugin-conv-* 十二个过程，全部零参数"),
        dict(key="max-min", ops=["max-min"],
             name="gegl-color-ops-plugin-max-min.zip",
             src_dir=os.path.join(ROOT, "plugin", "max-min"),
             py="max-min.py", menu="最大值 / 最小值（Maximum / Minimum，UI）",
             menus="    SuperMrWang → Mask → 最大值 / 最小值（UI）\n"
                   "    图层右键 → SuperMrWang → Mask → 最大值 / 最小值（UI）",
             desc="最大 / 最小值：形态学的膨胀与腐蚀，Photoshop「最大值 / 最小值」"
                  "滤镜的等价物。最大值扩边、去暗点；最小值收边、去亮点。"
                  "半径 1–100、方形或圆盘可选，alpha 默认不动。图层上是非破坏滤镜，"
                  "蒙版和通道直接写像素。",
             pdb="lb-plugin-max-min(image, drawables, mode, radius, shape, affect-alpha)"),
        dict(key="filter-graph", ops=[],
             name="gegl-color-ops-plugin-filter-graph.zip",
             src_dir=os.path.join(ROOT, "plugin", "filter-graph"),
             py="filter-graph.py",
             menu="滤镜栈图 (Filter Graph)",
             menus="    SuperMrWang → Tools → 滤镜栈图…",
             desc="滤镜栈图：把当前图层的非破坏滤镜画成一条链——从上到下是输出、"
                  "各条滤镜、原图层；每节标出算子名、改过的参数、混合模式与不透明度。"
                  "关掉眼睛的画虚线，跟随所选图层，可复制成文本。",
             pdb="lb-plugin-filter-graph(image, drawables)"),
        dict(key="export-lut", ops=[],
             name="gegl-color-ops-plugin-export-lut.zip",
             src_dir=os.path.join(ROOT, "plugin", "export-lut"),
             py="export-lut.py", menu="Export 3D LUT",
             menus="    SuperMrWang → Export → 3D LUT…\n"
                   "    图层右键 → SuperMrWang → Export → 3D LUT…",
             desc="导出 3D LUT：把当前图层挂着的一串非破坏滤镜整个烘成一个 .cube"
                  "（17³ / 33³ / 65³），账面上就是「一整条调色链 → 一张表」。"
                  "逐像素算子烘得准，看邻居像素的算子（模糊 / 置换 / 变形 / 图层样式）"
                  "会标成近似，图层蒙版在副本上摘掉。原图一个字节不动。",
             pdb="lb-plugin-export-lut(image, drawables)"),
        dict(key="lens-correction", ops=["lens-correction"],
             name="gegl-color-ops-plugin-lens-correction.zip",
             src_dir=os.path.join(ROOT, "plugin", "lens-correction"),
             py="lens-correction.py", menu="镜头校正（Lens Correction，UI）",
             menus="    SuperMrWang → Distort → 镜头校正（UI）…\n"
                   "    图层右键 → SuperMrWang → Distort → 镜头校正（UI）…",
             desc="镜头校正：PS「滤镜 → 镜头校正」里最常动的三项。k1 / k2 两个"
                  "径向系数修桶形 / 枕形畸变，暗角按强度 / 起始半径 / 羽化压边，"
                  "红蓝通道各按像素挪一点修横向色差——一次重采样全解决，"
                  "参数挂在图层滤镜栈上，原像素一个字节不动。",
             pdb="lb-plugin-lens-correction(image, drawables, settings, output)"),
        dict(key="clarity-dehaze", ops=["clarity-dehaze"],
             name="gegl-color-ops-plugin-clarity-dehaze.zip",
             src_dir=os.path.join(ROOT, "plugin", "clarity-dehaze"),
             py="clarity-dehaze.py", menu="清晰度 / 去朦胧（Clarity & Dehaze，UI）",
             menus="    SuperMrWang → Color → Look → 清晰度 / 去朦胧（UI）…\n"
                   "    图层右键 → SuperMrWang → Color → Look → 清晰度 / 去朦胧（UI）…",
             desc="清晰度推中频局部对比（不是锐化：不动像素级细节，边缘用 tanh "
                  "压住过冲），去朦胧用暗通道先验反解大气散射（估透射率与大气光，"
                  "再解回无雾画面）。两组参数落在同一个算子里，先去雾再清晰度，"
                  "预览与成品是同一段代码。",
             pdb="lb-plugin-clarity-dehaze(image, drawables, settings, output)"),
        dict(key="apply-image", ops=[],
             name="gegl-color-ops-plugin-apply-image.zip",
             src_dir=os.path.join(ROOT, "plugin", "blend"),
             py="blend.py",
             files=["blend_kernel.py", "blend_core.dll"],
             menu="应用图像（Apply Image，UI）",
             menus="    SuperMrWang → Blend → Apply Image → 应用图像（UI）…\n"
                   "    图层右键 → SuperMrWang → Blend → Apply Image → 应用图像（UI）…",
             desc="应用图像：Photoshop 的「图像 → 应用图像」做成插件，PS 版式四区"
                  "（源 / 混合 / 蒙版 / 结果）。源可以是任意打开图像的图层与通道"
                  "（灰度 / R / G / B / Alpha / 图层蒙版，可反相），26 种混合模式、"
                  "不透明度、缩放 / 补偿（仅加法与减法可调），蒙版可指向第三张图的通道；"
                  "结果写回当前图层或新建灰度层。与单层滤镜 lb:apply-image 算子分属"
                  "两套入口（菜单名带「（UI）」）。",
             shared=["lb_style.py"],
             pdb="lb-plugin-apply-image(image, drawable, blend, opacity, scale, "
                 "offset, target-channel, source-channel, source-image, "
                 "source-layer, use-mask, mask-image, mask-layer, mask-channel, "
                 "invert-mask, preserve-transparency, result, invert-source)"),
        dict(key="calculations", ops=[],
             name="gegl-color-ops-plugin-calculations.zip",
             src_dir=os.path.join(ROOT, "plugin", "blend"),
             py="blend.py",
             files=["blend_kernel.py", "blend_core.dll"],
             menu="计算（Calculations，UI）",
             menus="    SuperMrWang → Blend → Calculations → 计算（UI）…\n"
                   "    图层右键 → SuperMrWang → Blend → Calculations → 计算（UI）…",
             desc="计算：Photoshop 的「图像 → 计算」做成插件，PS 版式五区"
                  "（源 1 / 源 2 / 混合 / 蒙版 / 结果）。两个通道源各自选图、层、通道"
                  "与反相，26 种混合模式、不透明度、缩放 / 补偿（仅加法与减法），"
                  "蒙版取第三张图的通道；结果可以落成选区、新建 Alpha 通道、新建灰度"
                  "图层或写入图层 Alpha，并可同时载入为选区。与单层滤镜 "
                  "lb:calculations 算子分属两套入口（菜单名带「（UI）」）。",
             shared=["lb_style.py"],
             pdb="lb-plugin-calculations(image, drawable, source1-channel, "
                 "invert-source1, source1-image, source1-layer, source2-channel, "
                 "invert-source2, source2-image, source2-layer, blend, opacity, "
                 "scale, offset, use-mask, mask-image, mask-layer, mask-channel, "
                 "invert-mask, result, scope, load-selection)"),
        dict(key="split-tone", ops=[],
             name="gegl-color-ops-plugin-split-tone.zip",
             src_dir=os.path.join(ROOT, "plugin", "split-tone"),
             py="split-tone.py", menu="分离色调（Split Toning，UI）",
             menus="    SuperMrWang → Color → Grade → 分离色调（UI）…\n"
                   "    图层右键 → SuperMrWang → Color → Grade → 分离色调（UI）…",
             desc="分离色调：暗部和亮部各用一个色轮染色，平衡滑块挪动分界、"
                  "过渡滑块控制软硬。同明度染色只改色不改明暗，黑仍是黑白仍是白；"
                  "经典配方暗部蓝青 + 高光暖橙。",
             pdb="lb-plugin-split-tone(image, drawables, settings, output)"),
        dict(key="sky-replace", ops=[],
             name="gegl-color-ops-plugin-sky-replace.zip",
             src_dir=os.path.join(ROOT, "plugin", "sky-replace"),
             py="sky-replace.py", menu="一键换天（Sky Replace）",
             menus="    SuperMrWang → Blend → 一键换天…\n"
                   "    图层右键 → SuperMrWang → Blend → 一键换天…",
             desc="一键换天：从顶边泛洪认出天空，换上一张新天空，再把三处"
                  "最容易露馅的地方补上——边缘去污（沿 alpha 梯度取实心前景色，"
                  "洗掉旧天空留在树梢的一圈亮边）、影调匹配（均值 + 对比度）、"
                  "前景重打光（按离天际线的距离给前景加一层色偏）。天空蒙版存成"
                  "通道，随时拿画笔修。",
             pdb="lb-plugin-sky-replace(image, drawables, sky-file, threshold, "
                 "edge, feather, match-brightness, save-mask-channel, "
                 "auto-threshold, decontaminate, match-contrast, relight, "
                 "relight-mode, sky-scale, sky-shift-x, sky-shift-y)"),
    dict(key="black-white", ops=["rgb-domain-grayscale"],
         name="gegl-color-ops-plugin-black-white.zip",
         src_dir=os.path.join(ROOT, "plugin", "black-white"),
         py="black-white.py", menu="黑白（Black & White，UI）",
         shared=["lb_style.py", "op_preview.py"],
         menus="    SuperMrWang → Color → Look → 黑白（UI）\n"
               "    图层右键 → SuperMrWang → Color → Look → 黑白（UI）",
         desc="黑白：六个色相滑块（红/黄/绿/青/蓝/洋红）加权转灰，13 个 PS 预设 + "
              "自定，可着色。着色按 bw-cal 的黑盒标定实现（编码域 SetLum + 边界收缩），"
              "不是「灰度 × 颜色」。",
         pdb="lb-plugin-black-white(image, drawables, preset, red, yellow, green, "
             "cyan, blue, magenta, tint-enabled, tint-color, tint-strength)"),
    dict(key="channel-mixer", ops=["channel-mixer-plus"],
         name="gegl-color-ops-plugin-channel-mixer.zip",
         src_dir=os.path.join(ROOT, "plugin", "channel-mixer"),
         py="channel-mixer.py", menu="通道混合器（Channel Mixer，UI）",
         shared=["lb_style.py", "op_preview.py"],
         menus="    SuperMrWang → Color → Look → 通道混合器（UI）\n"
               "    图层右键 → SuperMrWang → Color → Look → 通道混合器（UI）",
         desc="通道混合器：每路输出 = R/G/B 三源加权和 + 常数，单色把三路合成一组系数；"
              "六个黑白滤镜预设取自 Adobe 官方数值表，总计超过 100% 时标红。",
         pdb="lb-plugin-channel-mixer(image, drawables, preset, monochrome, mono-r, "
             "mono-g, mono-b, mono-offset, rr-gain, rg-gain, rb-gain, r-offset, "
             "gr-gain, gg-gain, gb-gain, g-offset, br-gain, bg-gain, bb-gain, b-offset)"),
    dict(key="photo-filter", ops=["xyz-multiply"],
         name="gegl-color-ops-plugin-photo-filter.zip",
         src_dir=os.path.join(ROOT, "plugin", "photo-filter"),
         py="photo-filter.py", menu="照片滤镜（Photo Filter，UI）",
         shared=["lb_style.py", "op_preview.py"],
         menus="    SuperMrWang → Color → Look → 照片滤镜（UI）\n"
               "    图层右键 → SuperMrWang → Color → Look → 照片滤镜（UI）",
         desc="照片滤镜：滤镜色在 D50 XYZ 里按密度叠加，保留明度默认开；18 个预设"
              "（加温 85/81、冷却 80/82、红橙黄绿青蓝紫洋红、深色系、水下）+ 自定。",
         pdb="lb-plugin-photo-filter(image, drawables, preset, color, density, "
             "preserve-luminosity)"),
    dict(key="tricks", ops=["lab-levels", "hue-saturation",
                            "color-temperature-tint", "vibrance"],
         name="gegl-color-ops-plugin-tricks.zip",
         src_dir=os.path.join(ROOT, "plugin", "tricks"),
         py="tricks.py", menu="Tricks（花招）",
         menus="    SuperMrWang → Tricks → 红外模拟 / 线稿提取 / 漂白 / 柔光…\n"
               "    图层右键 → SuperMrWang → Tricks → 同上六条",
         desc="Tricks（花招）：六个「一步调不出来、几步图层组合能调出来」的配方 ——"
              "红外模拟、线稿提取、漂白（Bleach Bypass）、柔光（Orton）、矢量插画、"
              "褪色胶片。每一步都是一份复制层上挂的非破坏滤镜，参数随时改、整层删掉"
              "即还原，原图一个像素不动。",
         pdb="lb-plugin-tricks-infrared(image, drawable, leaf, desat, sky)\n"
             "lb-plugin-tricks-sketch(image, drawable, width)\n"
             "lb-plugin-tricks-bleach(image, drawable, mute, contrast)\n"
             "lb-plugin-tricks-orton(image, drawable, radius, glow)\n"
             "lb-plugin-tricks-poster(image, drawable, levels, smooth, punch)\n"
             "lb-plugin-tricks-faded(image, drawable, lift, fade, desat, warm)"),
    dict(key="levels",
         ops=["levels", "lab-levels", "lch-levels", "hsl-levels",
              "hsb-levels", "hsi-levels", "hsy-levels", "cmyk-levels"],
         name="gegl-color-ops-plugin-levels.zip",
         src_dir=os.path.join(ROOT, "plugin", "levels"),
         py="levels.py", menu="Levels (UI)",
         # 一个包装八支：RGB 一份 + 七个色彩空间，各自住在自己的目录里。
         # 漏一个 extra，用户解压出来点 Lab 色阶就是「找不到过程」。
         extra=[("plugin/levels-lab/levels-lab.py", "levels-lab.py"),
                ("plugin/levels-lch/levels-lch.py", "levels-lch.py"),
                ("plugin/levels-hsl/levels-hsl.py", "levels-hsl.py"),
                ("plugin/levels-hsb/levels-hsb.py", "levels-hsb.py"),
                ("plugin/levels-hsi/levels-hsi.py", "levels-hsi.py"),
                ("plugin/levels-hsy/levels-hsy.py", "levels-hsy.py"),
                ("plugin/levels-cmyk/levels-cmyk.py", "levels-cmyk.py")],
         shared=["levels_ui.py", "lb_style.py", "op_preview.py",
                 "live_canvas.py", "mask_io.py"],
         menus="    SuperMrWang → Color/Grade → 色阶（UI）…\n"
               "    SuperMrWang → Color/Grade → Lab / LCh / HSL / HSB / HSI / HSY / "
               "CMYK 色阶（UI）…\n"
               "    图层右键 → SuperMrWang → Color/Grade → 同上全部\n"
               "    八支各一个入口，对话框里没有缩略图",
         desc="色阶（Levels）：经典版式——三个输入框压在直方图上、两个输出框压在"
              "渐变条上，拖的是直方图底边的三角，不是滑块。RGB 之外还铺到 Lab / "
              "LCh / HSL / HSB / HSI / HSY / CMYK 七个色彩空间，每个分量都有输入黑 / "
              "灰 / 白与输出黑 / 白。直方图按目标色彩空间取像素，柱子按分量上色。"
              "图层上是非破坏滤镜；对话框里没有缩略图，靠临时副本让主画布"
              "实时跟着变。",
         pdb="lb-plugin-levels(image, drawables, preset, comp-in-black … blue-out-white)\n"
             "lb-plugin-levels-lab(image, drawables, preset, L-in-black … b-out-white)\n"
             "lb-plugin-levels-lch / -hsl / -hsb / -hsi / -hsy / -cmyk：同 Lab 的形状，\n"
             "    分量前缀依次是 l/c/h、h/s/l、h/s/b、h/s/i、h/s/y、c/m/y/k"),
    dict(key="edit-filter", ops=[],
         name="gegl-color-ops-plugin-edit-filter.zip",
         src_dir=os.path.join(ROOT, "plugin", "edit-filter"),
         py="edit-filter.py", menu="Edit as Plug-in",
         shared=["edit_targets.py", "lb_i18n.py"],
         menus="    滤镜菜单 → 以插件界面编辑…（顶层，与 SuperMrWang 平级）\n"
               "    图层菜单 → 以插件界面编辑…（同上）",
         desc="以插件界面编辑：图层上已经挂了本项目的滤镜时，双击滤镜列表只会打开"
              "GIMP 的通用算子框（那个框由算子属性表自动生成，插件接管不了）。这一"
              "项扫滤镜栈、认出是哪个算子，再把对应的插件对话框拉起来。覆盖色阶"
              "八支、色相/饱和度、HSL 八段色相、黑白、通道混合器、清晰度/去朦胧、"
              "可选颜色、曲线八支、镜头校正、照片滤镜、分离色调、网格变形、木偶变形、"
              "图层样式、最大/最小值、渐变映射、AgX、替换颜色、点颜色共 33 个算子；"
              "参数由插件自己读回，改在同一条滤镜上，不叠第二条。",
         pdb="lb-plugin-edit-filter(image, drawables)"),
]


def shared_imports_of(py_path):
    """这个 py 到底需要 plugin/_shared/ 里的哪几个模块（含传递依赖）。

    打包和打包后的自检都用这一个函数。以前只信 PLUGIN_SPECS 里手写的
    `shared`：2026-12-07 三个套皮插件规格里漏了 lb_style / op_preview，
    包发出去一装就 ImportError，而自检还是绿的（它同样只看规格）。
    扫源码就不会漏——import 到哪个、只要 _shared 里有同名 .py 就要带上。

    必须**递归**：op_preview.py 自己顶上就 `import mask_io`，只扫插件那一层
    会打出缺 mask_io 的包（extract 出来一 import 就 ModuleNotFoundError）。
    """
    shdir = os.path.join(ROOT, "plugin", "_shared")
    try:
        names = set(fn[:-3] for fn in os.listdir(shdir) if fn.endswith(".py"))
    except OSError:
        return set()
    seen, out, queue = set(), set(), [py_path]
    while queue:
        path = queue.pop()
        try:
            with open(path, encoding="utf-8") as fh:
                src = fh.read()
        except OSError:
            continue
        for mod in re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w]*)", src,
                              re.M):
            if mod not in names or mod in seen or mod == "lb_i18n":
                continue
            seen.add(mod)
            out.add(mod)
            queue.append(os.path.join(shdir, mod + ".py"))
    return out


def build_plugin_zips(out_dir):
    """每个 Python 插件打一个包，与 dll/so 的免编译包同一套路。"""
    specs = PLUGIN_SPECS
    zips = {}
    win_src = os.path.join(ROOT, "dist", "windows-x64")
    lin_src = os.path.join(ROOT, "dist", "linux-x64")
    mac_src = os.path.join(ROOT, "dist", "macos-arm64")
    for sp in specs:
        ops = sp.get("ops") or []
        win_dll = [m + ".dll" for m in ops
                   if os.path.exists(os.path.join(win_src, m + ".dll"))]
        lin_so = [m + ".so" for m in ops
                  if os.path.exists(os.path.join(lin_src, m + ".so"))]
        mac_dylib = [m + ".dylib" for m in ops
                     if os.path.exists(os.path.join(mac_src, m + ".dylib"))]
        absent = sorted({
            m + ext for m in ops
            for ext, got in ((".dll", m + ".dll" in win_dll),
                             (".so", m + ".so" in lin_so))
            if not got})

        if ops:
            listing = ["    modules-windows-x64/%s" % f for f in win_dll]
            listing += ["    modules-linux-x64/%s" % f for f in lin_so]
            listing += ["    modules-macos-arm64/%s" % f for f in mac_dylib]
            extra = ""
            if absent:
                extra = ("\n注意：Linux 端的 %s 还没进预编译包，这个包里不含。\n"
                         "要用 Linux 就 ./build.sh 自己编一份，Windows 端这里是齐的。\n"
                         % "、".join(absent))
            if len(mac_dylib) < len(ops):
                extra += ("\n注意：macOS 端的模块还差 %d 个（dist/macos-arm64 里没有），\n"
                          "这个包里只带了已有的 %d 个。\n"
                          % (len(ops) - len(mac_dylib), len(mac_dylib)))
            lin_hint = ("（Linux 用 modules-linux-x64 里的 .so）"
                        if lin_so else "")
            mac_hint = ("，macOS 用 modules-macos-arm64 里的 .dylib"
                        if mac_dylib else "")
            # 色阶那支一个包八份 .py：不点名，用户只会拷 levels.py 进去，
            # 然后点 Lab 色阶得到「找不到过程」。
            py_more = ""
            if sp.get("extra"):
                _names = [sp["py"]] + [arc for _rel, arc in sp["extra"]]
                py_more = ("\n     这个包里是 %d 个 .py，**全部**拷进去——它们共用 "
                           "_shared\\levels_ui.py：\n%s\n"
                           % (len(_names),
                              "\n".join("       " + n for n in _names)))
            # 应用图像 / 计算：.py 旁边还要 blend_kernel.py 与 dll 加速库，
            # 不点名用户只拷 blend.py 进去，点菜单直接找不到 blend_kernel。
            files_more = ""
            _extra_files = list(sp.get("files") or [])
            if _extra_files:
                files_more = ("\n     注意：还要把同目录的 %s 一起拷进同一个插件目录"
                              "（或同一个子目录），漏了会 ImportError 或变慢。\n"
                              % "、".join(_extra_files))
            readme = """gegl-color-ops · {py}（GIMP 3 Python 插件）
=====================================================

{desc}

包里有三样东西，要分两个目录放——少一样插件就跑不起来：

  1) {py}  →  GIMP 的插件目录
        Windows:  %APPDATA%\\GIMP\\3.x\\plug-ins\\
        Linux:    ~/.config/GIMP/3.x/plug-ins/
        macOS:    ~/Library/Application Support/GIMP/3.x/plug-ins/
{py_more}{files_more}
  2) modules-windows-x64 里的 .dll{lin_hint}{mac_hint}
     →  GEGL 的模块目录（注意不是上面那个）
        Windows:  %LOCALAPPDATA%\\gegl-0.4\\plug-ins
        Linux:    ~/.local/share/gegl-0.4/plug-ins
        macOS:    ~/Library/Application Support/gegl-0.4/plug-ins

  3) _shared\\ 和 locale\\  →  跟着 {py} 放同一个插件目录，不要丢
        Windows:  %APPDATA%\\GIMP\\3.x\\plug-ins\\_shared\\
                  %APPDATA%\\GIMP\\3.x\\plug-ins\\locale\\
        Linux:    ~/.config/GIMP/3.x/plug-ins/_shared/
                  ~/.config/GIMP/3.x/plug-ins/locale/
        macOS:    ~/Library/Application Support/GIMP/3.x/plug-ins/_shared/

     _shared\\lb_i18n.py 是翻译的取值模块，locale\\ 下是中文语言包。少这两个
     插件仍能跑，但界面文案只能是英文——插件的 import 会失败并静默回退。
     {py} 放子目录也行（plug-ins\\{stem}\\{py}），只要 _shared\\ 和 locale\\
     还在 plug-ins\\ 这一层。

  三处都放好之后，完全退出 GIMP 再打开（不是关窗口）。这些目录都只在启动时扫描。

  这个包还带了插件自己要 import 的共享模块（一起放进 plug-ins\\_shared\\）：
{shared_list}

包里附带的模块（{py} 的内部依赖，不用另外去下载）：
{listing}
{extra}
菜单位置：
{menus}

批处理 / 脚本调用（PDB 过程）：
    {pdb}

源码与算法说明：{repo}

GPL-3.0-or-later
""".format(py=sp["py"], desc=sp["desc"], menus=sp["menus"], pdb=sp["pdb"],
           repo=REPO, listing="\n".join(listing), extra=extra,
           py_more=py_more, files_more=files_more,
           stem=os.path.splitext(sp["py"])[0],
           shared_list="\n".join("    _shared/" + f
                                 for f in ["lb_i18n.py", "lb_dialog.py"] +
                                 (sp.get("shared") or [])),
           lin_hint=lin_hint, mac_hint=mac_hint)
        else:
            readme = """gegl-color-ops · {py}（GIMP 3 Python 插件）
=====================================================

{desc}

安装：把这个 .py 放进 GIMP 的用户插件目录（目录不存在就新建）：
    Windows:  %APPDATA%\\GIMP\\3.x\\plug-ins\\
    Linux:    ~/.config/GIMP/3.x/plug-ins/
    macOS:    ~/Library/Application Support/GIMP/3.x/plug-ins/

这个插件不需要任何额外的算子模块，但**翻译要跟着走**：把包里的 _shared\\
和 locale\\ 也放进同一个插件目录（成为 plug-ins\\_shared\\、plug-ins\\locale\\）。
少了它们插件照常能跑，只是界面文案回落到英文。

然后完全退出 GIMP 再打开。菜单位置：
{menus}

批处理 / 脚本调用（PDB 过程）：
    {pdb}

源码与算法说明：{repo}

GPL-3.0-or-later
""".format(py=sp["py"], desc=sp["desc"], menus=sp["menus"],
           pdb=sp["pdb"], repo=REPO)
        if sp.get("setup"):
            # AI 插件要靠一个在跑的 ComfyUI；安装器一起发，别让用户去仓库里找
            readme += """
-------------------------------------------------------------
这个插件要一个在跑的 ComfyUI 才干活。包里的 ai-setup\\ 就是安装器：

    ai-setup\\setup-ai.bat    还没有 ComfyUI：双击跑，无人值守装好嵌入式
                              Python + torch(CUDA) + ComfyUI + 一份底模
                              （约 10 GB，只跑一次），最后顺手下 inpaint 模型
    ai-setup\\setup-comfy.bat  已经有 ComfyUI、只缺模型/节点包：双击跑，先体检
                              再问一句要不要下（默认只下 SD1.5-inpaint 4.3 GB，
                              要 SDXL / 按名称选区 / 抠图就用 --assets std）
    ai-setup\\setup_ai.py      上面两个的实现，不用手点
    ai-setup\\setup_comfy.py   同上；命令行用法：
                                setup_comfy.py --check
                                setup_comfy.py --tier std --home D:\\ComfyUI

装的位置默认是 %USERPROFILE%\\SuperMrWang-AI（可用 --dir 换盘）。
装完之后在 GIMP 里走  SuperMrWang → AI → AI Environment…，
点 Start ComfyUI 起服务；那个控制台窗口关掉就等于停服务。

没有 NVIDIA 显卡也能跑（--cpu 兜底），只是慢两个数量级。
"""
        path = os.path.join(out_dir, sp["name"])
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for _src, _arc in spec_paths(sp):
                _zip_add_file(z, _src, _arc)
            # 这几支插件除了 lb_i18n，还要 retouch_prep / ai_client 这些共享模块；
            # 不一起打进去，用户解压出来点菜单只会得到一个 ImportError
            # lb_dialog.py 是每个插件都要的（参数对话框），不管它有没有别的依赖；
            # 再加源码里真正 import 到的（规格漏写也不会打出残包）
            _extra = list(sp.get("shared") or [])
            for _mod in sorted(shared_imports_of(os.path.join(sp["src_dir"],
                                                              sp["py"]))):
                if _mod + ".py" not in _extra:
                    _extra.append(_mod + ".py")
            for shared_py in ["lb_dialog.py"] + _extra:
                _zip_add_file(z, os.path.join(ROOT, "plugin", "_shared", shared_py),
                              "_shared/" + shared_py)
            for f in win_dll:
                _zip_add_file(z, os.path.join(win_src, f),
                              "modules-windows-x64/" + f)
            for f in lin_so:
                _zip_add_file(z, os.path.join(lin_src, f),
                              "modules-linux-x64/" + f)
            for f in mac_dylib:
                _zip_add_file(z, os.path.join(mac_src, f),
                              "modules-macos-arm64/" + f)
            if sp.get("setup"):
                _zip_add_setup(z, "ai-setup/")
            _zip_add_i18n(z, "")
            _zip_add_text(z, "安装说明.txt", readme)
        zips[sp["key"]] = {"name": sp["name"], "sha": _sha256_file(path),
                           "kb": round(os.path.getsize(path) / 1024, 1),
                           "win_mods": win_dll, "lin_mods": lin_so,
                           "mac_mods": mac_dylib,
                           "absent": absent}
    return zips


SKILLS_DIR = os.path.join(ROOT, "skills")


def build_skill_zips(out_dir):
    """仓库 skills/ 下的 skill 打成可下载包（博客里提到的入口）。

    包内路径是 <skill-name>/SKILL.md + references/…，解开后整个目录放进
    ~/.workbuddy/skills/ 就能用。docs 每次重建都清空，所以这里的包和插件包
    一样在构建期生成，不能手工丢进 docs/download。"""
    made = []
    if not os.path.isdir(SKILLS_DIR):
        return made
    for name in sorted(os.listdir(SKILLS_DIR)):
        sdir = os.path.join(SKILLS_DIR, name)
        if not os.path.isfile(os.path.join(sdir, "SKILL.md")):
            continue
        zname = "%s-skill.zip" % name
        path = os.path.join(out_dir, zname)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for base, _dirs, files in os.walk(sdir):
                if "__pycache__" in base:
                    continue
                for f in sorted(files):
                    if f.endswith(".pyc"):
                        continue
                    full = os.path.join(base, f)
                    arc = os.path.join(name,
                                       os.path.relpath(full, sdir)).replace(os.sep, "/")
                    _zip_add_file(z, full, arc)
        made.append(zname)
    return made


def build_plugin_bundle(out_dir):
    """插件整包：全部 .py 一次装齐，外加它们内部依赖的模块，每个平台一个。
    .py 是纯 Python、跨平台通用，所以各包里的 plugins/ 完全一样，只有
    modules-* 目录不同。macOS 那份要等 dist/macos-arm64/ 里有 .dylib 才出——
    那目录由另一台 Apple Silicon 机器推 dist/mac 分支，没合进来就整个跳过。"""
    need = sorted({m for sp in PLUGIN_SPECS for m in (sp.get("ops") or [])})
    # 色阶一个包装八份 .py，所以「插件数」和「.py 文件数」不再相等：
    # 下载页说「N 个插件」（按包算），安装说明里说「N 个 .py」（按文件算）。
    py_files = sum(len(spec_paths(sp)) for sp in PLUGIN_SPECS)
    ext_of = {"windows-x64": "dll", "linux-x64": "so", "macos-arm64": "dylib"}
    src_of = {plat: os.path.join(ROOT, "dist", plat) for plat in ext_of}
    mods_of = {
        plat: [m + "." + ext for m in need
               if os.path.exists(os.path.join(src_of[plat], m + "." + ext))]
        for plat, ext in ext_of.items()
    }
    # macOS 还没合进来就丢掉整个条目，别在下载页挂一个 0 模块的空包
    if not mods_of["macos-arm64"]:
        del mods_of["macos-arm64"]
        del src_of["macos-arm64"]
    absent_of = {plat: [m for m in need if m + "." + ext_of[plat] not in mods]
                 for plat, mods in mods_of.items()}

    out = {}
    for plat, mods in mods_of.items():
        miss = absent_of[plat]
        miss_note = ""
        if miss and plat == "linux-x64":
            miss_note = (
                "\n注意：%d 个分量模块（各色空间的 dual / compose）还没进预编译包，\n"
                "这个包里不含：\n    %s\n"
                "受影响的是五个 * Split (Curves) 插件；其余插件在 Linux 上开箱可用。\n"
                "要用它们，在源码目录跑 ./build.sh 自己编一份（Windows 端是齐的）。\n"
                % (len(miss), "、".join(miss)))
        elif miss:
            miss_note = (
                "\n注意：本机 dist/macos-arm64/ 里还缺 %d 个分量模块，这个包里不含：\n"
                "    %s\n五个 * Split (Curves) 插件需要它们，其余插件不受影响。\n"
                % (len(miss), "、".join(miss)))
        if plat == "windows-x64":
            gimp_dir = "%APPDATA%\\GIMP\\3.x\\plug-ins\\"
            gegl_dir = "%LOCALAPPDATA%\\gegl-0.4\\plug-ins"
        elif plat == "macos-arm64":
            # macOS 的 GIMP 3 用 Application Support；GEGL 的模块目录也是同一层
            gimp_dir = "~/Library/Application Support/GIMP/3.x/plug-ins/"
            gegl_dir = "~/Library/Application Support/gegl-0.4/plug-ins"
        else:
            gimp_dir = "~/.config/GIMP/3.x/plug-ins/"
            gegl_dir = "~/.local/share/gegl-0.4/plug-ins"
        readme = """gegl-color-ops · Python 插件整包（{plat}）
=================================================

{py_n} 个 Python 插件文件（{pk_n} 个插件包，色阶那包一次带八支），
加上它们内部依赖的 {mod_n} 个算子模块，一次装齐，不用一个一个下。

两条路、两个目录——少放一边，插件会报「找不到过程」：

  1) plugins/ 里的**全部内容**  →  GIMP 的用户插件目录
        {gimp_dir}
     不只是 .py：_shared/ 和 locale/ 也要一起放进去
     （最终成为 plug-ins\\_shared\\ 与 plug-ins\\locale\\zh_CN\\…）。
     _shared 里是翻译取值模块 lb_i18n.py 和参数对话框 lb_dialog.py，
     locale 是中文语言包；少了 lb_i18n/locale 只是文案变英文，
     少了 lb_dialog 则点菜单不弹参数框、直接按默认值跑。

  2) modules-{plat}/ 里的模块  →  GEGL 的模块目录（注意不是上面那个）
        {gegl_dir}

放好之后完全退出 GIMP 再打开（关窗口不算）。两个目录都只在启动时扫描。

菜单位置：菜单栏顶层的 SuperMrWang（和「颜色」「图层」平级）
    SuperMrWang → AI        AI Inpaint（简版 / 高级版）、AI Environment（装/起 ComfyUI）
    SuperMrWang → Retouch   三个磨皮各自成对子菜单（普通版 + AI 预修）：Neutral Grey / Dodge & Burn / Frequency Separation；Classic 放其余 6 个
    SuperMrWang → Mask       Alpha Curves
    SuperMrWang → Convert    按起点分 Channel / Selection / Mask / Path / Layer 五个子菜单
    图层右键 → SuperMrWang   同上全部

AI 局部重绘还要一个在跑的 ComfyUI。没装的话：
  1) 双击 plugins\\ai-setup\\setup-ai.bat 跑一次（装嵌入式 Python + torch +
     ComfyUI + 一份底模，约 10 GB，无人值守）；
  2) 之后在 GIMP 里走 SuperMrWang → AI → AI Environment…，点 Start ComfyUI。
那个控制台窗口关掉就等于停服务，用 AI 功能期间别关。
{miss_note}
插件清单：
{listing}

源码与算法说明：{repo}

GPL-3.0-or-later
""".format(plat=plat, py_n=py_files, pk_n=len(PLUGIN_SPECS), mod_n=len(mods),
           gimp_dir=gimp_dir, gegl_dir=gegl_dir, miss_note=miss_note,
           listing="\n".join("    %-28s %s" % (sp["py"], sp["menu"])
                             for sp in PLUGIN_SPECS),
           repo=REPO)
        name = "gegl-color-ops-plugins-%s.zip" % plat
        path = os.path.join(out_dir, name)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            _seen_arc = set()
            for sp in PLUGIN_SPECS:
                for _src, _arc in spec_paths(sp):
                    if _arc in _seen_arc:
                        continue
                    _seen_arc.add(_arc)
                    _zip_add_file(z, _src, "plugins/" + _arc)
            for f in mods:
                _zip_add_file(z, os.path.join(src_of[plat], f),
                              "modules-%s/%s" % (plat, f))
            _zip_add_i18n(z, "plugins/")
            # 插件要 import 的共享模块：整包里也必须有，否则「装了整包、点菜单
            # 报 ImportError」——AI 磨皮这三支就靠 retouch_prep / ai_client。
            # 和单插件包同一套：手写 shared ∪ shared_imports_of 扫源码。只信
            # 手写清单会漏——histogram-scope 的 hist_edit 就没写进规格，2026-
            # 12-11 发出去的整包点 Edit 会 ImportError。扫源码就不会再漏。
            _bundle_shared = {"lb_dialog.py"}
            for sp in PLUGIN_SPECS:
                _bundle_shared.update(f for f in (sp.get("shared") or []))
                for _mod in shared_imports_of(os.path.join(sp["src_dir"],
                                                           sp["py"])):
                    _bundle_shared.add(_mod + ".py")
            for shared_py in sorted(_bundle_shared):
                _zip_add_file(z, os.path.join(ROOT, "plugin", "_shared", shared_py),
                              "plugins/_shared/" + shared_py)
            # AI 重绘那支要 ComfyUI；安装器放在 plugins/ai-setup/，
            # 插件按「同级 ai-setup」找得到（find_installer 的第二个候选路径）
            if any(sp.get("setup") for sp in PLUGIN_SPECS):
                _zip_add_setup(z, "plugins/ai-setup/")
            _zip_add_text(z, "安装说明.txt", readme)
        out[plat] = {"name": name, "sha": _sha256_file(path),
                     "mb": round(os.path.getsize(path) / (1024 * 1024), 1),
                     "mods": len(mods), "py": len(PLUGIN_SPECS),
                     "py_files": py_files,
                     "absent": miss}
    return out


def build_all_bundle(out_dir, stats):
    """一键下载：三个平台的算子 + 全部 Python 插件，打成一个包。

    下载页上分平台的小包各管一摊，第一次装的人常常要下三四次（模块一份、
    插件一份、另一台机器再一份），漏一份就是「点菜单没反应」。这个包给
    「先全拿下来再说」的人：解压后按系统挑目录，包里的 开始这里.txt 一页写完。
    """
    name = "gegl-color-ops-all-in-one.zip"
    path = os.path.join(out_dir, name)
    plats = [("windows-x64", "dll", "dlls", stats["win_dir"]),
             ("linux-x64", "so", "sos", stats["linux_dir"])]
    # macOS 只有零星几个 .dylib 时不出这个目录：放个 1 个文件的空壳进去，
    # 用户会以为是自己解压错了。
    if len(stats.get("dylibs") or []) >= 10:
        plats.append(("macos-arm64", "dylib", "dylibs", stats["mac_dir"]))

    py_n = len(PLUGIN_SPECS)
    n_win = len(stats["dlls"])
    n_lin = len(stats["sos"])
    has_mac = any(p[0] == "macos-arm64" for p in plats)
    mac_line = ("macos-arm64/ 里的全部 .dylib 拷到\n"
                "            ~/Library/Application Support/gegl-0.4/plug-ins"
                if has_mac else
                "这一包里还没有 macOS（Apple Silicon 版由 CI 的 macos-15 编），\n"
                "            先从 GitHub Actions 的构建产物里拿")
    plat_note = "三个平台" if has_mac else "两个平台"
    # 只有真的少了模块才写「少」这件事；三端齐了就别留旧文案
    short_note = ""
    if n_lin != n_win:
        short_note = ("Linux 包比 Windows 少 %d 个模块，依赖它们的插件在 Linux 上要先\n"
                      "自己编一份（源码目录跑 ./build.sh）。\n" % (n_win - n_lin))
    readme = """gegl-color-ops · 全部安装包（一次下载）
========================================

{plat_note}的 GEGL 算子模块 + {py} 个 Python 插件，全在这里。
按你的系统挑一个目录拷过去，别的目录不用管。

── 1. GEGL 算子模块 ──────────────────────────────────
菜单位置：菜单栏顶层的 SuperMrWang（和「颜色」「图层」平级）

  Windows   windows-x64\\ 里的全部 .dll 和 locale\\ 一起拷到
            %LOCALAPPDATA%\\gegl-0.4\\plug-ins
  Linux     linux-x64/ 里的全部 .so 和 locale/ 一起拷到
            ~/.local/share/gegl-0.4/plug-ins
  macOS     {mac_line}

  locale 要连目录一起放，最终是 plug-ins\\locale\\zh_CN\\LC_MESSAGES\\gegl-color-ops.mo
  漏了不报错，只是菜单名和参数说明回落英文。

── 2. Python 插件 ────────────────────────────────────
plugins\\ 里的**全部内容**（含 _shared\\ 与 locale\\）拷到 GIMP 的用户插件目录：

  Windows   %APPDATA%\\GIMP\\3.x\\plug-ins\\
  Linux     ~/.config/GIMP/3.x/plug-ins/
  macOS     ~/Library/Application Support/GIMP/3.x/plug-ins/

  _shared 里是翻译取值 lb_i18n.py 和参数对话框 lb_dialog.py。
  少了 lb_dialog.py 不会报错，但点菜单会直接用默认值跑、不弹参数框。

── 3. 重启 ──────────────────────────────────────────
完全退出 GIMP 再打开（关窗口不算），两个目录都只在启动时扫描。

验证：
  gegl --info lb:hsl-levels

── 包内容 ───────────────────────────────────────────
  windows-x64/    {n_win} 个 .dll + locale
  linux-x64/      {n_lin} 个 .so + locale{mac_note}
  plugins/        {py} 个插件 + _shared + locale + ai-setup
  manifest.csv    模块清单
  SHA256SUMS.txt  校验和

{short_note}AI 局部重绘还要一个在跑的 ComfyUI：先双击 plugins\\ai-setup\\setup-ai.bat
跑一次（约 10 GB，无人值守），之后在 GIMP 里走 SuperMrWang → AI → AI Environment。

源码与算法说明：{repo}
GPL-3.0-or-later
""".format(py=py_n, n_win=n_win, n_lin=n_lin, plat_note=plat_note,
           mac_line=mac_line, short_note=short_note,
           mac_note=("\n  macos-arm64/    %d 个 .dylib" % len(stats["dylibs"]))
           if has_mac else "",
           repo=REPO)

    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for plat, ext, key, src in plats:
            for f in stats.get(key) or []:
                _zip_add_file(z, os.path.join(src, f), "%s/%s" % (plat, f))
            loc = os.path.join(ROOT, "locale")
            for lang in sorted(os.listdir(loc)) if os.path.isdir(loc) else []:
                mo = os.path.join(loc, lang, "LC_MESSAGES", "gegl-color-ops.mo")
                if os.path.exists(mo):
                    _zip_add_file(z, mo, "%s/locale/%s/LC_MESSAGES/gegl-color-ops.mo"
                                  % (plat, lang))
        # 插件是纯 Python，跨平台通用，整包只放一份（同一份文件被多个
        # 入口共用时按文件名去重，zip 里不留重名条目）
        _seen_py = set()
        for sp in PLUGIN_SPECS:
            for f in spec_files(sp):
                if f in _seen_py:
                    continue
                _seen_py.add(f)
                _zip_add_file(z, os.path.join(sp["src_dir"], f), "plugins/" + f)
        # 与整包/单插件包同一套：手写 shared ∪ 扫源码，新模块不会漏
        _all_shared = {"lb_dialog.py"}
        for sp in PLUGIN_SPECS:
            _all_shared.update(f for f in (sp.get("shared") or []))
            for _mod in shared_imports_of(os.path.join(sp["src_dir"], sp["py"])):
                _all_shared.add(_mod + ".py")
        for shared_py in sorted(_all_shared):
            _zip_add_file(z, os.path.join(ROOT, "plugin", "_shared", shared_py),
                          "plugins/_shared/" + shared_py)
        _zip_add_i18n(z, "plugins/")
        if any(sp.get("setup") for sp in PLUGIN_SPECS):
            _zip_add_setup(z, "plugins/ai-setup/")
        for extra in ("manifest.csv", "SHA256SUMS.txt"):
            p = os.path.join(DIST, extra)
            if os.path.exists(p):
                _zip_add_file(z, p, extra)
        _zip_add_text(z, "开始这里.txt", readme)

    return {"name": name, "sha": _sha256_file(path),
            "mb": round(os.path.getsize(path) / (1024 * 1024), 1),
            "plats": [p[0] for p in plats], "py": py_n}


def build_plugins(version, stats=None):
    """插件总览：和算子页同一套「分组标题 + 表格」，只放入口不写正文。

    早先是卡片方格，但插件页和算子页是同一类东西——都是「有哪些、各干什么」的
    清单，一个用表格一个用方格，来回切换时读法都要重新适应。统一成 op-table：
    菜单名 / PDB 过程 / 类型 / 一句话，点名字进详情页。
    """
    def row(p):
        # p["pdb"] 是多行签名（含参数），表格里只放过程名
        pdb_name = p["pdb"].split("(")[0].strip()
        return ('<tr><td><a href="plugins/%s.html"><b>%s</b></a></td>'
                '<td><code>%s</code></td><td class="nowrap">%s</td><td>%s</td></tr>'
                % (p["slug"],
                   t(html.escape(p["title"]),
                     html.escape(p.get("title_en") or p["title"])),
                   html.escape(pdb_name),
                   t(html.escape(p["tag"][0]),
                     html.escape(p.get("tag_en") or p["tag"][0])),
                   t(p["brief"], p.get("brief_en") or p["brief"])))

    def group(key, tag, cls, desc, members, tag_en=None, desc_en=None):
        rows = "\n".join(row(p) for p in members)
        return """<h2 id="g-{key}" class="plug-group"><span class="tag {cls}">{tag}</span>
    <span class="count">{n}</span></h2>
  <p class="group-desc">{desc}</p>
  <div class="table-wrap"><table class="op-table plug-table">
    <thead><tr><th>{th1}</th><th>PDB</th><th>{th3}</th><th>{th4}</th></tr></thead>
    <tbody>
    {rows}
    </tbody>
  </table></div>""".format(key=key, tag=t(tag, tag_en or key.capitalize()), cls=cls,
                             n=t("%d 个" % len(members), str(len(members))),
                             desc=t(desc, desc_en or desc),
                             th1=t("插件", "Plug-in"),
                             th3=t("类型", "Type"),
                             th4=t("做什么", "What it does"),
                             rows=rows)

    ai = [p for p in PD.PAGES if p["area"] == "AI"]
    shortcut = [p for p in PD.PAGES if p["area"].startswith("Retouch")]
    curves = [p for p in PD.PAGES if p["area"] == "Curves"]
    blend = [p for p in PD.PAGES if p["area"] == "Blend"]
    observe = [p for p in PD.PAGES if p["area"] == "Observe"]
    layer = [p for p in PD.PAGES if p["area"] == "Layer"]
    # tricks 页的 area 跟着菜单走（Tools），但站点上六个配方值得单独一组，
    # 所以这里按 slug 挑，不按 area。
    tricks = [p for p in PD.PAGES if p["slug"] == "tricks"]
    convert = [p for p in PD.PAGES if p["area"] == "图层转换"]
    mask = [p for p in PD.PAGES if p["area"] == "Mask"]
    distort = [p for p in PD.PAGES if p["area"] == "Distort"]
    color = [p for p in PD.PAGES if p["area"] == "Color"]
    tools = [p for p in PD.PAGES if p["area"] == "Tools" and p["slug"] != "tricks"]

    n_plug = len(PD.PAGES)

    # 断言条数从 tools/plugin_assertions.json 求和，那个文件由
    # tools/run_plugin_checks.py 真实跑一遍写出来。以前这里是手写的（503 → 671），
    # 加了测试没人记得改数字，页面上就会长期挂着一个作废的数目——所以这里只做
    # 「读 + 核对新鲜度」，过期就打警告、显示占位符，不猜。
    _assert = RPC.read_json()
    _why = RPC.stale_reason(_assert)
    if _why:
        print("· 警告：断言统计不可信（%s）；插件总览页的条数显示为 —，"
              "跑一次 python tools/run_plugin_checks.py 即可" % _why)
        n_assert = "—"
    else:
        n_assert = str(_assert["total"])
    body = """<section class="page-head">
  <p class="eyebrow"><a href="index.html">{home}</a> / {plugs}</p>
  <h1>{h1}</h1>
  <p class="lede">{lede}</p>
  <ul class="facts">
    <li>{f1}</li>
    <li>{f2}</li>
    <li>{f3}</li>
    <li>{f4}</li>
  </ul>
</section>

<div class="prose wide">
{ai}
{color}
{curves}
{shortcut}
{mask}
{distort}
{convert}
{blend}
{observe}
{layer}
{tools}
{tricks}
  <p class="note">{note}</p>
</div>""".format(
        home=t("首页", "Home"), plugs=t("Python 插件", "Python plug-ins"),
        h1=t("%d 个 Python 插件" % n_plug, "%d Python plug-ins" % n_plug),
        lede=t("免编译的 GIMP 3 插件，装进 <code>plug-ins</code> 目录、重启即用。"
               "两处入口：菜单栏顶层的 <b>SuperMrWang</b>（全部都在），以及"
               "<b>图层右键 → SuperMrWang</b>。只有 AI 那一支要额外起一个本机的 "
               "<b>ComfyUI</b>——没装的话它自己带着安装器。",
               "Compile-free GIMP 3 plug-ins: drop them into the <code>plug-ins</code> "
               "folder and restart. Two entry points: the top-level <b>SuperMrWang</b> "
               "menu (all of them) and <b>layer right-click → SuperMrWang</b>. Only the "
               "AI one needs a local <b>ComfyUI</b> — and it ships its own installer."),
        f1=t("<b>%d</b> 个插件" % n_plug, "<b>%d</b> plug-ins" % n_plug),
        f2=t("<b>%d</b> 个 PDB 过程" % n_plug, "<b>%d</b> PDB procedures" % n_plug),
        f3=t("<b>%s</b> 条插件回归断言" % n_assert,
             "<b>%s</b> plug-in regression assertions" % n_assert),
        f4=t("<b>0</b> 编译 · 纯 Python", "<b>0</b> to compile · pure Python"),
        note=t("安装：<code>bash install-plugin.sh</code> 一次装齐，或从各自的页面"
               "单独下某一个 <code>.zip</code>；细节见 "
               "<a href=\"guide.html\">安装指南</a>。",
               "Install: <code>bash install-plugin.sh</code> puts them all in place, "
               "or download a single <code>.zip</code> from its own page — details in "
               "the <a href=\"guide.html\">install guide</a>."),
        ai=group("ai", "AI", "t-noise",
                 "把选区交给本机的 Stable Diffusion 重画，外加装 / 起 ComfyUI 的入口。",
                 ai, tag_en="AI",
                 desc_en="Hands a selection to Stable Diffusion on your own machine, "
                         "plus the entry that installs and starts ComfyUI."),
        shortcut=group("shortcut", "Retouch", "t-color",
                       "三个磨皮：高低频、减淡加深、中性灰，各带一个把选区交给本机"
                       "Stable Diffusion 的 AI 版本。",
                       shortcut, tag_en="Retouch",
                       desc_en="Three retouching tools — frequency separation, "
                               "dodge & burn, neutral grey — each with an AI twin that "
                               "hands the selection to Stable Diffusion on your machine."),
        curves=group("curves", "Curves", "t-curves",
                     "同一张图按七个空间画曲线：Lab / LCh / HSV / HSB / HSI / HSY / CMYK 各来一份，"
                     "外加 LCh 牵引与 HSL 的分量拆分。单通道和多通道是两条路，"
                     "一条改整幅，一条只改选中的那个色带。",
                     curves, tag_en="Curves",
                     desc_en="The same curve drawn in seven colour spaces — Lab, LCh, HSV, "
                             "HSB, HSI, HSY, CMYK — plus LCh Pull and HSL component splits. Single-channel "
                             "edits the whole frame; multi-channel edits one band."),
        tricks=group("tricks", "Tricks 花招", "t-blend",
                     "六个「一步调不出来、几步叠起来就能」的配方：红外、线稿、漂白、"
                     "柔光、矢量插画、褪色胶片。每步都是一份复制层上的非破坏滤镜，"
                     "点掉眼睛图标就关，整层删掉就还原。",
                     tricks, tag_en="Tricks",
                     desc_en="Six recipes no single adjustment can produce but a short "
                             "layer stack can: infrared, line art, bleach bypass, "
                             "Orton glow, poster illustration, faded film. Every step "
                             "is a live filter on a duplicated layer — toggle it off "
                             "or delete the layer and the source is intact.")
        if tricks else "",
        convert=group("convert", "图层转换", "t-mask",
                      "算子跑完留下的灰度图，一步变成蒙版或选区存档。", convert,
                      tag_en="Convert",
                      desc_en="Turns the greyscale an operator leaves behind into a "
                              "mask or a saved selection in one step."),
        blend=group("blend", "Blend", "t-blend",
                    "把两张图合到一起：泛洪认出天空、换掉、再把边缘融回去，"
                    "留下的接缝用羽化和颜色匹配补上。", blend,
                    tag_en="Blend",
                    desc_en="Put two images together: flood-fill finds the sky, swap it, "
                            "then feather and colour-match the seam back in."),
        observe=group("observe", "Observe", "t-noise",
                      "不画面素，只把画面讲清楚：当前选区或整幅的颜色落在 Lab 空间的"
                      "哪一块，偏青还是偏黄，一眼看得出。", observe,
                      tag_en="Observe",
                      desc_en="Writes no pixels, only describes them: where the current "
                              "selection sits in Lab space, and which way it leans."),
        layer=group("layer", "Layer", "t-blend",
                    "挂在图层上的效果：图层样式做成非破坏滤镜，参数存在滤镜栈里，"
                    "拖一根滑杆就重算一遍，原像素一个字节不动。", layer,
                    tag_en="Layer",
                    desc_en="Effects that hang off the layer: layer styles as live "
                            "filters, parameters kept in the filter stack, recomputed "
                            "on every slider drag with the source untouched."),
        distort=group("distort", "Distort", "t-distort",
                      "钉子在画布上拖：钉子之间平滑过渡，圈外一个字节都不动。",
                      distort, tag_en="Distort",
                      desc_en="Drag pins on the canvas: smooth in between, "
                              "byte-for-byte untouched outside the falloff.")
        if distort else "",
        mask=group("mask", "Mask", "t-mask",
                   "透明度本身当曲线来画：按通道生成 alpha，形状随便画。", mask,
                   tag_en="Mask",
                   desc_en="Alpha as a curve: generate coverage per channel, then "
                           "shape it freely.")
        if mask else "",
        color=group("color", "Color", "t-color",
                    "按 PS 的习惯把颜色做出来：黑白、通道混合、照片滤镜、可选颜色、"
                    "色相 / 饱和度，外加清晰度与去朦胧这两个中频滑块。", color,
                    tag_en="Color",
                    desc_en="The colour tools a Photoshop user reaches for — black and "
                            "white, channel mixer, photo filter, CMYK selective colour, "
                            "hue/saturation — plus the clarity and dehaze sliders."),
        tools=group("tools", "工具", "t-tool",
                    "不针对某一处像素、但要一直开着的那几支：取色面板摆在画布旁边，"
                    "滤镜栈图把当前图层的非破坏滤镜画成一条链，调好的颜色能导成 "
                    ".cube，六个配方一键叠出来。",
                    tools, tag_en="Tools",
                    desc_en="The ones that are not about one spot of pixels but want to "
                            "stay open: colour panels parked next to the canvas, a map "
                            "of the layer's live filters, a .cube export, and six "
                            "one-click recipes."))

    return page("Python 插件 · gegl-color-ops", body,
                desc="GIMP 3 Python 插件：图层转选区 / Alpha 通道，"
                     "HSV / LCh / HSL / Lab / HSI 分量分层曲线，"
                     "高低频 / 双曲线 / 中性灰磨皮，AI 局部重绘——免编译，解压即用",
                titles=("Python 插件 · gegl-color-ops", "Python plug-ins · gegl-color-ops"),
                desc_en="%d compile-free GIMP 3 plug-ins: layer to selection or "
                        "channel, HSV / LCh / HSL / Lab / HSI component curves, "
                        "frequency separation, dodge & burn, neutral grey, AI inpaint."
                        % n_plug)


# 有几个插件的全部价值在于「把原生操作收成一次点击」，不新增任何像素算法。
# 这些页面顶上要明说，免得读者以为里面藏着别的东西。
NATIVE_NOTE_ZH = """<p class="native-note"><b>只是原生方式的便捷实现</b>　这里没有新算法：
   像素结果全部出自 GIMP 自带的 PDB 过程，插件只负责把散在三处菜单、要跨三四步的动作
   收成一次点击，并保证与手点原生菜单得到的结果逐位相同。</p>"""
NATIVE_NOTE_EN = """<p class="native-note"><b>Only a convenience wrapper over native behaviour</b> —
   no new algorithms here: every pixel comes out of GIMP's own PDB procedures. The plug-in just
   folds a detour that lives in three different menus and takes three or four steps into a
   single click, and keeps the result bit-for-bit identical to doing it by hand.</p>"""


def _mark_plugin_sections(markup, lang):
    """给插件正文的每个 .dl 小节补锚点，并抽出标题给右侧目录。

    插件正文是手写的 HTML 片段，一个 .dl 就是一小节。与其逐页改标记，
    不如在拼页时统一加 id、顺便取出 h3 的纯文本。
    """
    items = []
    pat = re.compile(
        r'<div class="dl(?: primary-dl)?">(\s*<div class="dl-head"><h3>(.*?)</h3>)',
        re.S)

    def repl(m):
        sid = "%s-sec-%d" % (lang, len(items) + 1)
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        items.append((sid, title))
        return '<div class="dl" id="%s">%s' % (sid, m.group(1))

    return pat.sub(repl, markup), items


def build_plugin_article(p, version, stats=None, prev=None, nxt=None):
    """每个插件一篇文章：页头 + 位置/PDB/依赖 + 正文 + 下载 + 翻页。

    十一个插件共用一套骨架，差异全在 plugin_docs.py 里。图层转换那两个不在
    Retouch 菜单下，所以菜单块直接读 p["menus"]，不写死。
    """
    z = ((stats or {}).get("plugin_zips") or {}).get(p["key"])
    name = p["menu"].split("→")[-1].strip()
    name_en = p.get("title_en") or p["title"]

    def one_lang(lang):
        en_ = lang == "en"

        def figure():
            """页头下面那张真实对话框截图（tools/make_plugin_shots*.py 生成）。

            图不放大：对话框按自身尺寸出图，宽 520~1090 不等，拉到 950 只会
            糊。CSS 里 `.plugin-shot img` 用原宽 + max-width:100%。
            没截到图的插件整块不出现，不留空框。
            """
            meta = plugin_shots().get(p["slug"])
            if not meta:
                return ""
            # 两种图：dialog = 真实参数框；effect = 原图→结果对比条（零参数的
            # 插件没有参数框可截，硬截只有一个按钮的空壳）。
            effect = meta.get("kind") == "effect"
            fname = "shot.png" if effect else "dialog.png"
            img = os.path.join(SRC, "plugin-shots", p["slug"], fname)
            if not os.path.exists(img):
                return ""
            if effect:
                if en_:
                    cap = ("Left: the test card. Right: what the plug-in does — %s."
                           % meta.get("en", ""))
                else:
                    cap = ("左：原图　右：插件做的事 —— %s。" % meta.get("zh", ""))
            elif en_:
                cap = "The real parameter dialog — %s." % meta.get("en", "")
            else:
                cap = "插件真实的参数对话框 —— %s。" % meta.get("zh", "")
            return """<figure class="shot%s">
  <img src="../assets/plugins/%s/%s" width="%d" height="%d"
       loading="lazy" alt="%s">
  <figcaption>%s</figcaption>
</figure>
""" % ("" if effect else " plugin-shot", p["slug"], fname,
       meta.get("w") or 950, meta.get("h") or 400,
       "效果对比 / original vs result" if effect
       else "对话框截图 / dialog screenshot", cap)

        dn = (p.get("deps_note_en") if en_ else "") or p["deps_note"]
        if p["deps"]:
            dep_html = ('<p>%s</p>\n      <ul class="deps">%s</ul>'
                        % (dn, "".join("<li><code>%s</code></li>" % d for d in p["deps"])))
        else:
            dep_html = '<p>%s</p>' % dn

        menus = p["menus"]
        if en_:
            if p.get("menus_en"):
                # 有英文原文就直接用，别拿中文去替换（中文插件名替换不干净）
                menus = p["menus_en"]
            else:
                # 菜单条目里夹着中文：入口名、中文插件名、"同上两条"
                # 「通道右键 / 路径右键」是另外两个入口，图层转换那几条会用到
                menus = [m.replace("图层右键", "Layer right-click")
                          .replace("通道右键", "Channel right-click")
                          .replace("路径右键", "Path right-click")
                          .replace("同上两条", "same as the two above")
                          .replace("十二项，按目标命名", "twelve items, named by target")
                          .replace("十二项", "twelve items")
                          .replace("最大值 / 最小值", "Maximum / Minimum")
                          .replace(p["title"], p.get("title_en") or p["title"])
                         for m in menus]
        menu_html = "".join("<li>%s</li>" % m for m in menus)

        dl = ""
        if z:
            mods = z.get("win_mods") or []
            absent = z.get("absent") or []
            if mods:
                if en_:
                    pill = "%d modules included · no compile" % len(mods)
                    note = ("The archive holds one <code>.py</code>, %d operator modules, "
                            "an install note, plus <code>_shared/</code> and "
                            "<code>locale/</code>. <b>The operator dependencies are already "
                            "inside, nothing else to download.</b> The <code>.py</code> goes "
                            "into GIMP's <code>plug-ins</code>, the modules into GEGL's "
                            "<code>gegl-0.4/plug-ins</code> — two different directories, and "
                            "the note inside walks through both. Modules come per platform "
                            "(<code>modules-windows-x64</code> / <code>-linux-x64</code> / "
                            "<code>-macos-arm64</code>): take the one for your system. Keep "
                            "<code>_shared/</code> and <code>locale/</code> next to the "
                            "<code>.py</code> or the menu labels stay English." % len(mods))
                else:
                    pill = "含 %d 个模块 · 免编译" % len(mods)
                    note = ("包里有一个 <code>.py</code>、%d 个算子模块和一份安装说明，"
                            "外加 <code>_shared/</code> 与 <code>locale/</code>。"
                            "<b>算子依赖已经附在里面，不用另外去下。</b>"
                            "<code>.py</code> 进 GIMP 的 <code>plug-ins</code>，模块进 GEGL 的 "
                            "<code>gegl-0.4/plug-ins</code>——两个目录不一样，包内说明分步写了。"
                            "模块按平台分开放（<code>modules-windows-x64</code> / "
                            "<code>-linux-x64</code> / <code>-macos-arm64</code>），拿自己系统那份。"
                            "<code>_shared/</code> 和 <code>locale/</code> 要跟 <code>.py</code> "
                            "放同一处，否则菜单文案只能是英文。"
                            % len(mods))
            else:
                if en_:
                    pill = ".py · no compile"
                    note = ("The archive holds a single <code>.py</code>, an install note and "
                            "the <code>_shared/</code> + <code>locale/</code> pair. Unpack all "
                            "of it into GIMP's <code>plug-ins</code> directory (Windows "
                            "<code>%%APPDATA%%\\GIMP\\3.x\\plug-ins</code>, Linux "
                            "<code>~/.config/GIMP/3.x/plug-ins</code>) and <b>restart GIMP</b> "
                            "for it to register. Without <code>_shared/</code> and "
                            "<code>locale/</code> it still runs, but only in English.")
                else:
                    pill = ".py · 免编译"
                    note = ("包里是一个 <code>.py</code>、一份安装说明，以及 "
                            "<code>_shared/</code> 与 <code>locale/</code>。整包解压到 GIMP 的 "
                            "<code>plug-ins</code> 目录（Windows "
                            "<code>%%APPDATA%%\\GIMP\\3.x\\plug-ins</code>，Linux "
                            "<code>~/.config/GIMP/3.x/plug-ins</code>），<b>重启 GIMP</b> 才注册。"
                            "少了 <code>_shared/</code> 和 <code>locale/</code> 也能跑，"
                            "但界面只有英文。")
            if p.get("setup"):
                if en_:
                    note += (" It also carries <code>ai-setup/</code>: run "
                             "<code>setup-ai.bat</code> once and it installs ComfyUI, "
                             "torch and one checkpoint (~10 GB, unattended); after that "
                             "the <b>AI Environment…</b> menu entry starts the server.")
                else:
                    note += (" 包里另外带 <code>ai-setup/</code>：双击一次 "
                             "<code>setup-ai.bat</code>，它把 ComfyUI、torch 和一份底模"
                             "装好（约 10 GB，无人值守）；之后用 <b>AI 环境…</b> 菜单项"
                             "起服务。")
            if absent:
                if en_:
                    note += (" The Linux side of %s is not in the prebuilt bundle yet; if you "
                             "need Linux, build it with <code>./build.sh</code> (Windows is "
                             "complete)." % ", ".join(absent))
                else:
                    note += (" Linux 端的 %s 还没进预编译包，要用 Linux 就 "
                             "<code>./build.sh</code> 自己编一份（Windows 端齐全）。"
                             % "、".join(absent))
            dl = """<section class="download" id="%s-download">
  <h2>%s</h2>
  <div class="dl primary-dl">
    <div class="dl-head"><h3>%s</h3><span class="pill">%s</span></div>
    <p>%s</p>
    <a class="btn primary" href="../download/%s">%s %s</a>
    <p class="muted small">%s KB · %s<code>SHA256 %s…</code></p>
  </div>
</section>""" % (lang, "Download this one" if en_ else "下载这一个",
                name_en if en_ else name, pill, note, z["name"],
                "Download" if en_ else "下载", name_en if en_ else name,
                z["kb"], "checksum: " if en_ else "校验：", z["sha"][:32])

        def pager_link(q, label, cls):
            if not q:
                return ""
            return ('<a class="%s" href="%s.html"><span>%s</span>%s</a>'
                    % (cls, q["slug"], label,
                       q.get("title_en") or q["title"] if en_ else q["title"]))

        pager = """<nav class="pager">
  <a href="../plugins.html"><span>%s</span>%s</a>
  %s%s
</nav>""" % ("Back to" if en_ else "回到",
             "All plug-ins" if en_ else "Python 插件总览",
             pager_link(prev, "Previous" if en_ else "上一篇", "prev"),
             pager_link(nxt, "Next" if en_ else "下一篇", "next"))

        note_code = ("""<p class="note">In this article a "code" means one step on an 8-bit
   image: 0–255 is 256 levels, so the gap between neighbours is 1 code, or
   1/255 ≈ 0.392%% (the difference between RGB 128 and 129). For the order of magnitude
   of each figure, and why a code is not a perceptual quantity, see
   <a href="../guide.html#code">Install guide · what a code is</a>.</p>"""
                     if en_ else
                     """<p class="note">文中「码」指 8 位图上的一个台阶：0–255 共 256 级，
   相邻两级的差就是 1 码，等于 1/255 ≈ 0.392%%（也就是 RGB 128 与 129 之间的差）。
   各数量级的含义与「码为什么不是感知量」的说明见
   <a href="../guide.html#code">安装指南 · 精度里的「码」</a>。</p>""")

        native = NATIVE_NOTE_EN + "\n" if en_ else NATIVE_NOTE_ZH + "\n"
        if not p.get("native_only"):
            native = ""

        if p.get("no_code_note"):
            # AI 重绘不讲「码」，整段省掉
            note_code = ""

        # 菜单块下面那句注解：多数插件是「对当前这一个图层」，AI 重绘是「对当前选区」，
        # 页面数据里可以覆盖（spec_note / spec_note_en）
        layer_note = ((p.get("spec_note_en") or p.get("spec_note")) if en_
                      else p.get("spec_note")) or (
            "These are all the same action, applied to <b>the one layer you have "
            "selected</b>. Layer groups do not work — a group has no pixels of its own, "
            "so the plug-in stops with an explicit error and asks you to merge first."
            if en_ else
            "这几条是同一个动作，处理的是<b>当前选中的那一个图层</b>。图层组不行——"
            "组没有自己的像素，会直接报错并提示先合并。")

        # 三支「AI 预修」磨皮都要连 ComfyUI，但正文讲的是磨皮结构，不适合在里面
        # 扯安装。统一在正文末尾挂一小节，指向 AI 环境那个菜单入口（页面数据里
        # ai_comfy=True 的才挂）。补边那句是它们和 AI 重绘的共同前提，写一遍即可。
        comfy_note = ""
        if p.get("ai_comfy"):
            comfy_note = ("""\n<div class="dl-grid solo"><div class="dl">
  <div class="dl-head"><h3>Prerequisite: a local ComfyUI</h3><span class="pill">AI reference only</span></div>
  <p>The <b>AI reference</b> path talks to a local <b>ComfyUI</b> over HTTP. Not
     installed yet? <b>SuperMrWang → AI → AI Environment…</b> has a one-click installer
     (about 10 GB, unattended) and a start button; the whole flow is on the
     <a href="ai-inpaint.html">AI Inpaint</a> page.</p>
  <p class="muted small">If the server is down this plug-in does not fail: it falls back
     to the local reference automatically and says why in the message. You still get the
     two-layer structure, just without the AI pass.</p>
</div></div>""" if en_ else """\n<div class="dl-grid solo"><div class="dl">
  <div class="dl-head"><h3>前提：本机有个 ComfyUI</h3><span class="pill">只有 AI 参考要</span></div>
  <p>「AI 参考」这条路是跟本机的 <b>ComfyUI</b> 讲 HTTP 的。还没装？
     <b>SuperMrWang → AI → AI 环境…</b> 里有一键安装（约 10 GB，无人值守）和启动
     两个按钮，整个流程见 <a href="ai-inpaint.html">AI 局部重绘</a> 那一页。</p>
  <p class="muted small">服务没开也不会失败：自动退回本地参考，并在提示里说明原因。
     结构照出，只是少掉 AI 那一步。</p>
</div></div>""")

        body_txt = (p.get("body_en") or p["body"]) if en_ else p["body"]

        # 大多数插件的过程参数就是它的全部输入；导出 LUT 反过来，输入在界面上。
        pdb_note = ("A standard PDB procedure; leave an argument empty to take its default."
                    if en_ else "标准 PDB 过程，参数留空走默认值。")
        if p["key"] == "export-lut":
            pdb_note = ("Needs the dialog: the LUT size and the output path are chosen "
                        "there — there are no procedure arguments for them." if en_ else
                        "这个命令必须开界面：LUT 尺寸与输出路径都在对话框里选，没有对应的"
                        "过程参数；批量烘请直接调 <code>lut_bake.py</code>。")

        spec = """<dl class="spec" id="%s-overview">
  <dt>%s</dt>
  <dd><ul class="menu-list">%s</ul><p>%s</p></dd>
  <dt>%s</dt>
  <dd><code class="pdb">%s</code><p>%s</p></dd>
  <dt>%s</dt>
  <dd>%s</dd>
</dl>""" % (lang,
           "Menu location" if en_ else "菜单位置", menu_html,
           layer_note,
           "Scripting" if en_ else "脚本调用", p["pdb"], pdb_note,
           "Dependencies" if en_ else "依赖", dep_html)

        arts, secs = _mark_plugin_sections(
            spec + "\n" + body_txt + comfy_note, lang)
        toc_li = "".join('<li><a href="#%s">%s</a></li>' % (i, html.escape(t))
                         for i, t in secs)

        return """<section class="page-head">
  <p class="eyebrow"><a href="../index.html">%s</a> /
    <a href="../plugins.html">%s</a> / %s</p>
  <h1>%s</h1>
  <div class="meta">
    <code>plugin/%s</code>
    <span class="tag %s">%s</span>
    <span>%s</span>
  </div>
  <p class="lede">%s</p>
</section>
%s%s<div class="article-layout">
  <article class="prose">
%s

%s

%s
  </article>
  <aside class="toc">
    <p class="toc-title">%s</p>
    <ul>
      <li><a href="#%s-overview">%s</a></li>
%s
      <li><a href="#%s-download">%s</a></li>
    </ul>
  </aside>
</div>""" % ("Home" if en_ else "首页",
             "Plug-ins" if en_ else "插件",
             (p.get("area_en") if en_ else p["area"]),
             html.escape(name_en if en_ else p["title"]),
             p["slug"], p["tag"][1],
             p.get("tag_en") if en_ else p["tag"][0],
             p.get("area_en") if en_ else p["area"],
             (p.get("lede_en") or p["lede"]) if en_ else p["lede"],
             native, figure(), arts, dl, note_code,
             "On this page" if en_ else "本页目录",
             lang, "Overview" if en_ else "概览", toc_li,
             lang, "Download" if en_ else "下载") + "\n" + pager

    body = ('<div class="l-zh">%s</div>\n<div class="l-en">%s</div>'
            % (one_lang("zh"), one_lang("en")))
    return page("%s · Python 插件 · gegl-color-ops" % p["title"], body, root="../",
                desc=re.sub(r"<[^>]+>", "", p["lede"])[:120],
                titles=("%s · Python 插件 · gegl-color-ops" % p["title"],
                        "%s · Python plug-ins · gegl-color-ops" % p["title"]),
                desc_en=re.sub(r"<[^>]+>", "", p.get("lede_en") or p["lede"])[:120])


def build_feed(ops, version, posts=None):
    """一个极简 Atom，方便订阅「最近加了什么」：博客长文 + 算子 + Retouch 八个插件。

    Retouch 那八条链到站点里的文章页（插件没有 README 可链），日期用加进来的
    那天，排在新加算子之后。博客排在最前，日期用各自的发布日期。
    """
    entries = []
    for p in (posts or [])[:6]:
        entries.append("""  <entry>
    <title>{title}</title>
    <link href="{site}/blog/{slug}.html"/>
    <id>tag:github.com,2026:post-{slug}</id>
    <updated>{date}T00:00:00Z</updated>
    <summary>{sum}</summary>
  </entry>""".format(title=html.escape("博客 · " + p["title_zh"]),
                     site=SITE, slug=p["slug"], date=p["date"],
                     sum=html.escape(p["lede_zh"][:200])))
    for sp in reversed(PD.PAGES):
        entries.append("""  <entry>
    <title>{title}</title>
    <link href="{site}/plugins/{slug}.html"/>
    <id>tag:github.com,2026:plugin-{slug}</id>
    <updated>2026-11-17T00:00:00Z</updated>
    <summary>{sum}</summary>
  </entry>""".format(title=html.escape("插件 · " + sp["title"]),
                     site=SITE, slug=sp["slug"],
                     sum=html.escape(re.sub(r"<[^>]+>", "", sp["lede"])[:200])))
    for op in reversed(ops):
        entries.append("""  <entry>
    <title>{menu}</title>
    <link href="{repo}/blob/main/ops/{dir}/README.md"/>
    <id>tag:github.com,2026:{oid}</id>
    <updated>2026-11-15T00:00:00Z</updated>
    <summary>{sum}</summary>
  </entry>""".format(menu=html.escape(op["menu"]), repo=REPO, dir=op["dir"],
                     oid=html.escape(op["id"]),
                     sum=html.escape(op["purpose_text"][:200])))
    newest = posts[0]["date"] if posts else "2026-11-19"
    return """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>gegl-color-ops · 博客、算子与插件</title>
  <link href="{site}/"/>
  <updated>{newest}T00:00:00Z</updated>
  <id>tag:github.com,2026:gegl-color-ops</id>
{entries}
</feed>""".format(site=SITE, newest=newest, entries="\n".join(entries))


# --------------------------------------------------------------------------
# 产物
# --------------------------------------------------------------------------

def sh(*cmd):
    return subprocess.run(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True).stdout.strip()


def collect_stats():
    win = os.path.join(DIST, "windows-x64")
    dlls = sorted(f for f in os.listdir(win) if f.endswith(".dll")) if os.path.isdir(win) else []
    lin = os.path.join(DIST, "linux-x64")
    sos = sorted(f for f in os.listdir(lin) if f.endswith(".so")) if os.path.isdir(lin) else []
    missing = sorted({d[:-4] for d in dlls} - {s[:-3] for s in sos})
    # macOS：另一台机器推到 dist/mac 分支，合并进来后 dist/ 里才有，缺了不影响构建
    mac = os.path.join(DIST, "macos-arm64")
    dylibs = sorted(f for f in os.listdir(mac) if f.endswith(".dylib")) \
        if os.path.isdir(mac) else []
    return {"win_files": len(dlls), "dlls": dlls, "win_dir": win,
            "linux_files": len(sos), "sos": sos, "linux_dir": lin,
            "linux_missing": missing,
            "mac_files": len(dylibs), "dylibs": dylibs, "mac_dir": mac}


# 打包用固定时间戳：同一批文件重复打包应当得到同一个 zip，
# 否则每次重建 docs/ 都会因为 mtime 变化刷出一堆二进制改动。
ZIP_EPOCH = (2020, 1, 1, 0, 0, 0)



def _zip_add_i18n(z, prefix):
    """插件包必须带上翻译：插件里的 _() 来自 plugin/_shared/lb_i18n.py，
    少了它 import 就失败，整个插件不加载；.mo 缺了只是回落英文。"""
    src = os.path.join(ROOT, "plugin", "_shared", "lb_i18n.py")
    if os.path.exists(src):
        _zip_add_file(z, src, prefix + "_shared/lb_i18n.py")
    loc = os.path.join(ROOT, "locale")
    for lang in sorted(os.listdir(loc)) if os.path.isdir(loc) else []:
        mo = os.path.join(loc, lang, "LC_MESSAGES", "gegl-color-ops.mo")
        if os.path.exists(mo):
            _zip_add_file(z, mo, "%slocale/%s/LC_MESSAGES/gegl-color-ops.mo"
                          % (prefix, lang))

def _zip_add_setup(z, prefix):
    """AI 插件的安装器：setup-ai.bat 双击用，setup_ai.py 是它的实现；
    setup-comfy.bat / setup_comfy.py 是「已经有 ComfyUI，只缺模型和节点包」
    那条路（setup_ai.py 装完也会调它）。少一个，「一键安装」点下去就只会报
    找不到脚本，而这正是用户拿到插件后最容易卡住的地方。"""
    for name in ("setup-ai.bat", "setup_ai.py",
                 "setup-comfy.bat", "setup_comfy.py"):
        src = os.path.join(ROOT, "tools", name)
        if os.path.exists(src):
            _zip_add_file(z, src, prefix + name)


def _zip_add_file(z, path, arcname):
    info = zipfile.ZipInfo(arcname, date_time=ZIP_EPOCH)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    with open(path, "rb") as f:
        z.writestr(info, f.read())


def _zip_add_text(z, arcname, text):
    info = zipfile.ZipInfo(arcname, date_time=ZIP_EPOCH)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    z.writestr(info, text.encode("utf-8"))


def _sha256_file(path):
    """自己算，不调 sha256sum：Windows 下 os.path.join 会拼出含反斜杠的路径，
    GNU coreutils 见到反斜杠会在整行前加一个 '\\' 做转义，split()[0] 就把这个
    反斜杠也算进摘要值里，页面上展示的校验和因此多一个字符、复制出来是错的。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _zip_one(out_dir, name, files, root_dir, readme):
    path = os.path.join(out_dir, name)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            _zip_add_file(z, os.path.join(root_dir, f), f)
        # 算子名与参数说明走 gettext，翻译目录要和 .dll/.so 放在一起
        loc = os.path.join(ROOT, "locale")
        for lang in sorted(os.listdir(loc)) if os.path.isdir(loc) else []:
            mo = os.path.join(loc, lang, "LC_MESSAGES", "gegl-color-ops.mo")
            if os.path.exists(mo):
                _zip_add_file(z, mo, "locale/%s/LC_MESSAGES/gegl-color-ops.mo" % lang)
        _zip_add_text(z, "安装说明.txt", readme)
        man = os.path.join(DIST, "manifest.csv")
        if os.path.exists(man):
            _zip_add_file(z, man, "manifest.csv")
    sha = _sha256_file(path)
    size = round(os.path.getsize(path) / (1024 * 1024), 1)
    return path, sha, size


def build_zip(stats, out_dir):
    """两个平台各打一个包。Linux 包只在 dist/linux-x64 有产物时才生成。"""
    win_readme = """gegl-color-ops · Windows x64 免编译包
=====================================

把这些 .dll 全部放进：
    %LOCALAPPDATA%\\gegl-0.4\\plug-ins

locale 目录也要一并放进去（放成 ...\\gegl-0.4\\plug-ins\\locale\\zh_CN\\LC_MESSAGES\\）：
不放的话算子名和参数说明全是英文——不是坏了，是找不到翻译就回落英文。

然后完全退出 GIMP 再打开。菜单位置：
    菜单栏顶层的 SuperMrWang（和「颜色」「图层」平级）

验证是否加载成功（gegl.exe 在 GIMP 安装目录的 bin 下，不在 PATH 里就用全路径）：
    gegl --info lb:hsl-levels

共 {n} 个模块。列表见同目录 manifest.csv，校验和见 SHA256SUMS.txt。
源码与算法说明：{repo}

GPL-3.0-or-later
""".format(n=len(stats["dlls"]), repo=REPO)
    name = "gegl-color-ops-windows-x64.zip"
    path, sha, size = _zip_one(out_dir, name, stats["dlls"], stats["win_dir"], win_readme)
    stats.update(zip_name=name, zip_sha=sha, zip_mb=size)

    if stats["sos"]:
        lin_readme = """gegl-color-ops · Linux x86_64 免编译包
======================================

把这些 .so 全部放进（locale 目录一并放进去，算子名与参数说明才会显示中文）：
    ~/.local/share/gegl-0.4/plug-ins

（等价于 ./install.sh 在 Linux 下的默认目标目录。装到系统目录的话是
 /usr/lib/x86_64-linux-gnu/gegl-0.4，需要 sudo。）

然后完全退出 GIMP 再打开。菜单位置：
    菜单栏顶层的 SuperMrWang（和「颜色」「图层」平级）

验证是否加载成功：
    GEGL_PATH="$HOME/.local/share/gegl-0.4/plug-ins" gegl --info lb:hsl-levels

共 {n} 个模块，x86_64，针对 libgegl-0.4 编译（Ubuntu / Debian 系可直接用；
glibc 版本过旧或发行版差异较大时，建议用 ./build.sh 自己编一遍）。
列表见同目录 manifest.csv，校验和见 SHA256SUMS.txt。
源码与算法说明：{repo}

GPL-3.0-or-later
""".format(n=len(stats["sos"]), repo=REPO)
        lname = "gegl-color-ops-linux-x64.zip"
        lpath, lsha, lsize = _zip_one(out_dir, lname, stats["sos"], stats["linux_dir"], lin_readme)
        stats.update(zip_linux_name=lname, zip_linux_sha=lsha, zip_linux_mb=lsize)

    if stats["dylibs"]:
        mac_readme = """gegl-color-ops · macOS arm64 免编译包（Apple Silicon）
====================================================

把这些 .dylib 全部放进：
    ~/Library/Application Support/gegl-0.4/plug-ins

（Homebrew 装的 GIMP 用同一个目录；Intel Mac 不适用，这一包是 arm64 的。）

然后完全退出 GIMP 再打开。菜单位置：
    菜单栏顶层的 SuperMrWang（和「颜色」「图层」平级）

验证是否加载成功：
    gegl --info lb:hsl-levels

共 {n} 个模块，针对 libgegl-0.4 编译（GEGL 0.4.60+ 在 macOS 只认 .dylib）。
列表见同目录 manifest.csv，校验和见 SHA256SUMS.txt。
源码与算法说明：{repo}

GPL-3.0-or-later
""".format(n=len(stats["dylibs"]), repo=REPO)
        mname = "gegl-color-ops-macos-arm64.zip"
        mpath, msha, msize = _zip_one(out_dir, mname, stats["dylibs"],
                                      stats["mac_dir"], mac_readme)
        stats.update(zip_mac_name=mname, zip_mac_sha=msha, zip_mac_mb=msize)

    return path


def main():
    serve = "--serve" in sys.argv
    # --no-clean：不删 docs 直接覆盖。预览面板开着 docs 里的页面时，Windows
    # 上整个目录删不掉（trash 操作会被中止），这时用它重建。代价是已下线的
    # 页面会留在原地，收尾记得核对 git status 里有没有多余文件。
    no_clean = "--no-clean" in sys.argv
    stats = collect_stats()
    ops = load_ops()
    posts = load_posts()
    version = sh("git", "rev-parse", "--short", "HEAD") or "local"

    if os.path.isdir(DOCS) and not no_clean:
        try:
            shutil.rmtree(DOCS)
        except OSError as exc:
            # Windows 上删整个目录偶尔会被中止（有句柄的杀软、预览进程都会导致），
            # 与其整个构建崩掉，不如原地覆盖：新页面照写，下线的页面留在原地。
            print("· 清空 docs 失败（%s），改为原地覆盖；收尾请核对 git status 里"
                  "有没有已下线页面残留" % exc)
            no_clean = True
    os.makedirs(os.path.join(DOCS, "ops"), exist_ok=True)
    os.makedirs(os.path.join(DOCS, "assets"), exist_ok=True)
    os.makedirs(os.path.join(DOCS, "download"), exist_ok=True)

    build_zip(stats, os.path.join(DOCS, "download"))
    stats["plugin_zips"] = build_plugin_zips(os.path.join(DOCS, "download"))
    stats["plugin_bundle"] = build_plugin_bundle(os.path.join(DOCS, "download"))
    stats["all_bundle"] = build_all_bundle(os.path.join(DOCS, "download"), stats)
    stats["skill_zips"] = build_skill_zips(os.path.join(DOCS, "download"))

    # 样式与静态资源（tools/site/en 是英文正文的源文件目录，不是要拷的资源）
    for f in os.listdir(SRC):
        if os.path.isfile(os.path.join(SRC, f)):
            shutil.copy2(os.path.join(SRC, f), os.path.join(DOCS, "assets", f))

    # 插件页的对话框截图（源在 tools/site/plugin-shots，构建时整目录拷进 docs——
    # docs/ 每次都被清空，图不能只放在那儿）
    plug_shots = os.path.join(SRC, "plugin-shots")
    if os.path.isdir(plug_shots):
        shutil.copytree(plug_shots, os.path.join(DOCS, "assets", "plugins"),
                        dirs_exist_ok=True)

    # 博客插图（源在 tools/site/blog-shots/<slug>/，正文用 ../assets/blog/<slug>/x.png 引用）
    blog_shots = os.path.join(SRC, "blog-shots")
    if os.path.isdir(blog_shots):
        shutil.copytree(blog_shots, os.path.join(DOCS, "assets", "blog"),
                        dirs_exist_ok=True)

    # 每个算子：文章页 + 截图
    for op in ops:
        if os.path.isdir(op["assets"]):
            dst = os.path.join(DOCS, "assets", "ops", op["dir"])
            shutil.copytree(op["assets"], dst, dirs_exist_ok=True)

    with open(os.path.join(DOCS, ".nojekyll"), "w"):
        pass

    globals()["VERSION"] = version

    pages = {
        "index.html": build_home(ops, stats, version, posts),
        "overview.html": build_overview(ops, stats, version),
        "ops.html": build_ops_index(ops, version),
        "plugins.html": build_plugins(version, stats),
        "menu.html": build_menu_map(ops, version),
        "blog.html": build_blog(posts),
        "guide.html": build_guide(version, stats),
        "feed.xml": build_feed(ops, version, posts),
    }
    for op in ops:
        pages["ops/%s.html" % op["dir"]] = build_article(op, version)

    # 博客长文：列表按日期倒序，翻页按同一顺序（较新 / 较旧）
    for i, post in enumerate(posts):
        pages["blog/%s.html" % post["slug"]] = build_post(
            post,
            nxt=posts[i - 1] if i else None,
            prev=posts[i + 1] if i + 1 < len(posts) else None)

    # Retouch 里每个组件一篇独立文章；翻页在八篇里循环。
    for i, sp in enumerate(PD.PAGES):
        pages["plugins/%s.html" % sp["slug"]] = build_plugin_article(
            sp, version, stats,
            PD.PAGES[i - 1] if i else None,
            PD.PAGES[i + 1] if i + 1 < len(PD.PAGES) else None)

    for name, text in pages.items():
        path = os.path.join(DOCS, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    total = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fs in os.walk(DOCS) for f in fs)
    print("· docs/ 已生成：%d 个总览页、%d 篇算子文章、%d 篇博客，%d 个资源文件，"
          "共 %.1f MB（含下载包 %.1f MB）"
          % (8, len(ops), len(posts),
             sum(len(fs) for _, _, fs in os.walk(os.path.join(DOCS, "assets"))),
             total / 1048576, stats["zip_mb"]))
    print("· 分类：" + " / ".join("%s %d" % (GROUP_ZH[g][1],
                                            sum(1 for o in ops if o["group"] == g))
                                  for g in SMG.GROUPS))
    print("· 下载包：docs/download/%s（%d 个模块）" % (stats["zip_name"], stats["win_files"]))
    if stats.get("zip_linux_name"):
        print("           docs/download/%s（%d 个模块）"
              % (stats["zip_linux_name"], stats["linux_files"]))
    if stats.get("zip_mac_name"):
        print("           docs/download/%s（%d 个模块）"
              % (stats["zip_mac_name"], stats["mac_files"]))
    for d in (stats.get("plugin_zips") or {}).values():
        print("           docs/download/%s（GIMP 3 Python 插件）" % d["name"])
    for plat, d in (stats.get("plugin_bundle") or {}).items():
        print("           docs/download/%s（插件整包 %d 个 .py + %d 个模块）"
              % (d["name"], d["py_files"], d["mods"]))

    # 构建后自检：站内相对链接必须都能落到文件上。缺图这类死链在浏览器里
    # 只是不显示，肉眼极容易漏过，所以构建时就报出来。
    link = re.compile(r'(?:href|src)="([^"#?]+)"')
    missing = []
    n_pages = 0
    for dp, _, fs in os.walk(DOCS):
        for f in fs:
            if not f.endswith(".html"):
                continue
            n_pages += 1
            page = os.path.join(dp, f)
            with open(page, encoding="utf-8") as fh:
                txt = fh.read()
            for url in link.findall(txt):
                if url.startswith(("http://", "https://", "mailto:", "data:", "//")):
                    continue
                if not os.path.exists(os.path.normpath(os.path.join(dp, url))):
                    missing.append("%s -> %s" % (os.path.relpath(page, DOCS), url))
    if missing:
        print("· 站内死链 %d 条 / %d broken local links：" % (len(missing), len(missing)))
        for m in missing[:20]:
            print("    " + m)
    else:
        print("· 站内链接自检通过：%d 个页面无死链 / %d pages, 0 broken links"
              % (n_pages, n_pages))

    # 构建后自检二：每个插件包必须自洽——.py、它 import 的 _shared 模块，
    # 还有 AI 那支的安装器（ai-setup/）都得在包里。少一样的话，用户解压完
    # 点菜单只会得到一个 ImportError 或「找不到 setup-ai.bat」，而这里全是绿的。
    #
    # 「它 import 的 _shared 模块」不能只信 PLUGIN_SPECS 里手写的 shared：
    # 2026-12-07 三个套皮插件就是规格里漏了 lb_style / op_preview，包发出去
    # 一装就 ImportError，而自检全绿（它只看规格）。所以这里直接扫源码——
    # py 里 import 到的模块名只要在 plugin/_shared/ 下有一份，就必须在包里。
    bad = []
    for sp in PLUGIN_SPECS:
        with zipfile.ZipFile(os.path.join(DOCS, "download", sp["name"])) as z:
            names = set(z.namelist())
        need = spec_files(sp) + ["_shared/" + f for f in
                             ["lb_i18n.py", "lb_dialog.py"] + (sp.get("shared") or [])]
        for mod in sorted(shared_imports_of(os.path.join(sp["src_dir"], sp["py"]))):
            want = "_shared/%s.py" % mod
            if want not in need:
                need.append(want)
        if sp.get("setup"):
            need += ["ai-setup/setup-ai.bat", "ai-setup/setup_ai.py",
                     "ai-setup/setup-comfy.bat", "ai-setup/setup_comfy.py"]
        for n in need:
            if n not in names:
                bad.append("%s 缺少 %s" % (sp["name"], n))
    if bad:
        print("· 插件包自检失败 %d 条 / %d incomplete plug-in zips："
              % (len(bad), len(bad)))
        for b in bad:
            print("    " + b)
    else:
        print("· 插件包自检通过：%d 个包都带齐 .py / _shared / 安装器"
              % len(PLUGIN_SPECS))

    # 构建后自检三：平台数字。dist/ 里的模块数是唯一真源——页面里任何
    # 「N 个 .dll / .so / .dylib」或「N 个模块齐全」都得对上，否则说明某段
    # 文案把旧快照的数写死了（47 / 43 / 28 这种就是这么留下来的）。
    want_mods = {"dll": stats["win_files"], "so": stats["linux_files"],
                 "dylib": stats["mac_files"]}
    ext_re = re.compile(r"(\d+)\s*(?:个\s*)?<code>\.(dll|so|dylib)</code>")
    full_re = re.compile(r"(\d+)\s*个模块齐全")
    drift = []
    for dp, _, fs in os.walk(DOCS):
        for f in fs:
            if not f.endswith(".html"):
                continue
            page = os.path.join(dp, f)
            with open(page, encoding="utf-8") as fh:
                txt = fh.read()
            rel = os.path.relpath(page, DOCS)
            for num, ext in ext_re.findall(txt):
                if int(num) != want_mods[ext]:
                    drift.append("%s：%s 个 .%s（应为 %d）"
                                 % (rel, num, ext, want_mods[ext]))
            for num in full_re.findall(txt):
                if int(num) != stats["win_files"]:
                    drift.append("%s：%s 个模块齐全（应为 %d）"
                                 % (rel, num, stats["win_files"]))
    if drift:
        print("· 平台数字不一致 %d 处 / %d stale counts：" % (len(drift), len(drift)))
        for d in drift[:20]:
            print("    " + d)
    else:
        print("· 平台数字自检通过：每个页面写的模块数都与 dist/ 一致"
              " / every page matches dist/")

    if serve:
        import http.server
        import socketserver
        os.chdir(DOCS)
        with socketserver.TCPServer(("127.0.0.1", 8123), http.server.SimpleHTTPRequestHandler) as s:
            print("· http://127.0.0.1:8123/")
            s.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
