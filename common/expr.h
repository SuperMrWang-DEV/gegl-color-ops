/* ===========================================================================
 * SuperMrWang · 公共头文件 / shared header
 * ---------------------------------------------------------------------------
 * 文件       common/expr.h
 * 用途       一个够用就好的逐像素表达式引擎：把 `0.5 + 0.6*(r - 0.5)` 这种
 *            字符串编译成一串栈指令，再对每个像素求值。
 *            A small per-pixel expression engine: compile a string such as
 *            `0.5 + 0.6*(r - 0.5)` into a stack program and evaluate it per
 *            pixel.
 * 为什么自己写   Affinity Photo 的 Equations / Procedural Texture 是它独有的
 *            两个滤镜，PS 与 GIMP 都没有对应的东西（GIMP 只有 Script-Fu，
 *            那是给整幅图写脚本，不是给每个像素写公式）。要复刻就得有个能
 *            编译公式的东西，而为了这点功能去链 Lua 或 TinyExpr 不值得：
 *            这里只有 tokenizer + 递归下降 + 一个 switch。
 *            Affinity's Equations and Procedural Texture have no counterpart
 *            in Photoshop or GIMP. GIMP has Script-Fu, but that scripts the
 *            whole image, not each pixel. This is a tokenizer, a recursive
 *            descent parser and one switch — small enough to keep in-tree.
 * 设计       · 编译成 RPN（逆波兰）而不是 AST：求值时只有一次数组遍历，
 *              没有指针追逐，缓存友好。
 *            · 常数放独立池，指令里只存索引（gint32），指令 8 字节。
 *            · 变量用位图记下来，调用方可以据此跳过没用到的输入。
 *            · 编译失败不抛异常，只把 ok 置 FALSE 并写一句 err；调用方
 *              决定是原样透传还是报错。
 * 用法       LbExpr e; LbExprCtx c;
 *            if (lb_expr_compile (&e, "r*0.5 + g*0.5")) {
 *              c.v[LB_V_R] = ...;
 *              v = lb_expr_eval (&e, &c);
 *            }
 *            lb_expr_free (&e);
 * 线程安全   编译与求值都不碰全局状态（噪声的种子走 ctx），可以多线程
 *            同时求值同一个已编译的 LbExpr。
 * license    GPL-3.0-or-later，见工程根目录 LICENSE
 * ======================================================================== */

#ifndef LB_EXPR_H
#define LB_EXPR_H

#include <glib.h>
#include <math.h>
#include <string.h>

/* --------------------------------------------------------------- 变量 --- */

/* 表达式里能引用的名字。顺序变了要同步 lb_vars[]。
 * 前四个是当前像素的分量，x/y 是像素坐标，w/h 是整幅尺寸，
 * u/v 是归一化坐标（0..1，像素中心），seed 是给噪声用的偏移。 */
enum
{
  LB_V_R = 0,
  LB_V_G,
  LB_V_B,
  LB_V_A,
  LB_V_X,
  LB_V_Y,
  LB_V_W,
  LB_V_H,
  LB_V_U,
  LB_V_V,
  LB_V_SEED,
  LB_V_COUNT
};

typedef struct
{
  gdouble v[LB_V_COUNT];
} LbExprCtx;

/* --------------------------------------------------------------- 指令 --- */

enum
{
  LB_EX_CONST = 1,
  LB_EX_VAR,
  LB_EX_ADD,
  LB_EX_SUB,
  LB_EX_MUL,
  LB_EX_DIV,
  LB_EX_MOD,
  LB_EX_POW,
  LB_EX_NEG,
  LB_EX_NOT,
  LB_EX_LT,
  LB_EX_GT,
  LB_EX_LE,
  LB_EX_GE,
  LB_EX_EQ,
  LB_EX_NE,
  LB_EX_AND,
  LB_EX_OR,
  LB_EX_SELECT,          /* cond ? a : b，栈上是 cond, a, b */
  LB_EX_FN               /* arg = LB_F_* */
};

typedef struct
{
  guint8 op;
  gint32 arg;
} LbIns;

typedef struct
{
  LbIns   *code;
  gint     n;
  gint     cap;
  gdouble *k;            /* 常数池 */
  gint     nk;
  gint     kcap;
  guint32  vars;         /* 位图：1 << LB_V_* */
  gboolean ok;
  gchar    err[160];
} LbExpr;

