/* ===========================================================================
 * SuperMrWang · 通用：拦截 GIMP 给 GEGL 算子自动生成的滤镜属性框
 * ---------------------------------------------------------------------------
 * 为什么要有这个
 *   GIMP 3 里点图层 fx 列表的一条滤镜（或在滤镜菜单点 GEGL 算子那条），
 *   走的是 gimp_gegl_procedure_new() → gimp_operation_config_get_type()：
 *   界面按算子 pspec 现场拼，只认 GIMP 内部注册过的自定义 UI，插件的对话框
 *   根本拉不起来（见 plugin/edit-filter 的头注释）。于是「再次编辑」在
 *   fx 这一路永远是那个只有 Pins 文本框的通用框——等于不能编辑。
 *
 * 做法（照 hexsian/puppet-warp-gimp 的 filter-dialog watcher 改的，GPL-3.0）
 *   1. 本头文件里的钩子挂在 GIMP 主进程里（GEGL 模块是 dlopen 进 GIMP 的）：
 *      用一个 GtkWidget::map 的 emission hook，只在「有顶层 GtkDialog 映射且
 *      标题命中算子名」时动手，不轮询、空闲时零开销。
 *   2. 命中后先把框设全透明（避免闪一下），再 idle 里写 trigger 文件：
 *      第一行 "1"，第二行是它的 transient 父窗口标题（里面带
 *      "<图像名>-<图像 id>.<n>"，Python 侧据此认准是哪个图像标签页）。
 *   3. 常驻的 Python watcher 进程（PERSISTENT 过程，见 plugin 下的插件）用
 *      inotify 看到 trigger 后打开真正的钉子/网格编辑器；编辑器画完第一帧
 *      写 <trigger>-ack，这边轮询到 ack（或 4 s 超时）就把隐藏框 Cancel 掉，
 *      GIMP 才会清掉它自己临时加的预览滤镜、并停止阻塞主线程的重渲染。
 *
 * 编译开关
 *   定义 LB_OP_WATCH_GTK 且链接 GTK3 时才编译（build.sh / meson.build 会在
 *   gtk+-3.0 可用时自动给 puppet-warp、mesh-warp 打开）。没开时一切照旧：
 *   fx 还是通用框，菜单重开那条路不受影响。
 *   Linux 必须 -Wl,-z,nodelete（GEGL 可能卸载重载模块，钩子指向的代码不能
 *   被 unmap）；Windows 没有这个链接选项，在 start 里把 DLL 钉在内存里。
 *
 * 调试
 *   LB_WATCH=0        关掉拦截（回到通用框）
 *   LB_WATCH_DEBUG=1  打印钩子启动 / 命中 / 关框日志到 stderr
 * ======================================================================== */

#ifndef LB_OP_WATCH_H
#define LB_OP_WATCH_H

#include <glib.h>
#include <glib/gstdio.h>
#include <stdio.h>
#include <string.h>

#ifdef LB_OP_WATCH_GTK

#include <gtk/gtk.h>
#ifdef _WIN32
#include <windows.h>
#endif

#define LB_OP_WATCH_ACK_TIMEOUT_US (4 * G_USEC_PER_SEC)

typedef struct
{
  GtkWidget *w;
  gint64     deadline;
} LbOpWatchWait;

static gulong       lb_op_watch_hook    = 0;
static guint        lb_op_watch_sig     = 0;
static gint64       lb_op_watch_last    = 0;
static gboolean     lb_op_watch_pending = FALSE;
static const gchar *lb_op_watch_title_a = NULL;   /* ASCII 关键词（小写比较）*/
static const gchar *lb_op_watch_title_b = NULL;   /* 中文关键词（原样比较）*/
static gchar       *lb_op_watch_trigger = NULL;
static gchar       *lb_op_watch_ack     = NULL;

static gboolean
lb_op_watch_debug_on (void)
{
  static gint v = -1;

  if (v < 0)
    v = g_getenv ("LB_WATCH_DEBUG") ? 1 : 0;
  return v != 0;
}

