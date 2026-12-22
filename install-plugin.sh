#!/usr/bin/env bash
# 安装 Python 插件到 GIMP 用户插件目录 / install the Python plug-ins
# 用法: ./install-plugin.sh [GIMP用户配置目录]
#   缺省自动挑 AppData/Roaming/GIMP 下最新的 3.x
# plugin/ 下的每个子目录各装一份；带 .disabled 标记的跳过。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_ROOT="$ROOT/plugin"

DST="${1:-}"
if [ -z "$DST" ]; then
  for d in "$APPDATA/GIMP"/3.* "$HOME/AppData/Roaming/GIMP"/3.*; do
    [ -d "$d" ] && DST="$d"
  done
fi
if [ -z "${DST:-}" ]; then
  echo "✗ 找不到 GIMP 用户配置目录，请手动指定：./install-plugin.sh <GIMP目录>" >&2
  exit 1
fi

mkdir -p "$DST/plug-ins"

# 已废弃、但仍可能残留在用户插件目录里的旧目录：直接移出，避免它抢先注册
# 过程名（旧 layer-to-mask 会占住 lb-plugin-layer-to-selection，导致新插件
# 注册失败、菜单少一项）。
RETIRED="gray-mask layer-to-mask"
mkdir -p "$DST/_retired-plugins"
for NAME in $RETIRED; do
  if [ -d "$DST/plug-ins/$NAME" ]; then
    mv "$DST/plug-ins/$NAME" "$DST/_retired-plugins/$NAME-retired-$(date +%Y%m%d%H%M%S)"
    echo "· 移出残留旧插件 $NAME → $DST/_retired-plugins/"
  fi
done

# 顶层每个子目录一个插件；plugin/curves/ 下按色彩空间再分一级，收着五个
# 分色曲线插件（plugin/curves/<色彩空间>/<插件名>/）。GIMP 只认
# plug-ins/<插件名>/ 这一层，所以安装时一律按 basename 平铺——源码多级、
# 运行时一级，两边都不将就。
install_one() {
  local SRC="$1" NAME
  NAME="$(basename "$SRC")"
  # .disabled 标记 = 源码保留但暂时不安装（删掉标记即恢复）
  if [ -f "$SRC/.disabled" ]; then
    echo "· plugin/$NAME 已标记停用（plugin/$NAME/.disabled），跳过"
    echo "  恢复方法：rm plugin/$NAME/.disabled && ./install-plugin.sh"
    return
  fi
  rm -rf "$DST/plug-ins/$NAME"
  cp -r "$SRC" "$DST/plug-ins/$NAME"
  echo "· 已安装到 $DST/plug-ins/$NAME"
}
# 顶层目录（curves 单独处理，避免整目录拷贝把色彩空间子目录一起带进去）
for SRC in "$SRC_ROOT"/*/; do
  [ "$(basename "$SRC")" = "curves" ] && continue
  install_one "$SRC"
done
# curves 本体：只装 curves.py，不带上按色彩空间分类的子目录
if [ -f "$SRC_ROOT/curves/curves.py" ] && [ ! -f "$SRC_ROOT/curves/.disabled" ]; then
  rm -rf "$DST/plug-ins/curves"
  mkdir -p "$DST/plug-ins/curves"
  cp "$SRC_ROOT"/curves/*.py "$DST/plug-ins/curves/" 2>/dev/null || true
  echo "· 已安装到 $DST/plug-ins/curves"
fi
# 分色曲线：plugin/curves/<色彩空间>/<插件名>/ → plug-ins/<插件名>/
for SRC in "$SRC_ROOT"/curves/*/*/; do
  [ -d "$SRC" ] || continue
  install_one "$SRC"
done

# 翻译目录：plugin/_shared/lb_i18n.py 从 plug-ins/_shared 往上找 locale，
# 所以放在 plug-ins/locale 就能被命中。
if [ -d "$ROOT/locale" ]; then
  mkdir -p "$DST/plug-ins/locale"
  cp -r "$ROOT/locale/." "$DST/plug-ins/locale/"
  echo "· 已复制翻译目录（$(ls "$ROOT/locale" | tr '\n' ' ')）"