/* ------------------------------------------------------------- 函数表 --- */

/* 顺序必须与 lb_expr_eval() 里的 switch 一致。 */
enum
{
  LB_F_ABS = 0,
  LB_F_FLOOR,
  LB_F_CEIL,
  LB_F_ROUND,
  LB_F_TRUNC,
  LB_F_SIGN,
  LB_F_SQRT,
  LB_F_EXP,
  LB_F_LOG,
  LB_F_LOG10,
  LB_F_SIN,
  LB_F_COS,
  LB_F_TAN,
  LB_F_ASIN,
  LB_F_ACOS,
  LB_F_ATAN,
  LB_F_FRACT,
  LB_F_ATAN2,
  LB_F_POW,
  LB_F_MIN,
  LB_F_MAX,
  LB_F_MOD,
  LB_F_STEP,
  LB_F_CLAMP,
  LB_F_MIX,
  LB_F_SMOOTHSTEP,
  LB_F_IF,
  LB_F_NOISE,
  LB_F_CELL,
  LB_F_FBM,
  LB_F_TURB,
  LB_F_COUNT
};

typedef struct
{
  const gchar *name;
  gint         arity;
} LbFnDef;

static const LbFnDef lb_fns[LB_F_COUNT] = {
  { "abs",        1 }, { "floor",     1 }, { "ceil",      1 },
  { "round",      1 }, { "trunc",     1 }, { "sign",      1 },
  { "sqrt",       1 }, { "exp",       1 }, { "log",       1 },
  { "log10",      1 }, { "sin",       1 }, { "cos",       1 },
  { "tan",        1 }, { "asin",      1 }, { "acos",      1 },
  { "atan",       1 }, { "fract",     1 },
  { "atan2",      2 }, { "pow",       2 }, { "min",       2 },
  { "max",        2 }, { "mod",       2 }, { "step",      2 },
  { "clamp",      3 }, { "mix",       3 }, { "smoothstep", 3 },
  { "if",         3 },
  { "noise",      2 }, { "cell",      2 }, { "fbm",       2 },
  { "turb",       2 },
};

/* --------------------------------------------------------------- 噪声 --- */

/* 整数哈希（Murmur3 的 finalizer）。同一个 (ix, iy) 永远给同一个数，
 * 换机器、换线程都一样 —— 噪点纹理要可复现。 */
static inline guint32
lb_expr_hash (guint32 x)
{
  x ^= x >> 16;
  x *= 0x7feb352du;
  x ^= x >> 15;
  x *= 0x846ca68bu;
  x ^= x >> 16;
  return x;
}

static inline gdouble
lb_expr_hash01 (gint ix, gint iy)
{
  guint32 h = lb_expr_hash ((guint32) ix * 374761393u +
                            (guint32) iy * 668265263u);
  return (gdouble) (h >> 8) / 16777215.0;
}

/* 值噪声：格点随机值 + smoothstep 双线性插值。
 * 用 smoothstep 而不是线性插值：线性插值在格线上有折痕，放大后能看出方块。 */
static inline gdouble
lb_expr_vnoise (gdouble x, gdouble y)
{
  gdouble fx = floor (x), fy = floor (y);
  gint    ix = (gint) fx, iy = (gint) fy;
  gdouble tx = x - fx, ty = y - fy;
  gdouble a, b, c, d, sx, sy;

  tx = tx * tx * (3.0 - 2.0 * tx);
  ty = ty * ty * (3.0 - 2.0 * ty);

  a = lb_expr_hash01 (ix,     iy);
  b = lb_expr_hash01 (ix + 1, iy);
  c = lb_expr_hash01 (ix,     iy + 1);
  d = lb_expr_hash01 (ix + 1, iy + 1);

  sx = a + (b - a) * tx;
  sy = c + (d - c) * tx;
  return sx + (sy - sx) * ty;
}

/* 分形布朗运动：四层值噪声，频率翻倍、幅度减半。
 * 归一化到 0..1（除以权重和），这样调层数不会整体变亮变暗。 */