/* 标题命中：title_a 按 ASCII 不分大小写子串比，title_b 原样字节比（UTF-8） */
static gboolean
lb_op_watch_title_match (const gchar *t)
{
  gchar   *low;
  gboolean hit = FALSE;

  if (!t || !*t)
    return FALSE;

  low = g_ascii_strdown (t, -1);
  if (lb_op_watch_title_a && strstr (low, lb_op_watch_title_a))
    hit = TRUE;
  if (!hit && lb_op_watch_title_b && strstr (t, lb_op_watch_title_b))
    hit = TRUE;
  g_free (low);
  return hit;
}

static gboolean
lb_op_watch_is_target (GtkWidget *w)
{
  const gchar *t;
  GtkWidget   *tb;

  if (!GTK_IS_DIALOG (w) || !gtk_widget_is_toplevel (w))
    return FALSE;

  t  = gtk_window_get_title (GTK_WINDOW (w));
  tb = gtk_window_get_titlebar (GTK_WINDOW (w));
  if ((!t || !*t) && tb && GTK_IS_HEADER_BAR (tb))
    t = gtk_header_bar_get_title (GTK_HEADER_BAR (tb));

  return lb_op_watch_title_match (t);
}

/* 等 Python 编辑器 ack；到了（或超时）就把隐藏框按 Cancel 关掉 */
static gboolean
lb_op_watch_close_poll (gpointer data)
{
  LbOpWatchWait *wt = data;
  gboolean       acked = g_file_test (lb_op_watch_ack, G_FILE_TEST_EXISTS);

  if (acked && g_unlink (lb_op_watch_ack) != 0 &&
      g_get_monotonic_time () < wt->deadline)
    return G_SOURCE_CONTINUE;

  if (acked || g_get_monotonic_time () >= wt->deadline)
    {
      if (GTK_IS_DIALOG (wt->w))
        gtk_dialog_response (GTK_DIALOG (wt->w), GTK_RESPONSE_CANCEL);
      if (lb_op_watch_debug_on ())
        g_printerr ("[lb-watch] closed hidden dialog (%s)\n",
                acked ? "acked" : "timeout");
      g_object_unref (wt->w);
      g_free (wt);
      lb_op_watch_pending = FALSE;
      return G_SOURCE_REMOVE;
    }

  return G_SOURCE_CONTINUE;
}

static gboolean
lb_op_watch_close_idle (gpointer data)
{
  GtkWidget     *w = GTK_WIDGET (data);
  LbOpWatchWait *wt = g_new0 (LbOpWatchWait, 1);
  GtkWindow     *par;
  const gchar   *pt;
  gchar         *buf;

  g_unlink (lb_op_watch_ack);             /* 丢掉上一次残留的 ack */

  /* "1\n<对话框的 transient 父窗口标题>"：父窗口是 GIMP 图像窗口，标题里
     有 "<图像名>-<图像 id>.<n>"，Python 侧据此认准点的是哪个标签页。 */
  par = gtk_window_get_transient_for (GTK_WINDOW (w));
  pt  = par ? gtk_window_get_title (par) : NULL;
  buf = g_strdup_printf ("1\n%s", pt ? pt : "");
  g_file_set_contents (lb_op_watch_trigger, buf, -1, NULL);
  g_free (buf);

  wt->w = w;                              /* 接管 g_object_ref 的那份引用 */
  wt->deadline = g_get_monotonic_time () + LB_OP_WATCH_ACK_TIMEOUT_US;
  g_timeout_add (5, lb_op_watch_close_poll, wt);

  if (lb_op_watch_debug_on ())
    g_printerr ("[lb-watch] trigger written: %s\n", lb_op_watch_trigger);

  return G_SOURCE_REMOVE;
}

static gboolean
lb_op_watch_map_hook (GSignalInvocationHint *ihint, guint n_params,
                      const GValue *params, gpointer data)
{
  GtkWidget *w;
  gint64     now;

  (void) ihint;
  (void) data;

  if (n_params < 1 || !G_VALUE_HOLDS_OBJECT (&params[0]))
    return TRUE;

  w = g_value_get_object (&params[0]);
  if (!w || !lb_op_watch_is_target (w))
    return TRUE;

  if (lb_op_watch_pending)
    return TRUE;

  now = g_get_monotonic_time ();
  if (now - lb_op_watch_last < G_USEC_PER_SEC / 2)
    return TRUE;
  lb_op_watch_last = now;

  if (lb_op_watch_debug_on ())
    g_printerr ("[lb-watch] generic filter dialog mapped: %s\n",
                gtk_window_get_title (GTK_WINDOW (w)));

  lb_op_watch_pending = TRUE;
  gtk_widget_set_opacity (w, 0.0);
  g_idle_add_full (G_PRIORITY_HIGH, lb_op_watch_close_idle,
                   g_object_ref (w), NULL);
  return TRUE;
}

