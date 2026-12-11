# -*- coding: utf-8 -*-
"""直方图直接编辑映射层的离线回归 —— 不需要 GIMP。

跑法：python tools/check_hist_edit.py
覆盖：八空间的属性名/量程照抄算子、RGB 三套命名、Lab 大写 L 与收窄量程、
LCh 的 133→132、状态回读/生成、手柄换算、拖三角的钳位与互不相交。
"""
import importlib.util
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SHARED = os.path.join(ROOT, 'plugin', '_shared')
sys.path.insert(0, _SHARED)

spec = importlib.util.spec_from_file_location(
    'hist_edit', os.path.join(_SHARED, 'hist_edit.py'))
HE = importlib.util.module_from_spec(spec)
sys.modules['hist_edit'] = HE
spec.loader.exec_module(HE)

OK = 0


def ck(cond, msg):
    global OK
    if cond:
        OK += 1
        return
    print('FAIL  %s' % msg)
    raise SystemExit(1)


def near(a, b, tol=1e-6):
    return abs(float(a) - float(b)) <= tol


# ---- 空间覆盖 ---------------------------------------------------------------
EXPECTED = {
    'rgb': 'lb:levels',
    'hsv': 'lb:hsb-levels',
    'hsl': 'lb:hsl-levels',
    'hsi': 'lb:hsi-levels',
    'hsy': 'lb:hsy-levels',
    'lab': 'lb:lab-levels',
    'lch': 'lb:lch-levels',
    'cmyk': 'lb:cmyk-levels',
}
ck(set(HE.SPACES) == set(EXPECTED), 'exactly eight editable spaces')
for key, op in EXPECTED.items():
    ck(HE.editable(key) is True, '%s is editable' % key)
    ck(HE.op_of(key) == op, '%s maps to %s' % (key, op))
ck(HE.editable('xyz') is False, 'XYZ is read-only')
ck(HE.op_of('xyz') is None, 'XYZ has no operator')
ck(HE.space('xyz') is None and HE.comp_of('xyz', 'x') is None,
   'XYZ has no edit spec')
ck(HE.props_of('xyz', {}) == {}, 'XYZ generates no properties')

# ---- 每个可编辑空间：分量数、属性名、默认落点 -------------------------------
COMP_COUNT = {'rgb': 3, 'hsv': 3, 'hsl': 3, 'hsi': 3,
              'hsy': 3, 'lab': 3, 'lch': 3, 'cmyk': 4}
for key, n in COMP_COUNT.items():
    sp = HE.space(key)
    ck(len(sp['comps']) == n, '%s has %d comps' % (key, n))
    st = HE.default_state(key)
    ck(set(st) == set(c['name'] for c in sp['comps']),
       '%s default_state covers all comps' % key)
    for c in sp['comps']:
        s = st[c['name']]
        ck(set(s) == set(HE.FIVE), '%s/%s five fields' % (key, c['name']))
        # 默认黑白场必须是恒等：黑=量程左端，白=量程右端，gamma=1
        ck(near(s['gamma'], 1.0), '%s/%s default gamma 1' % (key, c['name']))
        for f in ('in_black', 'out_black'):
            ck(near(s[f], c['rng'][f][0]),
               '%s/%s default %s at lo' % (key, c['name'], f))
        for f in ('in_white', 'out_white'):
            ck(near(s[f], c['rng'][f][1]),
               '%s/%s default %s at hi' % (key, c['name'], f))
        # 任何字段的值都必须落在算子 value_range 内，否则 GEGL 整条丢弃
        for f in HE.FIVE:
            lo, hi = c['rng'][f]
            ck(lo - 1e-9 <= s[f] <= hi + 1e-9,
               '%s/%s/%s default in range' % (key, c['name'], f))
        # 属性名 = 前缀 + 后缀，且后缀来自该分量的命名风格
        for f in HE.FIVE:
            a = HE.attr(c, f)
            ck(a.startswith(c['prefix']),
               '%s/%s attr %s carries prefix' % (key, c['name'], a))
            ck(a == c['prefix'] + c['style'][f],
               '%s/%s attr %s matches style' % (key, c['name'], a))