static inline gdouble
lb_expr_fbm (gdouble x, gdouble y)
{
  gdouble sum = 0.0, amp = 0.5, norm = 0.0;
  gint    i;

  for (i = 0; i < 4; i++)
    {
      sum  += amp * lb_expr_vnoise (x, y);
      norm += amp;
      x *= 2.0;
      y *= 2.0;
      amp *= 0.5;
    }
  return sum / norm;
}

/* 湍流：同样四层，但取 |2n-1|，所以有折线感、更「云」。
 * 不归一化到 0..1 —— 绝对值均值约 0.5，峰值会到 1，留着给表达式自己 clamp。 */
static inline gdouble
lb_expr_turb (gdouble x, gdouble y)
{
  gdouble sum = 0.0, amp = 0.5, norm = 0.0;
  gint    i;

  for (i = 0; i < 4; i++)
    {
      sum  += amp * fabs (2.0 * lb_expr_vnoise (x, y) - 1.0);
      norm += amp;
      x *= 2.0;
      y *= 2.0;
      amp *= 0.5;
    }
  return sum / norm;
}

/* --------------------------------------------------------------- 词法 --- */

enum
{
  LB_T_END = 0,
  LB_T_NUM,
  LB_T_NAME,
  LB_T_LP,
  LB_T_RP,
  LB_T_COMMA,
  LB_T_QUEST,
  LB_T_COLON,
  LB_T_NOT,
  LB_T_BINOP,
  LB_T_BAD
};

/* 二元运算的优先级。数值越大越紧。 */
enum
{
  LB_B_OR = 1,
  LB_B_AND,
  LB_B_EQ,
  LB_B_NE,
  LB_B_LT,
  LB_B_GT,
  LB_B_LE,
  LB_B_GE,
  LB_B_ADD,
  LB_B_SUB,
  LB_B_MUL,
  LB_B_DIV,
  LB_B_MOD,
  LB_B_POW
};

typedef struct
{
  const gchar *s;
  gint         i;
  gint         tok;
  gint         op;
  gdouble      num;
  gchar        name[24];
  gint         depth;
  LbExpr      *e;
} LbParse;

static const gint lb_prec[LB_B_POW + 1] = {
  0,
  1, 2,             /* or and */
  3, 3,             /* == != */
  4, 4, 4, 4,       /* < > <= >= */
  5, 5,             /* + - */
  6, 6, 6,          /* * / % */
  9                 /* ^（右结合，见 parse_unary） */
};

static const guint8 lb_binop_ex[LB_B_POW + 1] = {
  0,
  LB_EX_OR, LB_EX_AND,
  LB_EX_EQ, LB_EX_NE,
  LB_EX_LT, LB_EX_GT, LB_EX_LE, LB_EX_GE,
  LB_EX_ADD, LB_EX_SUB,
  LB_EX_MUL, LB_EX_DIV, LB_EX_MOD,
  LB_EX_POW
};

static inline void
lb_parse_next (LbParse *p)
{
  const gchar *s = p->s;

  while (s[p->i] == ' ' || s[p->i] == '\t' ||
         s[p->i] == '\n' || s[p->i] == '\r')
    p->i++;

  if (s[p->i] == '\0')
    {
      p->tok = LB_T_END;
      return;
    }

  if (g_ascii_isdigit (s[p->i]) ||
      (s[p->i] == '.' && g_ascii_isdigit (s[p->i + 1])))
    {
      gchar *end = NULL;

      p->num = g_ascii_strtod (s + p->i, &end);
      p->i   = (gint) (end - s);
      p->tok = LB_T_NUM;
      return;
    }

  if (g_ascii_isalpha (s[p->i]) || s[p->i] == '_')
    {
      gint n = 0;

      while (g_ascii_isalnum (s[p->i]) || s[p->i] == '_')
        {
          if (n < (gint) sizeof (p->name) - 1)
            p->name[n++] = s[p->i];
          p->i++;
        }
      p->name[n] = '\0';
      p->tok     = LB_T_NAME;
      return;
    }

  p->tok = LB_T_BINOP;
  switch (s[p->i])
    {
    case '(': p->i++; p->tok = LB_T_LP;      return;
    case ')': p->i++; p->tok = LB_T_RP;      return;
    case ',': p->i++; p->tok = LB_T_COMMA;   return;
    case '?': p->i++; p->tok = LB_T_QUEST;   return;
    case ':': p->i++; p->tok = LB_T_COLON;   return;
    case '+': p->i++; p->op  = LB_B_ADD;     return;
    case '-': p->i++; p->op  = LB_B_SUB;     return;
    case '*': p->i++; p->op  = LB_B_MUL;     return;
    case '/': p->i++; p->op  = LB_B_DIV;     return;
    case '%': p->i++; p->op  = LB_B_MOD;     return;
    case '^': p->i++; p->op  = LB_B_POW;     return;

    case '<':
      if (s[p->i + 1] == '=') { p->i += 2; p->op = LB_B_LE; }
      else                    { p->i += 1; p->op = LB_B_LT; }
      return;

    case '>':
      if (s[p->i + 1] == '=') { p->i += 2; p->op = LB_B_GE; }
      else                    { p->i += 1; p->op = LB_B_GT; }
      return;

    case '=':
      if (s[p->i + 1] == '=') { p->i += 2; p->op = LB_B_EQ; return; }
      break;

    case '!':
      if (s[p->i + 1] == '=') { p->i += 2; p->op = LB_B_NE; return; }
      p->i++;
      p->tok = LB_T_NOT;
      return;

    case '&':
      if (s[p->i + 1] == '&') { p->i += 2; p->op = LB_B_AND; return; }
      break;

    case '|':
      if (s[p->i + 1] == '|') { p->i += 2; p->op = LB_B_OR; return; }
      break;

    default:
      break;
    }

  /* 到这里说明碰上了不认识的字符 */
  p->i++;
  p->tok = LB_T_BAD;
}

