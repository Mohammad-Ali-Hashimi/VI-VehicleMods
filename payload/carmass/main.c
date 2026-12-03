/* vimod carmass: memory edits of one car's handling in the running game.
 *
 * Start GTA VI first (story mode loaded), then send this to the ELF loader.
 * It finds the game process, scans its CPU read/write memory for the car's
 * handling blocks (byte patterns taken from data/vehiclehandling, which the
 * game keeps in memory in the same layout) and writes new values into them.
 * Every value is checked before it is written; nothing on disk changes, and
 * restarting the game undoes it.
 *
 * Patch set: Vapid Ganado (Jason's car)
 *   mass  block: fMass 1490 -> 5000
 *   steer block: fSteeringLock 0.7925 -> 0.12 (barely turns),
 *                fBrakeForce 0.425 -> 0.02 (almost no brakes)
 * Build with -DRESTORE to write the original values back.
 * Report: stdout, /data/vimod/carmass.txt and a console notification. */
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

#ifndef GAME_COMM
#define GAME_COMM "eboot.bin" /* process name of the game */
#endif
#define MAX_WRITES 8 /* refuse to write if a pattern shows up more often */
#define MAX_HITS 64
#define ANY 0xFFFFFFFFu /* pattern word that matches anything */

/* From the SDK's crt (linked into every payload), not in the public header. */
extern unsigned long KERNEL_OFFSET_VMSPACE_P_ROOT;

typedef struct {
  char unused[45];
  char message[3075];
} notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);

/* ---- what to change ---------------------------------------------------- */

typedef struct {
  unsigned off;    /* byte offset from the pattern start */
  float orig, mod; /* value in the game file, value we want */
  int recip_of;    /* >0: this slot holds 1/x of the write before it */
} write_t;

typedef struct {
  const char *name;
  unsigned int sig[8]; /* words; the first is filled from writes[0] */
  int nsig;
  write_t w[4];
  int nw;
  unsigned int alt0; /* first word may also already hold the new value */
  unsigned long hits[MAX_HITS];
  int nhits;
} patch_t;


static patch_t g_patch[] = {
    {"Ganado mass",
     /* fMass, fInitialDragCoeff 0.00061, 0, 1, 1, 0.2 */
     {0, 0x3a1fe868, 0, 0x3f800000, 0x3f800000, 0x3e4ccccd}, 6,
     {{0x00, 1490.0f, 5000.0f, 0}}, 1},
    {"Ganado steering+brakes",
     /* fSteeringLock, fSteeringLockInv (set at load), 30, .65, .65, .35, .8 */
     {0, ANY, 0x41f00000, 0x3f266666, 0x3f266666, 0x3eb33333, 0x3f4ccccd}, 7,
     {{0x00, 0.7925f, 0.12f, 0},
      {0x04, 0, 0, 1},                 /* fSteeringLockInv, only if non-zero */
      {0xac, 0.425f, 0.02f, 0}}, 3},   /* fBrakeForce */
};
#define NPATCH (int)(sizeof(g_patch) / sizeof(g_patch[0]))

static float want_old(const write_t *w) {
#ifdef RESTORE
  return w->mod;
#else
  return w->orig;
#endif
}
static float want_new(const write_t *w) {
#ifdef RESTORE
  return w->orig;
#else
  return w->mod;
#endif
}

/* ---- output ------------------------------------------------------------ */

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

/* ---- find the game ----------------------------------------------------- */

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
    /* The console's kinfo_proc is bigger than the SDK's; step by the size it
     * reports (ki_structsize) and read the leading FreeBSD fields only. */
    size_t step = kp->ki_structsize;
    if (step < sizeof(*kp) / 2 || step > 4 * sizeof(*kp))
      step = sizeof(*kp);
    size_t n = len / step;
#define KP(i) ((struct kinfo_proc *)((char *)kp + (i) * step))
    for (size_t i = 0; i < n; i++)
      if (!strcmp(KP(i)->ki_comm, GAME_COMM) && KP(i)->ki_pid != getpid())
        pid = KP(i)->ki_pid;
    if (pid < 0) { /* say what is running so the right name can be set */
      say("  kinfo_proc: console %zu bytes, sdk %zu\n", step, sizeof(*kp));
      for (size_t i = 0; i < n; i++)
        say("  pid %5d  %s\n", KP(i)->ki_pid, KP(i)->ki_comm);
    }
#undef KP
  }
  free(kp);
  return pid;
}

/* ---- scan -------------------------------------------------------------- */

#define SIGMAX 32 /* bytes; longest pattern */

static void scan_buf(const unsigned char *b, size_t n, unsigned long base) {
  for (size_t i = 0; i + SIGMAX <= n; i += 4) {
    const unsigned int *u = (const unsigned int *)(b + i);
    for (int p = 0; p < NPATCH; p++) {
      patch_t *pt = &g_patch[p];
      if (u[0] != pt->sig[0] && u[0] != pt->alt0)
        continue;
      int k = 1;
      while (k < pt->nsig && (pt->sig[k] == ANY || u[k] == pt->sig[k]))
        k++;
      if (k == pt->nsig && pt->nhits < MAX_HITS)
        pt->hits[pt->nhits++] = base + i;
    }
  }
}

#define CHUNK (4ul << 20)
#define SUB (64ul << 10)