# ---- RGB：low/high 命名 + 三通道前缀 ----------------------------------------
rgb = HE.space('rgb')
for name, prefix in (('r', 'red_'), ('g', 'green_'), ('b', 'blue_')):
    c = HE.comp_of('rgb', name)
    ck(c['prefix'] == prefix, 'rgb/%s prefix %s' % (name, prefix))
    ck(HE.attr(c, 'in_black') == prefix + 'in_low',
       'rgb/%s in_black -> in_low' % name)
    ck(HE.attr(c, 'in_white') == prefix + 'in_high',
       'rgb/%s in_white -> in_high' % name)
    ck(HE.attr(c, 'gamma') == prefix + 'in_gamma',
       'rgb/%s gamma -> in_gamma' % name)
    ck(HE.attr(c, 'out_black') == prefix + 'out_low',
       'rgb/%s out_black -> out_low' % name)
    ck(HE.attr(c, 'out_white') == prefix + 'out_high',
       'rgb/%s out_white -> out_high' % name)
    # 不能混入 black/white 后缀
    ck('in_black' not in [HE.attr(c, f) for f in HE.FIVE],
       'rgb/%s has no _in_black property' % name)

rgb_props = HE.props_of('rgb', HE.default_state('rgb'))
ck(len(rgb_props) == 15, 'rgb generates 3x5 properties')
for k in rgb_props:
    ck('_in_low' in k or '_in_high' in k or '_in_gamma' in k or
       '_out_low' in k or '_out_high' in k,
       'rgb property %s uses low/high style' % k)

# ---- HSV：V 前缀是 b_，不是 v_ ----------------------------------------------
hsv_v = HE.comp_of('hsv', 'v')
ck(hsv_v['prefix'] == 'b_', 'hsv/V maps to b_ prefix')
ck(HE.attr(hsv_v, 'in_black') == 'b_in_black', 'hsv/V -> b_in_black')
ck(HE.comp_of('hsv', 'h')['prefix'] == 'h_', 'hsv/H -> h_')
ck(HE.comp_of('hsv', 's')['prefix'] == 's_', 'hsv/S -> s_')

# ---- Lab：大写 L、a/b 收窄的输入黑白场 --------------------------------------
lab_l = HE.comp_of('lab', 'l')
ck(lab_l['prefix'] == 'L_', 'lab/L uses uppercase L_')
ck(HE.attr(lab_l, 'in_black') == 'L_in_black', 'lab/L -> L_in_black')
ck(lab_l['rng']['in_black'] == (0.0, 95.0), 'lab/L in_black range 0..95')
ck(lab_l['rng']['in_white'] == (5.0, 100.0), 'lab/L in_white range 5..100')
ck(lab_l['rng']['out_black'] == (0.0, 100.0), 'lab/L out range 0..100')
# 手柄横轴仍是 0..100，跟 babl 的 L* 对齐
ck(lab_l['lo'] == 0.0 and lab_l['hi'] == 100.0, 'lab/L handle axis 0..100')
for nm in ('a', 'b'):
    c = HE.comp_of('lab', nm)
    ck(c['prefix'] == nm + '_', 'lab/%s prefix lowercase %s_' % (nm, nm))
    ck(c['rng']['in_black'] == (-128.0, 120.0),
       'lab/%s in_black range -128..120' % nm)
    ck(c['rng']['in_white'] == (-120.0, 127.0),
       'lab/%s in_white range -120..127' % nm)
    ck(c['rng']['out_black'] == (-128.0, 127.0),
       'lab/%s out range -128..127' % nm)
    ck(c['lo'] == -128.0 and c['hi'] == 127.0,
       'lab/%s handle axis -128..127' % nm)

# ---- LCh：C 横轴 133、属性 132 ----------------------------------------------
lch_c = HE.comp_of('lch', 'c')
ck(lch_c['lo'] == 0.0 and lch_c['hi'] == 133.0, 'lch/C handle axis 0..133')
ck(lch_c['rng']['in_black'] == (0.0, 132.0), 'lch/C in_black range 0..132')
ck(lch_c['rng']['in_white'] == (0.0, 132.0), 'lch/C in_white range 0..132')
ck(HE.clamp(lch_c, 'in_white', 133.0) == 132.0,
   'lch/C clamps 133 down to 132 before write')
ck(HE.default_state('lch')['c']['in_white'] == 132.0,
   'lch/C default stays at the operator hi 132')

# ---- gamma 量程：所有算子都收在 0.1..4.0 ------------------------------------
for key in EXPECTED:
    for c in HE.space(key)['comps']:
        ck(c['rng']['gamma'] == (0.1, 4.0),
           '%s/%s gamma range 0.1..4' % (key, c['name']))

# ---- 状态回读 ---------------------------------------------------------------
class FakeCfg(object):
    def __init__(self, d):
        self._d = d

    def get_property(self, name):
        if name not in self._d:
            raise KeyError(name)
        return self._d[name]