/* --------------------------------------------------------------- 编译 --- */

static inline void
lb_expr_fail (LbParse *p, const gchar *msg)
{
  if (p->e->ok)
    {
      g_snprintf (p->e->err, sizeof (p->e->err), "%s @ %d: %s",
                  msg, p->i, p->s + MIN (p->i, (gint) strlen (p->s)));
      p->e->ok = FALSE;
    }
}

static inline void
lb_emit (LbParse *p, guint8 op, gint32 arg)
{
  LbExpr *e = p->e;

  if (!e->ok)
    return;
  if (e->n >= 4096)
    {
      lb_expr_fail (p, "expression too long");
      return;
    }
  if (e->n == e->cap)
    {
      e->cap  = e->cap ? e->cap * 2 : 32;
      e->code = g_renew (LbIns, e->code, e->cap);
    }
  e->code[e->n].op  = op;
  e->code[e->n].arg = arg;
  e->n++;
}

static inline void
lb_push_k (LbParse *p, gdouble v)
{
  LbExpr *e = p->e;

  if (e->nk == e->kcap)
    {
      e->kcap = e->kcap ? e->kcap * 2 : 8;
      e->k     = g_renew (gdouble, e->k, e->kcap);
    }
  e->k[e->nk] = v;
  lb_emit (p, LB_EX_CONST, e->nk);
  e->nk++;
}

static void lb_parse_expr (LbParse *p, gint minp);