static void scan_region(pid_t pid, unsigned long start, unsigned long end,
                        unsigned char *buf) {
  /* overlap chunks by the pattern size so a hit on a boundary is not lost */
  for (unsigned long a = start; a < end; a += CHUNK) {
    unsigned long n = end - a < CHUNK ? end - a : CHUNK;
    unsigned long m = (a + n + SIGMAX <= end) ? n + SIGMAX : n;
    if (mdbg_copyout(pid, a, buf, m) == 0) {
      scan_buf(buf, m, a);
      continue;
    }
    for (unsigned long s = a; s < a + n; s += SUB) { /* skip unbacked parts */
      unsigned long k = a + n - s < SUB ? a + n - s : SUB;
      if (mdbg_copyout(pid, s, buf, k) == 0)
        scan_buf(buf, k, s);
    }
  }
}

static int scan_game(pid_t pid, unsigned long *scanned) {
  unsigned long proc = kernel_get_proc(pid), vmspace = 0, e = 0, next;
  if (!proc || kernel_copyout(proc + KERNEL_OFFSET_PROC_P_VMSPACE, &vmspace,
                              sizeof(vmspace)) ||
      kernel_copyout(vmspace + KERNEL_OFFSET_VMSPACE_P_ROOT, &e, sizeof(e)) ||
      !e)
    return -1;
  /* leftmost entry of the map tree = lowest address */
  while (kernel_copyout(e + 0x10, &next, sizeof(next)) == 0 && next)
    e = next;

  unsigned char *buf = malloc(CHUNK + SIGMAX);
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
      break; /* wrapped back to the map header */
    last = start;
    if ((prot & 3) == 3) { /* CPU read + write: where loaded data lives */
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

/* ---- write ------------------------------------------------------------- */

static int rd(pid_t pid, unsigned long a, float *v) {
  return kernel_proc_copyout(pid, a, v, 4);
}

/* returns number of values written and verified; -1 if a check failed */
static int apply(pid_t pid, patch_t *pt, unsigned long base) {
  float cur[4];
  for (int i = 0; i < pt->nw; i++) /* check everything before writing */
    if (rd(pid, base + pt->w[i].off, &cur[i]))
      return -1;
  for (int i = 0; i < pt->nw; i++) {
    const write_t *w = &pt->w[i];
    if (!w->recip_of && cur[i] != want_old(w) && cur[i] != want_new(w)) {
      say("    +0x%x is %g, expected %g: skipped\n", w->off, cur[i], want_old(w));
      return -1;
    }
  }
  int ok = 0;
  float newv = 0;
  for (int i = 0; i < pt->nw; i++) {
    const write_t *w = &pt->w[i];
    float v;
    if (w->recip_of) {
      if (cur[i] == 0.0f)
        continue; /* game did not fill it in; leave it */
      v = 1.0f / newv;
    } else {
      v = newv = want_new(w);
    }
    float check = 0;
    if (kernel_proc_copyin(pid, &v, base + w->off, 4) == 0 &&
        rd(pid, base + w->off, &check) == 0 && check == v)
      ok++;
    say("    +0x%x %g -> %g\n", w->off, cur[i], check);
  }
  return ok;
}

int main(void) {
  mkdir("/data/vimod", 0777);
  g_log = fopen("/data/vimod/carmass.txt", "w");
  char msg[512];

  pid_t pid = find_game();
  if (pid < 0) {
    say("game (" GAME_COMM ") not running\n");
    notify("vimod: start GTA VI first");
    return 1;
  }
  for (int p = 0; p < NPATCH; p++) { /* pattern starts with the old value */
    memcpy(&g_patch[p].sig[0], &(float){want_old(&g_patch[p].w[0])}, 4);
    memcpy(&g_patch[p].alt0, &(float){want_new(&g_patch[p].w[0])}, 4);
  }

#ifdef RESTORE
  say("game pid %d, restoring original values\n", pid);
#else
  say("game pid %d, writing new values\n", pid);
#endif
  unsigned long scanned = 0;
  int regions = scan_game(pid, &scanned);
  say("scanned %d regions, %lu MB\n", regions, scanned >> 20);
  if (regions < 0) {
    notify("vimod: could not read game memory");
    return 1;
  }

  int len = snprintf(msg, sizeof(msg), "vimod:");
  int bad = 0;
  for (int p = 0; p < NPATCH; p++) {
    patch_t *pt = &g_patch[p];
    say("%s: %d hits\n", pt->name, pt->nhits);
    const char *res;
    if (pt->nhits == 0) {
      res = "not found";
      bad++;
    } else if (pt->nhits > MAX_WRITES) {
      res = "too many matches, skipped";
      bad++;
    } else {
      int good = 0;
      for (int h = 0; h < pt->nhits; h++) {
        say("  at 0x%lx\n", pt->hits[h]);
        if (apply(pid, pt, pt->hits[h]) > 0)
          good++;
      }
      res = good == pt->nhits ? "done" : "partly";
      bad += good != pt->nhits;
    }
    len += snprintf(msg + len, sizeof(msg) - len, "\n%s: %s", pt->name, res);
  }
  say("%s\n", msg);
  notify(msg);
  if (g_log)
    fclose(g_log);
  return bad ? 1 : 0;
}