/* 在算子的 gegl_op_class_init 里调用（每个算子只调一次） */
static void
lb_op_watch_start (const gchar *title_a, const gchar *title_b,
                   const gchar *trigger_name)
{
  const gchar *prg = g_get_prgname ();
  const gchar *env = g_getenv ("LB_WATCH");
  gchar       *active_key;
  gchar       *ack_name;

  if (lb_op_watch_hook)
    return;

  if (env && g_strcmp0 (env, "0") == 0)
    return;

  /* 只在 GIMP 主进程里装；插件子进程（pythonw / 别的 gimp）不装 */
  if (!prg || g_ascii_strncasecmp (prg, "gimp", 4) != 0)
    return;

  /* GEGL 可能把同一个模块载入两次：只让第一份拥有钩子 */
  active_key = g_strdup_printf ("LB_WATCH_ACTIVE_%s", trigger_name);
  if (g_getenv (active_key))
    {
      g_free (active_key);
      return;
    }

  lb_op_watch_sig = g_signal_lookup ("map", GTK_TYPE_WIDGET);
  if (!lb_op_watch_sig)
    {
      g_free (active_key);
      return;
    }

#ifdef _WIN32
  /* Windows 没有 -Wl,-z,nodelete：把本 DLL 钉在内存里，GEGL 卸不掉钩子 */
  {
    HMODULE self_mod = NULL;

    GetModuleHandleExA (GET_MODULE_HANDLE_EX_FLAG_PIN |
                        GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                        (LPCSTR) &lb_op_watch_start, &self_mod);
  }
#endif

  g_setenv (active_key, "1", TRUE);
  g_free (active_key);

  lb_op_watch_title_a = title_a;
  lb_op_watch_title_b = title_b;
  lb_op_watch_trigger = g_build_filename (g_get_tmp_dir (), trigger_name, NULL);
  ack_name = g_strdup_printf ("%s-ack", trigger_name);
  lb_op_watch_ack = g_build_filename (g_get_tmp_dir (), ack_name, NULL);
  g_free (ack_name);

  lb_op_watch_hook = g_signal_add_emission_hook (lb_op_watch_sig, 0,
                                                 lb_op_watch_map_hook,
                                                 NULL, NULL);
  if (lb_op_watch_debug_on ())
    g_printerr ("[lb-watch] started for %s (prgname=%s)\n",
                trigger_name, prg);
}

/* 延后到主循环起来再装钩子：gegl_op_class_init 在 GEGL 扫描模块阶段就会被
   调用（GIMP 还没 gtk_init），当时碰 GTK 不安全；而且实测在 class_init 里用
   MinGW 的 fprintf(stderr) 打日志会直接触发 fatal error: unhandled exception
   （libintl_fprintf → fwrite 崩），所以这里一律用 g_printerr，并延迟 1 秒等
   GTK 与主循环就绪。 */
typedef struct
{
  const gchar *title_a;
  const gchar *title_b;
  const gchar *trigger_name;
} LbWatchPending;

static gboolean
lb_op_watch_start_delayed (gpointer data)
{
  LbWatchPending *p = data;

  lb_op_watch_start (p->title_a, p->title_b, p->trigger_name);
  g_free (p);
  return G_SOURCE_REMOVE;
}

/* 在算子的 gegl_op_class_init 里调用（每个算子只调一次） */
static void
lb_op_watch_schedule (const gchar *title_a, const gchar *title_b,
                      const gchar *trigger_name)
{
  LbWatchPending *p;

  if (lb_op_watch_hook)
    return;
  if (g_strcmp0 (g_getenv ("LB_WATCH"), "0") == 0)
    return;

  p = g_new0 (LbWatchPending, 1);
  p->title_a = title_a;
  p->title_b = title_b;
  p->trigger_name = trigger_name;
  g_timeout_add (1000, lb_op_watch_start_delayed, p);
}

#endif /* LB_OP_WATCH_GTK */

#endif /* LB_OP_WATCH_H */