fi

# 一键装 ComfyUI 的安装器：插件里「AI 环境…」这个菜单项按 <插件目录>/ai-setup/
# 找它，找不到就只能让用户自己去翻仓库。所以安装时一定跟着拷过去。
# setup_comfy.py 是「补模型 / 装节点包」那条路（setup_ai 装完 ComfyUI 会调它），
# 单独拷一份是因为拿到单支插件包的人没有仓库里的 tools/。
if [ -f "$ROOT/tools/setup-ai.bat" ] && [ -f "$ROOT/tools/setup_ai.py" ]; then
  mkdir -p "$DST/plug-ins/ai-setup"
  cp "$ROOT/tools/setup-ai.bat" "$ROOT/tools/setup_ai.py" "$DST/plug-ins/ai-setup/"
  for f in setup_comfy.py setup-comfy.bat; do
    [ -f "$ROOT/tools/$f" ] && cp "$ROOT/tools/$f" "$DST/plug-ins/ai-setup/"
  done
  echo "· 已复制 AI 安装器 → $DST/plug-ins/ai-setup/（菜单 SuperMrWang → AI → AI Environment）"
fi
echo "· 重启 GIMP 后生效（菜单栏顶层多一个 SuperMrWang，与「颜色」「图层」平级）："
echo "    SuperMrWang → Convert    按起点分 Channel / Selection / Mask / Path / Layer 五个子菜单"
echo "                             Channel / Selection / Mask / Path 十二向互转（零参数，点一下直接跑）"
echo "    SuperMrWang → Mask       Alpha Curves（通道 → Alpha + alpha 曲线）/ Color Range（色彩范围）"
echo "                             Channel to Mask（通道 → 图层蒙版）"
echo "    SuperMrWang → Curves     LAB / LCh / HSV / HSB / HSI / HSY / CMYK Curves + LCh Pull（自绘曲线编辑器，渐变底板 + 直方图 + 可调网格 + 取色器，拖动即预览，可平铺所有通道，主线按分量配色）"
echo "                             最大值 / 最小值（膨胀 / 腐蚀，半径 1–100，蒙版扩边收边）"
echo "                             抠图 / 移除背景（本地：四边泛洪；AI：ComfyUI 的 RMBG-2.0）"
echo "                             选择并遮住（精修边缘：吸附/平滑/羽化/对比度/移动边缘/去色边）"
echo "    SuperMrWang → Blend      应用图像 / 计算"
echo "    SuperMrWang → Layer      图层样式（投影/内阴影/外发光/内发光/斜面浮雕/光泽/三种叠加/描边，
                             结果是一组可编辑图层，投影在外、内阴影在内；
                             对话框底部「Style code」可复制/粘贴整份样式到别的图层）"
echo "    SuperMrWang → Color/Hue  色相 / 饱和度（全图 + 六个色环区间，一排色块选组 + 三个滑块 + 会变的色相环）"
echo "                              HSL 八段色相（RAW 编辑器风格：八个色相段各记一套 H/S/L，三个滑块 + 会变的色相带，全局羽化 / 饱和度下限）"
echo "                              色彩均衡器（Color Equalizer：三条彩虹长条 × 8 节点，色相 / 饱和度 / 明度，节点位置整体平移，取色自动对齐，拖动即预览）"
echo "    SuperMrWang → Color/Look 清晰度 / 去朦胧（中频对比 + 暗通道去雾，一个算子两个滑块）"
echo "                             渐变映射（非破坏性：读 GIMP 自带渐变列表，每行色带预览，选中即挂活滤镜；亮度源 / 插值 / 强度 / 反转，色标存进滤镜随 XCF 走）"
echo "                             AgX 色调映射（原色内缩 + 对数曝光 S 曲线 + 保色相 + 外扩；四预设 / 八滑块 / 真实曲线图，非破坏活滤镜）"
echo "    SuperMrWang → Color/Grade 色阶（直方图 + 通道切换 + 输入黑白灰 / 输出黑白，预设与 Auto，非破坏滤镜，可平铺所有通道）
                             分量色阶（Lab / LCh / HSL / HSB / HSI / HSY / CMYK 七支，同一套 PS 版式，可平铺所有通道）
                             分离色调（暗部/亮部两个色轮 + 平衡/过渡，非破坏滤镜）"