static void
lb_parse_primary (LbParse *p)
{
  if (p->tok == LB_T_NUM)
    {
      lb_push_k (p, p->num);
      lb_parse_next (p);
      return;
    }

  if (p->tok == LB_T_LP)
    {
      if (++p->depth > 32)
        {
          lb_expr_fail (p, "nesting too deep");
          return;
        }
      lb_parse_next (p);
      lb_parse_expr (p, 0);
      if (p->tok != LB_T_RP)
        {
          lb_expr_fail (p, "expected ')'");
          return;
        }
      p->depth--;
      lb_parse_next (p);
      return;
    }

  if (p->tok == LB_T_NAME)
    {
      gchar name[24];
      gint  i;

      memcpy (name, p->name, sizeof (name));

      /* 变量 */
      {
        static const struct { const gchar *n; gint id; } vars[] = {
          { "r", LB_V_R }, { "g", LB_V_G }, { "b", LB_V_B }, { "a", LB_V_A },
          { "x", LB_V_X }, { "y", LB_V_Y }, { "w", LB_V_W }, { "h", LB_V_H },
          { "u", LB_V_U }, { "v", LB_V_V }, { "seed", LB_V_SEED },
        };
        for (i = 0; i < (gint) G_N_ELEMENTS (vars); i++)
          if (strcmp (name, vars[i].n) == 0)
            {
              lb_emit (p, LB_EX_VAR, vars[i].id);
              p->e->vars |= (guint32) 1u << vars[i].id;
              lb_parse_next (p);
              return;
            }
      }

      /* 常数 */
      if (strcmp (name, "pi") == 0)
        {
          lb_push_k (p, G_PI);
          lb_parse_next (p);
          return;
        }
      if (strcmp (name, "e") == 0)
        {
          lb_push_k (p, G_E);
          lb_parse_next (p);
          return;
        }

      /* 函数调用 */
      lb_parse_next (p);
      if (p->tok != LB_T_LP)
        {
          lb_expr_fail (p, "unknown name");
          return;
        }

      {
        gint fid = -1, a;

        for (i = 0; i < LB_F_COUNT; i++)
          if (strcmp (name, lb_fns[i].name) == 0)
            {
              fid = i;
              break;
            }
        if (fid < 0)
          {
            lb_expr_fail (p, "unknown function");
            return;
          }

        lb_parse_next (p);
        for (a = 0; a < lb_fns[fid].arity; a++)
          {
            if (a > 0)
              {
                if (p->tok != LB_T_COMMA)
                  {
                    lb_expr_fail (p, "expected ','");
                    return;
                  }
                lb_parse_next (p);
              }
            lb_parse_expr (p, 0);
          }
        if (p->tok != LB_T_RP)
          {
            lb_expr_fail (p, "expected ')' after arguments");
            return;
          }
        lb_parse_next (p);
        lb_emit (p, LB_EX_FN, fid);
      }
      return;
    }

  lb_expr_fail (p, "unexpected token");
}

static void
lb_parse_unary (LbParse *p)
{
  if (p->tok == LB_T_BINOP && (p->op == LB_B_SUB || p->op == LB_B_ADD))
    {
      gint neg = (p->op == LB_B_SUB);

      lb_parse_next (p);
      lb_parse_unary (p);
      if (neg)
        lb_emit (p, LB_EX_NEG, 0);
      return;
    }

  if (p->tok == LB_T_NOT)
    {
      lb_parse_next (p);
      lb_parse_unary (p);
      lb_emit (p, LB_EX_NOT, 0);
      return;
    }

  lb_parse_primary (p);

  /* ^ 右结合，且比一元负号紧：-2^2 = -(2^2)。 */
  if (p->tok == LB_T_BINOP && p->op == LB_B_POW)
    {
      lb_parse_next (p);
      lb_parse_unary (p);
      lb_emit (p, LB_EX_POW, 0);
    }
}

static void
lb_parse_expr (LbParse *p, gint minp)
{
  lb_parse_unary (p);

  for (;;)
    {
      gint op, prec;

      if (p->tok != LB_T_BINOP)
        break;
      op   = p->op;
      prec = lb_prec[op];
      if (prec < minp)
        break;
      lb_parse_next (p);
      lb_parse_expr (p, prec + 1);
      lb_emit (p, lb_binop_ex[op], 0);
    }

  if (p->tok == LB_T_QUEST && minp <= 0)
    {
      lb_parse_next (p);
      lb_parse_expr (p, 0);
      if (p->tok != LB_T_COLON)
        {
          lb_expr_fail (p, "expected ':'");
          return;
        }
      lb_parse_next (p);
      /* 假分支按同一个 minp 解析，三元才是右结合：
       * a ? b : c ? d : e 要读成 a ? b : (c ? d : e)。
       * 写成 minp + 1 的话第二个 '?' 留给外层，直接报 trailing text。 */
      lb_parse_expr (p, minp);
      lb_emit (p, LB_EX_SELECT, 0);
    }
}

/* 编译。返回 FALSE 时 e->err 里有一句人话，e 仍然可以被 free。
 * 空串（或只有空白）视为「没有表达式」，返回 FALSE 但 err 为空 —— 调用方
 * 通常拿它表示「这一路保持原值」。 */
