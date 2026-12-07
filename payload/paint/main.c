/* vimod paint: make the Declasse Tulip's paint palette black in the running game.
 *
 * Start GTA VI first, then send this to the ELF loader. It finds the game process,
 * scans its CPU read/write memory for the Tulip's shared tint palette (130 15-bit
 * RGB colours from common.rpf's CPaletteIndexedRecipeTintsArray, kept in memory as
 * a u16 array in file order) and writes black (0) over every colour. The whole
 * palette is checked before anything is written; nothing on disk changes, and
 * restarting the game undoes it. Build with -DRESTORE to write the colours back.
 * Report: stdout, /data/vimod/paint.txt and a console notification. */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/types.h>
#include <sys/user.h>
#include <unistd.h>

#include <ps5/kernel.h>
#include <ps5/mdbg.h>

#include "tulip_palette.h"

#define GAME_COMM "eboot.bin"
#define N (int)(sizeof(TULIP_PALETTE) / sizeof(TULIP_PALETTE[0]))
#define KEY 16 /* colours matched while scanning; the rest is checked before writing */
#define MAX_HITS 16
#ifndef BLACK
#define BLACK 0
#endif

extern unsigned long KERNEL_OFFSET_VMSPACE_P_ROOT;

typedef struct {
  char unused[45];
  char message[3075];
} notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);

static FILE *g_log;
static unsigned short g_old[N], g_new[N];
static unsigned long g_hits[MAX_HITS];
static int g_nhits;

static void say(const char *fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vprintf(fmt, ap);
  va_end(ap);
  if (g_log) {
    va_start(ap, fmt);
    vfprintf(g_log, fmt, ap);
    va_end(ap);
    fflush(g_log);
  }
}

static void notify(const char *msg) {
  notify_request_t req;
  memset(&req, 0, sizeof(req));
  strncpy(req.message, msg, sizeof(req.message) - 1);
  sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
}

static pid_t find_game(void) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t len = 0;
  if (sysctl(mib, 4, NULL, &len, NULL, 0) || !len)
    return -1;
  len += len / 4;
  struct kinfo_proc *kp = malloc(len);
  if (!kp)
    return -1;
  pid_t pid = -1;
  if (sysctl(mib, 4, kp, &len, NULL, 0) == 0) {
    size_t step = kp->ki_structsize; /* the console's struct is bigger than the SDK's */
    if (step < sizeof(*kp) / 2 || step > 4 * sizeof(*kp))
      step = sizeof(*kp);
    for (size_t i = 0; i < len / step; i++) {
      struct kinfo_proc *p = (struct kinfo_proc *)((char *)kp + i * step);
      if (!strcmp(p->ki_comm, GAME_COMM) && p->ki_pid != getpid())
        pid = p->ki_pid;
    }
  }
  free(kp);
  return pid;
}

static void scan_buf(const unsigned char *b, size_t n, unsigned long base) {
  for (size_t i = 0; i + KEY * 2 <= n; i += 2) {
    const unsigned short *u = (const unsigned short *)(b + i);
    if (u[0] != g_old[0] || u[1] != g_old[1])
      continue;
    if (!memcmp(u, g_old, KEY * 2) && g_nhits < MAX_HITS)
      g_hits[g_nhits++] = base + i;
  }
}

#define CHUNK (4ul << 20)
#define SUB (64ul << 10)

static void scan_region(pid_t pid, unsigned long start, unsigned long end, unsigned char *buf) {
  for (unsigned long a = start; a < end; a += CHUNK) {
    unsigned long n = end - a < CHUNK ? end - a : CHUNK;
    unsigned long m = (a + n + KEY * 2 <= end) ? n + KEY * 2 : n;
    if (mdbg_copyout(pid, a, buf, m) == 0) {
      scan_buf(buf, m, a);
      continue;
    }
    for (unsigned long s = a; s < a + n; s += SUB) {
      unsigned long k = a + n - s < SUB ? a + n - s : SUB;
      if (mdbg_copyout(pid, s, buf, k) == 0)
        scan_buf(buf, k, s);
    }
  }
}