lab_props = {
    'L_in_black': 12.0, 'L_in_white': 88.0, 'L_gamma': 1.4,
    'L_out_black': 3.0, 'L_out_white': 97.0,
    'a_in_black': -100.0, 'a_in_white': 110.0, 'a_gamma': 0.9,
    'a_out_black': -120.0, 'a_out_white': 120.0,
    # b 通道故意缺席：应回退到默认
}
st = HE.state_from_config('lab', FakeCfg(lab_props))
ck(near(st['l']['in_black'], 12.0), 'read back L in_black')
ck(near(st['l']['gamma'], 1.4), 'read back L gamma')
ck(near(st['a']['in_white'], 110.0) if False else near(st['a']['in_white'], 110.0),
   'read back a in_white')
ck(near(st['b']['in_black'], -128.0),
   'missing property falls back to default')
# 回读的值再生成属性，必须原样写回（往返一致）
rt = HE.props_of('lab', st)
ck(near(rt['L_in_black'], 12.0) and near(rt['a_in_white'], 110.0),
   'state -> props round trip')
# 越界回读要钳到合法范围（GEGL 自己不会给越界值，这里测防御）
bad = HE.state_from_config('lab', FakeCfg({'L_in_black': 999.0}))
ck(near(bad['l']['in_black'], 95.0), 'read-back clamps to value_range')

# ---- 手柄换算 ---------------------------------------------------------------
c = HE.comp_of('lab', 'l')
ck(near(HE.x_of(c, 0.0, 200), 0.0), 'x_of at lo')
ck(near(HE.x_of(c, 100.0, 200), 200.0), 'x_of at hi')
ck(near(HE.x_of(c, 50.0, 200), 100.0), 'x_of at mid')
ck(near(HE.value_at(c, 100.0, 200), 50.0), 'value_at at mid')
ck(near(HE.value_at(c, -50.0, 200), 0.0), 'value_at clamps left')
ck(near(HE.value_at(c, 999.0, 200), 100.0), 'value_at clamps right')

ca = HE.comp_of('lab', 'a')
ck(near(HE.x_of(ca, 0.0, 255), 128.0), 'a* zero sits at centre of axis')
ck(near(HE.value_at(ca, 128.0, 255), -1.0, 1.0), 'centre maps near a*=0')

# mid/gamma 互逆
for g in (0.5, 0.8, 1.0, 1.3, 2.0, 3.5):
    m = HE.mid_of(20.0, 90.0, g)
    g2 = HE.gamma_from_mid(m, 20.0, 90.0)
    ck(near(g, g2, 1e-4), 'mid/gamma round trip at gamma=%s' % g)
ck(HE.mid_of(20, 90, 2.0) < 55.0, 'gamma>1 puts grey point left')

# ---- 拖三角：钳位与互不相交 --------------------------------------------------
st2 = HE.default_state('rgb')
r2 = st2['r']                      # 单个分量的五字段字典
c2 = HE.comp_of('rgb', 'r')
v = HE.set_input(c2, r2, 'in_black', 100.0)
ck(near(v, 100.0), 'drag black to 100')
v = HE.set_input(c2, r2, 'in_white', 40.0)
ck(v >= r2['in_black'] + 1.0, 'drag white cannot cross black')
v = HE.set_input(c2, r2, 'in_black', 900.0)
ck(near(v, r2['in_white'] - 1.0),
   'drag black clamps below white even when target exceeds range')
v = HE.set_input(c2, r2, 'gamma', 0.0)
ck(0.1 <= v <= 4.0, 'gamma clamps to 0.1..4')
v = HE.set_input(c2, r2, 'gamma', 999.0)
ck(0.1 <= v <= 4.0, 'gamma clamps high too')
ck(r2['out_black'] == 0.0 and r2['out_white'] == 255.0,
   'input drag never touches output levels')

# Lab L 的黑场拖到 100 必须钳到 95（算子上限），不能写 100
st3 = HE.default_state('lab')
l3 = st3['l']
v = HE.set_input(lab_l, l3, 'in_black', 100.0)
ck(near(v, 95.0), 'lab/L black drag clamps to 95')
# LCh C 白场拖到横轴最右 133 必须钳到 132
st4 = HE.default_state('lch')
c4 = st4['c']
v = HE.set_input(lch_c, c4, 'in_white', 133.0)
ck(near(v, 132.0), 'lch/C white drag clamps to 132')

# ---- Auto 端点 --------------------------------------------------------------
bins = [0] * 256
for i in range(50, 150):
    bins[i] = 10
a, b = HE.auto_endpoints(bins, 0, 255)
ck(a >= 45 and a <= 60, 'auto black near 0.5 percentile')
ck(b >= 140 and b <= 150, 'auto white near 99.5 percentile')
ck(HE.auto_endpoints([0] * 256, 0, 255) == (0, 255),
   'empty histogram keeps full range')

print('OK  %d assertions' % OK)
