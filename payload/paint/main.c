/* vimod paint: make the Declasse Tulip's paint black in the running game.
 *
 * Start GTA VI first, then send this to the ELF loader. It finds the game process,
 * scans its CPU read/write memory for the Tulip's tint palettes (common.rpf's
 * CPaletteIndexedRecipeTintsArray: the shared palette and each tint entry's own
 * palette, which its packed indices address together; u16 arrays in file order,
 * 15-bit RGB with bit 15 a flag) and writes black over every colour, keeping the
 * flag bit. Each palette is checked whole before it is written; nothing on disk
 * changes, and restarting the game undoes it. Build with -DRESTORE to write the
 * colours back (from the addresses /data/vimod/paint_hits.txt recorded).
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
#define NPAL (int)(sizeof(PALETTES) / sizeof(PALETTES[0]))
#define KEY 16 /* colours matched while scanning; the rest is checked before writing */
#define MAX_HITS 16
#define MAXN 512

extern unsigned long KERNEL_OFFSET_VMSPACE_P_ROOT;

typedef struct {
  char unused[45];
  char message[3075];
} notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);

static FILE *g_log;
static unsigned long g_hits[NPAL][MAX_HITS];
static int g_nhits[NPAL];

static unsigned short black(unsigned short v) { return v & 0x8000; }
static unsigned short want_old(int p, int i) {
#ifdef RESTORE
  return black(PALETTES[p].v[i]);
#else
  return PALETTES[p].v[i];
#endif
}
static unsigned short want_new(int p, int i) {
#ifdef RESTORE
  return PALETTES[p].v[i];
#else
  return black(PALETTES[p].v[i]);
#endif
}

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

static unsigned short g_key[NPAL][KEY];

static void scan_buf(const unsigned char *b, size_t n, unsigned long base) {
  for (size_t i = 0; i + KEY * 2 <= n; i += 2) {
    const unsigned short *u = (const unsigned short *)(b + i);
    for (int p = 0; p < NPAL; p++) {
      if (u[0] != g_key[p][0] || u[1] != g_key[p][1])
        continue;
      if (!memcmp(u, g_key[p], KEY * 2) && g_nhits[p] < MAX_HITS)
        g_hits[p][g_nhits[p]++] = base + i;
    }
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

/* 1 = written and verified, 0 = skipped */
static int apply(pid_t pid, int p, unsigned long addr) {
  int n = PALETTES[p].n;
  unsigned short cur[MAXN], neu[MAXN], check[MAXN];
  if (kernel_proc_copyout(pid, addr, cur, n * 2)) {
    say("  %s 0x%lx: read failed\n", PALETTES[p].name, addr);
    return 0;
  }
  int same = 0;
  while (same < n && cur[same] == want_old(p, same))
    same++;
  if (same < n) {
    say("  %s 0x%lx: only %d of %d colours match, skipped\n", PALETTES[p].name, addr, same, n);
    return 0;
  }
  for (int i = 0; i < n; i++)
    neu[i] = want_new(p, i);
  if (kernel_proc_copyin(pid, neu, addr, n * 2) || kernel_proc_copyout(pid, addr, check, n * 2) ||
      memcmp(check, neu, n * 2)) {
    say("  %s 0x%lx: write failed\n", PALETTES[p].name, addr);
    return 0;
  }
  say("  %s 0x%lx: %d colours written\n", PALETTES[p].name, addr, n);
  return 1;
}

int main(void) {
  mkdir("/data/vimod", 0777);
  g_log = fopen("/data/vimod/paint.txt", "w");
  for (int p = 0; p < NPAL; p++)
    for (int i = 0; i < KEY; i++)
      g_key[p][i] = PALETTES[p].v[i];

  pid_t pid = find_game();
#ifdef WATCH
  /* Sent before the game starts: wait for it, then scan again and again while it loads
   * until every palette is in memory, so they are black before the first car loads. */
  if (pid < 0)
    notify("vimod paint: waiting for GTA VI");
  for (int t = 0; pid < 0 && t < 900; t++) {
    sleep(1);
    pid = find_game();
  }
#endif
  if (pid < 0) {
    say("game (" GAME_COMM ") not running\n");
    notify("vimod paint: start GTA VI first");
    return 1;
  }
  say("game pid %d\n", pid);
#ifdef WATCH
  for (int round = 0; round < 60; round++) {
    unsigned long scanned = 0;
    memset(g_nhits, 0, sizeof(g_nhits));
    int regions = scan_game(pid, &scanned);
    int have = 0;
    for (int p = 0; p < NPAL; p++)
      have += g_nhits[p] > 0;
    say("round %d: %d regions, %lu MB, %d of %d palettes in memory\n", round, regions,
        scanned >> 20, have, NPAL);
    if (have == NPAL)
      break;
    sleep(1);
  }
#endif
#ifdef RESTORE
  FILE *h = fopen("/data/vimod/paint_hits.txt", "r");
  char name[32];
  unsigned long addr;
  while (h && fscanf(h, "%31s %lx", name, &addr) == 2)
    for (int p = 0; p < NPAL; p++)
      if (!strcmp(name, PALETTES[p].name) && g_nhits[p] < MAX_HITS)
        g_hits[p][g_nhits[p]++] = addr;
  if (h)
    fclose(h);
#else
#ifndef WATCH /* the watch loop above has scanned already */
  unsigned long scanned = 0;
  int regions = scan_game(pid, &scanned);
  say("scanned %d regions, %lu MB\n", regions, scanned >> 20);
  if (regions < 0) {
    notify("vimod paint: could not read game memory");
    return 1;
  }
#endif
  FILE *hits = fopen("/data/vimod/paint_hits.txt", "w");
#endif

  int done = 0, found = 0;
  for (int p = 0; p < NPAL; p++) {
    say("%s (%d colours): %d hits\n", PALETTES[p].name, PALETTES[p].n, g_nhits[p]);
    for (int k = 0; k < g_nhits[p]; k++) {
      found++;
      if (apply(pid, p, g_hits[p][k])) {
        done++;
#ifndef RESTORE
        if (hits)
          fprintf(hits, "%s %lx\n", PALETTES[p].name, g_hits[p][k]);
#endif
      }
    }
  }
#ifndef RESTORE
  if (hits)
    fclose(hits);
#endif

  char msg[256];
#ifdef RESTORE
  snprintf(msg, sizeof(msg), "vimod paint: Tulip colours restored (%d of %d palettes)", done, found);
#else
  snprintf(msg, sizeof(msg), "vimod paint: %d of %d Tulip palettes black", done, NPAL);
#endif
  say("%s\n", msg);
  notify(msg);
  if (g_log)
    fclose(g_log);
  return done ? 0 : 1;
}