static inline gboolean
lb_expr_compile (LbExpr *e, const gchar *src)
{
  LbParse p;

  memset (e, 0, sizeof (*e));
  e->ok = TRUE;

  if (!src)
    {
      e->ok = FALSE;
      return FALSE;
    }
  while (*src == ' ' || *src == '\t' || *src == '\n' || *src == '\r')
    src++;
  if (*src == '\0')
    {
      e->ok = FALSE;
      return FALSE;
    }

  memset (&p, 0, sizeof (p));
  p.s = src;
  p.e = e;

  lb_parse_next (&p);
  lb_parse_expr (&p, 0);

  if (e->ok && p.tok != LB_T_END)
    lb_expr_fail (&p, "trailing text");

  if (!e->ok)
    {
      g_free (e->code);
      g_free (e->k);
      e->code = NULL;
      e->k    = NULL;
      e->n = e->nk = 0;
      return FALSE;
    }
  return TRUE;
}

static inline void
lb_expr_free (LbExpr *e)
{
  if (!e)
    return;
  g_free (e->code);
  g_free (e->k);
  memset (e, 0, sizeof (*e));
}

/* --------------------------------------------------------------- 求值 --- */

#define LB_STACK 48

/* 求值。code 是编译器生成的，栈深度已由语法保证，但这里仍然按上界截断：
 * 表达式来自用户输入，宁可算错一个像素也不能踩内存。 */
