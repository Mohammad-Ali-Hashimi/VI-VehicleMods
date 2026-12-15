/* vimod bonescan: find the live skeletons of a car in the running game and save them.
 *
 * Searches the game's CPU-readable memory for the local translations (3 floats) of a few bones of
 * the donor car (patterns.h, from its fragment's bone records). A skeleton's local matrices hold
 * them as they are while the car is at rest. Around each hit of the first pattern it saves 40 KB to
 * /data/vimod/bonescan/<n>.bin (from hit - 12 KB), and lists every hit in
 * /data/vimod/bonescan/hits.txt, for tools/research/bonescan_read.py.
 *
 * Read-only: it writes nothing into the game.
 * Build: sh payload/build.sh bonescan (see payload/build.sh for the Docker line). */
#include <stdarg.h>
#include <stdint.h>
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

#include "patterns.h"

#define GAME_COMM "eboot.bin"
#define NPAT (sizeof(PATTERNS) / sizeof(PATTERNS[0]))
#define MAX_HITS 4096
#define MAX_DUMPS 48
#define BEFORE (12u << 10)
#define DUMP (40u << 10)
#define CHUNK (4ul << 20)
#define SUB (64ul << 10)

extern unsigned long KERNEL_OFFSET_VMSPACE_P_ROOT;

typedef struct {
  char unused[45];
  char message[3075];
} notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);

static FILE *g_log;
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
    size_t step = kp->ki_structsize;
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

static struct {
  unsigned long addr;
  int pat;
} g_hits[MAX_HITS];
static int g_nhits, g_counts[NPAT];
static unsigned long g_unread;

static pid_t g_pid;
static int g_dumps;
static uint8_t *g_dumpbuf;

/* Save 40 KB around a boot match at once: the shop moves and reloads cars, so memory read a
 * minute later (after the whole scan) no longer held the skeleton (2026-12-10). */
static void dump_now(unsigned long hit) {
  if (g_dumps >= MAX_DUMPS || !g_dumpbuf)
    return;
  unsigned long a = hit - BEFORE;
  if (mdbg_copyout(g_pid, a, g_dumpbuf, DUMP))
    return;
  char path[96];
  snprintf(path, sizeof(path), "/data/vimod/bonescan/%02d_%lx.bin", g_dumps, a);
  FILE *f = fopen(path, "wb");
  if (f) {
    fwrite(g_dumpbuf, 1, DUMP, f);
    fclose(f);
    g_dumps++;
  }
}

static void scan_buf(const uint8_t *b, size_t n, unsigned long base) {
  for (size_t i = 0; i + 12 <= n; i += 4)
    for (size_t p = 0; p < NPAT; p++)
      if (b[i + 4] == PATTERNS[p].t[4] && !memcmp(b + i, PATTERNS[p].t, 12)) {
        g_counts[p]++;
        if (g_nhits < MAX_HITS) {
          g_hits[g_nhits].addr = base + i;
          g_hits[g_nhits].pat = (int)p;
          g_nhits++;
        }
        if (p == 0)
          dump_now(base + i);
      }
}

static void scan_region(pid_t pid, unsigned long start, unsigned long end, uint8_t *buf) {
  for (unsigned long a = start; a < end; a += CHUNK) {
    unsigned long n = end - a < CHUNK ? end - a : CHUNK;
    unsigned long m = (a + n + 12 <= end) ? n + 12 : n;
    if (mdbg_copyout(pid, a, buf, m) == 0) {
      scan_buf(buf, m, a);
      continue;
    }
    for (unsigned long s = a; s < a + n; s += SUB) {
      unsigned long k = a + n - s < SUB ? a + n - s : SUB;
      if (mdbg_copyout(pid, s, buf, k) == 0)
        scan_buf(buf, k, s);
      else
        g_unread += k;
    }
  }
}

static unsigned long scan_game(pid_t pid) {
  unsigned long proc = kernel_get_proc(pid), vmspace = 0, e = 0, next, total = 0, last = 0;
  if (!proc || kernel_copyout(proc + KERNEL_OFFSET_PROC_P_VMSPACE, &vmspace, sizeof(vmspace)) ||
      kernel_copyout(vmspace + KERNEL_OFFSET_VMSPACE_P_ROOT, &e, sizeof(e)) || !e)
    return 0;
  while (kernel_copyout(e + 0x10, &next, sizeof(next)) == 0 && next)
    e = next;
  uint8_t *buf = malloc(CHUNK + 64);
  if (!buf)
    return 0;
  for (int guard = 0; e && guard < 200000; guard++) {
    unsigned long start, end;
    unsigned char prot;
    if (kernel_copyout(e + 0x20, &start, 8) || kernel_copyout(e + 0x28, &end, 8) ||
        kernel_copyout(e + 0x64, &prot, 1))
      break;
    if (start < last || end <= start)
      break;
    last = start;
    if ((prot & 3) == 3) { /* CPU read/write: live game state */
      scan_region(pid, start, end, buf);
      total += end - start;
    }
    if (kernel_copyout(e + 0x08, &e, sizeof(e)))
      break;
  }
  free(buf);
  return total;
}

int main(void) {
  mkdir("/data/vimod", 0777);
  mkdir("/data/vimod/bonescan", 0777);
  g_log = fopen("/data/vimod/bonescan/hits.txt", "w");
  pid_t pid = find_game();
  if (pid < 0) {
    say("game not running\n");
    notify("vimod bonescan: start GTA VI first");
    return 1;
  }
  notify("vimod bonescan: scanning (read only)...");
  g_pid = pid;
  g_dumpbuf = malloc(DUMP);
  unsigned long total = scan_game(pid);
  say("scanned %lu MB, unread %lu MB\n", total >> 20, g_unread >> 20);
  for (size_t p = 0; p < NPAT; p++)
    say("pattern %s (bone %d): %d hits\n", PATTERNS[p].name, PATTERNS[p].index, g_counts[p]);
  for (int i = 0; i < g_nhits; i++)
    say("hit %d 0x%lx %s\n", i, g_hits[i].addr, PATTERNS[g_hits[i].pat].name);
  int dumps = g_dumps;
  char msg[128];
  snprintf(msg, sizeof(msg), "vimod bonescan: %d hits, %d dumps", g_nhits, dumps);
  say("%s\n", msg);
  notify(msg);
  if (g_log)
    fclose(g_log);
  return 0;
}