static int scan_game(pid_t pid, unsigned long *scanned) {
  unsigned long proc = kernel_get_proc(pid), vmspace = 0, e = 0, next;
  if (!proc || kernel_copyout(proc + KERNEL_OFFSET_PROC_P_VMSPACE, &vmspace, sizeof(vmspace)) ||
      kernel_copyout(vmspace + KERNEL_OFFSET_VMSPACE_P_ROOT, &e, sizeof(e)) || !e)
    return -1;
  while (kernel_copyout(e + 0x10, &next, sizeof(next)) == 0 && next)
    e = next;
  unsigned char *buf = malloc(CHUNK + KEY * 2);
  if (!buf)
    return -1;
  unsigned long last = 0;
  int regions = 0;
  for (int guard = 0; e && guard < 200000; guard++) {
    unsigned long start, end;
    unsigned char prot;
    if (kernel_copyout(e + 0x20, &start, 8) || kernel_copyout(e + 0x28, &end, 8) ||
        kernel_copyout(e + 0x64, &prot, 1))
      break;
    if (start < last || end <= start)
      break;
    last = start;
    if ((prot & 3) == 3) {
      scan_region(pid, start, end, buf);
      *scanned += end - start;
      regions++;
    }
    if (kernel_copyout(e + 0x08, &e, sizeof(e)))
      break;
  }
  free(buf);
  return regions;
}

int main(void) {
  mkdir("/data/vimod", 0777);
  g_log = fopen("/data/vimod/paint.txt", "w");
  for (int i = 0; i < N; i++) {
#ifdef RESTORE
    g_old[i] = BLACK;
    g_new[i] = TULIP_PALETTE[i];
#else
    g_old[i] = TULIP_PALETTE[i];
    g_new[i] = BLACK;
#endif
  }
#ifdef RESTORE
  /* an all-black palette has no unique key: match black followed by the next words is
   * impossible, so restore only works on the hits a black run recorded in paint_hits.txt */
  FILE *h = fopen("/data/vimod/paint_hits.txt", "r");
  if (h) {
    while (g_nhits < MAX_HITS && fscanf(h, "%lx", &g_hits[g_nhits]) == 1)
      g_nhits++;
    fclose(h);
  }
#endif

  pid_t pid = find_game();
  if (pid < 0) {
    say("game (" GAME_COMM ") not running\n");
    notify("vimod paint: start GTA VI first");
    return 1;
  }
  say("game pid %d\n", pid);
#ifndef RESTORE
  unsigned long scanned = 0;
  int regions = scan_game(pid, &scanned);
  say("scanned %d regions, %lu MB, %d hits\n", regions, scanned >> 20, g_nhits);
  if (regions < 0) {
    notify("vimod paint: could not read game memory");
    return 1;
  }
#endif

  int done = 0;
  FILE *hits = NULL;
#ifndef RESTORE
  hits = fopen("/data/vimod/paint_hits.txt", "w");
#endif
  for (int k = 0; k < g_nhits; k++) {
    unsigned short cur[N];
    if (kernel_proc_copyout(pid, g_hits[k], cur, sizeof(cur))) {
      say("  0x%lx: read failed\n", g_hits[k]);
      continue;
    }
    if (memcmp(cur, g_old, sizeof(cur))) {
      int same = 0;
      while (same < N && cur[same] == g_old[same])
        same++;
      say("  0x%lx: only the first %d of %d colours match, skipped\n", g_hits[k], same, N);
      continue;
    }
    unsigned short check[N];
    if (kernel_proc_copyin(pid, g_new, g_hits[k], sizeof(g_new)) == 0 &&
        kernel_proc_copyout(pid, g_hits[k], check, sizeof(check)) == 0 &&
        !memcmp(check, g_new, sizeof(check))) {
      done++;
      say("  0x%lx: %d colours written\n", g_hits[k], N);
      if (hits)
        fprintf(hits, "%lx\n", g_hits[k]);
    } else {
      say("  0x%lx: write failed\n", g_hits[k]);
    }
  }
  if (hits)
    fclose(hits);

  char msg[256];
#ifdef RESTORE
  snprintf(msg, sizeof(msg), "vimod paint: Tulip colours restored (%d of %d)", done, g_nhits);
#else
  snprintf(msg, sizeof(msg), done ? "vimod paint: Tulip palette black (%d copies)"
                                  : "vimod paint: Tulip palette not found (%d partial)",
           done ? done : g_nhits);
#endif
  say("%s\n", msg);
  notify(msg);
  if (g_log)
    fclose(g_log);
  return done ? 0 : 1;
}