static inline gdouble
lb_expr_eval (const LbExpr *e, const LbExprCtx *c)
{
  gdouble st[LB_STACK];
  gint    sp = 0;
  gint    i;
  gdouble sd;

  if (!e || !e->ok)
    return 0.0;

  sd = c->v[LB_V_SEED] * 137.0;

  for (i = 0; i < e->n; i++)
    {
      const LbIns *in = &e->code[i];
      gdouble      a, b, d;

      switch (in->op)
        {
        case LB_EX_CONST:
          if (sp >= LB_STACK) return 0.0;
          st[sp++] = e->k[in->arg];
          break;

        case LB_EX_VAR:
          if (sp >= LB_STACK) return 0.0;
          st[sp++] = c->v[in->arg];
          break;

        case LB_EX_ADD: b = st[--sp]; st[sp - 1] += b; break;
        case LB_EX_SUB: b = st[--sp]; st[sp - 1] -= b; break;
        case LB_EX_MUL: b = st[--sp]; st[sp - 1] *= b; break;
        case LB_EX_DIV: b = st[--sp]; st[sp - 1] = (b == 0.0) ? 0.0 : st[sp - 1] / b; break;
        case LB_EX_MOD:
          b = st[--sp];
          st[sp - 1] = (b == 0.0) ? 0.0 : st[sp - 1] - b * floor (st[sp - 1] / b);
          break;
        case LB_EX_POW: b = st[--sp]; st[sp - 1] = pow (st[sp - 1], b); break;
        case LB_EX_NEG: st[sp - 1] = -st[sp - 1]; break;
        case LB_EX_NOT: st[sp - 1] = (st[sp - 1] == 0.0) ? 1.0 : 0.0; break;

        case LB_EX_LT: b = st[--sp]; st[sp - 1] = (st[sp - 1] <  b) ? 1.0 : 0.0; break;
        case LB_EX_GT: b = st[--sp]; st[sp - 1] = (st[sp - 1] >  b) ? 1.0 : 0.0; break;
        case LB_EX_LE: b = st[--sp]; st[sp - 1] = (st[sp - 1] <= b) ? 1.0 : 0.0; break;
        case LB_EX_GE: b = st[--sp]; st[sp - 1] = (st[sp - 1] >= b) ? 1.0 : 0.0; break;
        case LB_EX_EQ: b = st[--sp]; st[sp - 1] = (st[sp - 1] == b) ? 1.0 : 0.0; break;
        case LB_EX_NE: b = st[--sp]; st[sp - 1] = (st[sp - 1] != b) ? 1.0 : 0.0; break;

        case LB_EX_AND:
          b = st[--sp];
          st[sp - 1] = (st[sp - 1] != 0.0 && b != 0.0) ? 1.0 : 0.0;
          break;
        case LB_EX_OR:
          b = st[--sp];
          st[sp - 1] = (st[sp - 1] != 0.0 || b != 0.0) ? 1.0 : 0.0;
          break;

        case LB_EX_SELECT:
          d = st[--sp];
          b = st[--sp];
          a = st[--sp];
          if (sp >= LB_STACK) return 0.0;
          st[sp++] = (a != 0.0) ? b : d;
          break;

        case LB_EX_FN:
          switch (in->arg)
            {
            case LB_F_ABS:   st[sp - 1] = fabs (st[sp - 1]); break;
            case LB_F_FLOOR: st[sp - 1] = floor (st[sp - 1]); break;
            case LB_F_CEIL:  st[sp - 1] = ceil (st[sp - 1]); break;
            case LB_F_ROUND: st[sp - 1] = floor (st[sp - 1] + 0.5); break;
            case LB_F_TRUNC: st[sp - 1] = trunc (st[sp - 1]); break;
            case LB_F_SIGN:  st[sp - 1] = (st[sp - 1] > 0.0) - (st[sp - 1] < 0.0); break;
            case LB_F_SQRT:  st[sp - 1] = sqrt (MAX (st[sp - 1], 0.0)); break;
            case LB_F_EXP:   st[sp - 1] = exp (st[sp - 1]); break;
            case LB_F_LOG:   st[sp - 1] = log (MAX (st[sp - 1], 1e-12)); break;
            case LB_F_LOG10: st[sp - 1] = log10 (MAX (st[sp - 1], 1e-12)); break;
            case LB_F_SIN:   st[sp - 1] = sin (st[sp - 1]); break;
            case LB_F_COS:   st[sp - 1] = cos (st[sp - 1]); break;
            case LB_F_TAN:   st[sp - 1] = tan (st[sp - 1]); break;
            case LB_F_ASIN:  st[sp - 1] = asin (CLAMP (st[sp - 1], -1.0, 1.0)); break;
            case LB_F_ACOS:  st[sp - 1] = acos (CLAMP (st[sp - 1], -1.0, 1.0)); break;
            case LB_F_ATAN:  st[sp - 1] = atan (st[sp - 1]); break;
            case LB_F_FRACT: st[sp - 1] = st[sp - 1] - floor (st[sp - 1]); break;

            case LB_F_ATAN2: b = st[--sp]; st[sp - 1] = atan2 (st[sp - 1], b); break;
            case LB_F_POW:   b = st[--sp]; st[sp - 1] = pow (st[sp - 1], b); break;
            case LB_F_MIN:   b = st[--sp]; st[sp - 1] = MIN (st[sp - 1], b); break;
            case LB_F_MAX:   b = st[--sp]; st[sp - 1] = MAX (st[sp - 1], b); break;
            case LB_F_MOD:
              b = st[--sp];
              st[sp - 1] = (b == 0.0) ? 0.0 : st[sp - 1] - b * floor (st[sp - 1] / b);
              break;
            case LB_F_STEP:  b = st[--sp]; st[sp - 1] = (b >= st[sp - 1]) ? 1.0 : 0.0; break;

            case LB_F_CLAMP:
              d = st[--sp];
              b = st[--sp];
              st[sp - 1] = CLAMP (st[sp - 1], b, d);
              break;
            case LB_F_MIX:
              d = st[--sp];
              b = st[--sp];
              st[sp - 1] = st[sp - 1] + (b - st[sp - 1]) * d;
              break;
            case LB_F_SMOOTHSTEP:
              d = st[--sp];
              b = st[--sp];
              {
                gdouble t = (d == b) ? 0.0 : (st[sp - 1] - b) / (d - b);

                t = CLAMP (t, 0.0, 1.0);
                st[sp - 1] = t * t * (3.0 - 2.0 * t);
              }
              break;
            case LB_F_IF:
              d = st[--sp];
              b = st[--sp];
              st[sp - 1] = (st[sp - 1] != 0.0) ? b : d;
              break;

            case LB_F_NOISE:
              b = st[--sp];
              st[sp - 1] = lb_expr_vnoise (st[sp - 1] + sd, b + sd);
              break;
            case LB_F_CELL:
              b = st[--sp];
              st[sp - 1] = lb_expr_hash01 ((gint) floor (st[sp - 1] + sd),
                                           (gint) floor (b + sd));
              break;
            case LB_F_FBM:
              b = st[--sp];
              st[sp - 1] = lb_expr_fbm (st[sp - 1] + sd, b + sd);
              break;
            case LB_F_TURB:
              b = st[--sp];
              st[sp - 1] = lb_expr_turb (st[sp - 1] + sd, b + sd);
              break;

            default:
              return 0.0;
            }
          break;

        default:
          return 0.0;
        }
    }

  return sp > 0 ? st[sp - 1] : 0.0;
}

#endif /* LB_EXPR_H */