echo "                             替换颜色（取样色 + 模糊度在 Lab 里圈选区，只改选区色相 / 饱和度 / 明度；色带显示取样→结果，非破坏活滤镜）"
echo "                             点颜色（吸管取色，按 色相 / 饱和度 / 明度 三轴范围 + 平滑度圈选区，只改圈内三轴偏移；色带显示取样→结果，非破坏活滤镜）"
echo "                             可选颜色（九组色域各记一套 C/M/Y/K，3×3 选色带 + 四个滑块）"
echo "    SuperMrWang → Distort    镜头校正（畸变 k1/k2 + 暗角 + 横向色差，一次重采样，四角自动兜住）
                              Displace（按位移图重采样）/ 木偶变形（放钉子拖动，MLS 网格变形）
                             自由变形（贝塞尔网格 + 把手：拖交点改形状，拖把手弯网格线，Alt+点击加分割线）
                             消失点（拖四边形标出透视平面：贴图进去 / 拉正成矩形 / 折成台阶）"
echo "    SuperMrWang → Export     3D LUT…（把当前图层的滤镜栈烘成 .cube，可给视频 / 别的图用）"
echo "    SuperMrWang → AI         AI Inpaint（选区 + 提示词 → 本机 ComfyUI 重绘，需要 ComfyUI 在跑）"
echo "                             AI Inpaint (Advanced)（全参数，含底模下拉）"
echo "                             AI Expand（扩画布，扩出来的那圈让 AI 画满）"
echo "                             AI Upscale（超分放大 2~4 倍，需 upscale_models 里有权重）"
echo "                             AI Environment（手选 ComfyUI 目录 / 自动启动 / 一键装 / 看模型清单）"
echo "    SuperMrWang → Tools      超级色板（常驻取色面板：基色 → 整套同色系，点一下换前景色）
                              环形色板（色相环取色：环管色相，明度/饱和度两根滑块）
                              渐变编辑器（PS 风格：下方颜色标 / 上方不透明度标，点色带加标、拖动、双击改色、右键删除；存进 GIMP 用户渐变目录的原生 .ggr 并刷新渐变列表）"
echo "    滤镜 / 图层菜单顶层      以插件界面编辑（与 SuperMrWang 组平级；双击滤镜只会开算子
                              通用框，这一项认出图层上的 lb: 滤镜，再把对应的插件对话框
                              拉起来。覆盖色阶八支 / 色相饱和度 / 黑白 / 通道混合器 /
                              清晰度去朦胧 / 可选颜色 / 曲线八支 / 镜头校正 /
                              照片滤镜 / 分离色调 / 网格变形 / 木偶变形 / HSL 八段色相 /
                              渐变映射 / AgX / 替换颜色 / 点颜色，共 33 个算子）"
echo "    SuperMrWang → Retouch          三个磨皮各自成对子菜单（普通版 + AI 预修）：Neutral Grey / Dodge & Burn / Frequency Separation"
echo "    SuperMrWang → Observe    观察层（黑白 / 陡峭曲线 / 波浪曲线 / 饱和度 / 阈值 / 海报化，零参数点了就建）
                             直方图观察（九个色彩空间切着看分布 + 取色联动，可插入为图层）
                             色彩空间示波器（Lab 点云 + sRGB 色域 + 聚类占比）"
echo "    SuperMrWang → Retouch/Classic  蓝通道 / 智能 / 表面磨皮 / 质感还原 / 三频分离 / 高反差锐化（本地算法）"
echo "    SuperMrWang → Blend      一键换天（泛洪认天空 + 边缘去污 + 影调匹配 + 前景重打光）"
echo "    图层右键 → SuperMrWang → Convert / Mask / Retouch   与上面同样的分组，只留单层能用的"
echo "    通道右键 → SuperMrWang → Convert / Mask             以通道为源的那几项，点的哪条就用哪条"
echo "  （gray-mask 已被 layer-to-* 取代，标记停用）"
