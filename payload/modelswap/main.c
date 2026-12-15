/* vimod modelswap: an edited car model written over the one the running game has loaded.
 *
 * Start GTA VI, go near the car (its high-detail model must be loaded), then send this to the
 * ELF loader. The patch (patch.bin, from tools/research/make_model_patch.py) is a list of 64-byte windows
 * of the model's body: original bytes and edited bytes. The payload scans the game's readable
 * memory for each window's original bytes and writes the edited bytes where a window matches
 * exactly. A window the game changed while loading (a pointer, say) matches nowhere and is left
 * alone. Nothing on disk changes; the game reloading the model, or a restart, undoes it.
 *
 * Build: OUT=ganado-roof sh payload/build.sh modelswap        (embeds patch.bin)
 *        OUT=ganado-roof-restore EXTRA=-DRESTORE sh payload/build.sh modelswap  (restore.bin)
 * Report: stdout, /data/vimod/modelswap.txt and a console notification. */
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

#if defined(PROBE)
#define BLOB_FILE "probe.bin" /* unchanged samples of the models: find them, write nothing */
#elif defined(RESTORE)
#define BLOB_FILE "restore.bin"
#else
#define BLOB_FILE "patch.bin"
#endif

__asm__(".section .rodata\n"
        ".balign 16\n"
        ".global vmp_blob\n"
        "vmp_blob:\n"
        ".incbin \"" BLOB_FILE "\"\n"
        ".global vmp_blob_end\n"
        "vmp_blob_end:\n"
        ".previous\n");
extern const uint8_t vmp_blob[], vmp_blob_end[];

#define GAME_COMM "eboot.bin"
#define MAX_COPIES 4    /* a window found in more places than this is skipped */
#define MAX_HITS 200000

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
    size_t step = kp->ki_structsize; /* the console's kinfo_proc is bigger than the SDK's */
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

/* ---- the patch ----------------------------------------------------------- */

static uint32_t g_win, g_count;
static const uint8_t *g_rec; /* records: u32 offset, old[g_win], new[g_win] */
#define REC(i) (g_rec + (size_t)(i) * (4 + 2 * g_win))
#define OFF(i) (*(const uint32_t *)REC(i))
#define OLD(i) (REC(i) + 4)
#define NEW(i) (REC(i) + 4 + g_win)

/* open-addressing table from a window's first 16 bytes to its index */
#define TBITS 16
#define TSIZE (1u << TBITS)
static int32_t g_table[TSIZE];
static uint8_t *g_copies; /* matches seen per window */
static uint8_t *g_ambiguous;

static uint32_t key_of(const uint8_t *b) {
  uint64_t a, c;
  memcpy(&a, b, 8);
  memcpy(&c, b + 8, 8);
  uint64_t h = (a ^ (c * 0x9E3779B97F4A7C15ull)) * 0xC2B2AE3D27D4EB4Full;
  return (uint32_t)(h >> (64 - TBITS));
}

static int load_patch(void) {
  const uint8_t *b = vmp_blob;
  size_t n = (size_t)(vmp_blob_end - vmp_blob);
  if (n < 12 || memcmp(b, "VMP1", 4))
    return -1;
  memcpy(&g_win, b + 4, 4);
  memcpy(&g_count, b + 8, 4);
  g_rec = b + 12;
  if (g_win != 64 || (size_t)g_count * (4 + 2 * g_win) + 12 != n || g_count >= TSIZE / 2)
    return -1;
  memset(g_table, 0xff, sizeof(g_table));
  g_copies = calloc(g_count, 1);
  g_ambiguous = calloc(g_count, 1);
  if (!g_copies || !g_ambiguous)
    return -1;
  for (uint32_t i = 0; i < g_count; i++) {
    /* two windows with the same old bytes and different new bytes: which one is which is not
     * known, so neither is written */
    for (uint32_t k = key_of(OLD(i));; k = (k + 1) & (TSIZE - 1)) {
      int32_t j = g_table[k];
      if (j < 0) {
        g_table[k] = (int32_t)i;
        break;
      }
      if (!memcmp(OLD(j), OLD(i), g_win) && memcmp(NEW(j), NEW(i), g_win))
        g_ambiguous[i] = g_ambiguous[j] = 1;
    }
  }
  return 0;
}

/* ---- scan ---------------------------------------------------------------- */

typedef struct {
  unsigned long addr;
  uint32_t win;
} hit_t;
static hit_t *g_hits;
static int g_nhits;

#ifdef PROBE
#define STEP 4
#else
#define STEP 16
#endif
static unsigned long g_unread; /* bytes of readable regions a read refused */

#ifdef FINDTEXT
#ifndef FINDSTR
#define FINDSTR "ganado"
#endif
#endif
#ifdef FINDSTR
/* Every place the text FINDSTR (any case) stands, with the printable text around it. */
static int g_found;
static char g_seen[1024][64];
static int g_nseen;
static void find_text(const uint8_t *b, size_t n, unsigned long base) {
  const char *t = FINDSTR;
  size_t tl = strlen(t);
  for (size_t i = 0; i + tl <= n; i++) {
    if ((b[i] | 0x20) != t[0])
      continue;
    size_t k = 1;
    while (k < tl && (b[i + k] | 0x20) == t[k])
      k++;
    if (k < tl)
      continue;
    g_found++;
    size_t a = i, z = i + tl;
    while (a > 0 && i - a < 30 && b[a - 1] >= 0x20 && b[a - 1] < 0x7f)
      a--;
    while (z < n && z - i < 40 && b[z] >= 0x20 && b[z] < 0x7f)
      z++;
    char text[64] = {0};
    memcpy(text, b + a, z - a < 63 ? z - a : 63);
    int dup = 0;
    for (int s2 = 0; s2 < g_nseen && !dup; s2++)
      dup = !strcmp(g_seen[s2], text);
    if (!dup && g_nseen < 1024) {
      strcpy(g_seen[g_nseen++], text);
      say("  0x%lx  %s\n", base + a, text);
    }
  }
}
#define scan_buf find_text
#else
static void scan_buf(const uint8_t *b, size_t n, unsigned long base) {
  for (size_t i = 0; i + g_win <= n; i += STEP) {
    for (uint32_t k = key_of(b + i);; k = (k + 1) & (TSIZE - 1)) {
      int32_t j = g_table[k];
      if (j < 0)
        break;
      if (!memcmp(b + i, OLD(j), g_win)) {
        if (g_copies[j] < 255)
          g_copies[j]++;
        if (g_nhits < MAX_HITS)
          g_hits[g_nhits++] = (hit_t){base + i, (uint32_t)j};
      }
    }
  }
}
#endif

#define CHUNK (4ul << 20)
#define SUB (64ul << 10)

/* Read `len` bytes at `a`: the debugger route, else the kernel's page-table route, which also
 * reads memory mapped for the GPU only. */
/* From the SDK's crt, not in the public header. */
extern unsigned long KERNEL_ADDRESS_DMAP_BASE;
int kernel_proc_getpaddr(int pid, unsigned long vaddr, unsigned long *paddr, unsigned long *plen);

/* Read through the process's page tables only: each page's physical address, read through the
 * kernel's direct map. Unlike kernel_proc_copyout, never the debugger first (which may hand back
 * blank pages for memory it cannot see). */
static int pt_read(pid_t pid, unsigned long a, uint8_t *buf, unsigned long len) {
  for (unsigned long i = 0; i < len;) {
    unsigned long paddr, plen;
    if (kernel_proc_getpaddr(pid, a + i, &paddr, &plen))
      return -1;
    if (plen > len - i)
      plen = len - i;
    if (kernel_copyout(KERNEL_ADDRESS_DMAP_BASE + paddr, buf + i, plen))
      return -1;
    i += plen;
  }
  return 0;
}

/* A GPU-only region of direct memory: not in the CPU's page tables, but its kernel map entry
 * holds its offset into direct memory (+0x58), and physical = g_dmem_delta + offset (measured on
 * the CPU-readable regions of the same object). Read through the kernel's direct map. */
static unsigned long g_dmem_obj, g_dmem_delta, g_region_start, g_region_off;
static int g_region_dmem;

static int dmem_read(unsigned long a, uint8_t *buf, unsigned long len) {
  unsigned long pa = g_dmem_delta + g_region_off + (a - g_region_start);
  return kernel_copyout(KERNEL_ADDRESS_DMAP_BASE + pa, buf, len) ? -1 : 0;
}

static int rd(pid_t pid, unsigned long a, uint8_t *buf, unsigned long len, int gpu) {
  if (gpu)
    return g_region_dmem ? dmem_read(a, buf, len) : -1;
#ifdef PAGETABLE
  (void)gpu;
  return pt_read(pid, a, buf, len);
#else
  if (!gpu)
    return mdbg_copyout(pid, a, buf, len);
  return kernel_proc_copyout(pid, a, buf, len);
#endif
}

static int g_gpu; /* the region being scanned is GPU-only */
static unsigned long g_gpu_read, g_gpu_nonzero; /* GPU bytes read, and of those not zero */
static unsigned char g_gpu_sample[64];
static int g_gpu_sampled;

static void count_gpu(const uint8_t *b, unsigned long n) {
  g_gpu_read += n;
  for (unsigned long i = 0; i < n; i += 4096)
    for (int k = 0; k < 64 && i + k < n; k++)
      if (b[i + k]) {
        g_gpu_nonzero += 64;
        if (!g_gpu_sampled) {
          memcpy(g_gpu_sample, b + i, 64);
          g_gpu_sampled = 1;
        }
        break;
      }
}

static void scan_region(pid_t pid, unsigned long start, unsigned long end, uint8_t *buf) {
  for (unsigned long a = start; a < end; a += CHUNK) {
    unsigned long n = end - a < CHUNK ? end - a : CHUNK;
    unsigned long m = (a + n + g_win <= end) ? n + g_win : n; /* overlap the next chunk */
    if (rd(pid, a, buf, m, g_gpu) == 0) {
      if (g_gpu)
        count_gpu(buf, n);
      scan_buf(buf, m, a);
      continue;
    }
    for (unsigned long s = a; s < a + n; s += SUB) {
      unsigned long k = a + n - s < SUB ? a + n - s : SUB;
      if (rd(pid, s, buf, k, g_gpu) == 0)
        scan_buf(buf, k, s);
      else
        g_unread += k;
    }
  }
}

static int scan_game(pid_t pid, unsigned long *scanned) {
  unsigned long proc = kernel_get_proc(pid), vmspace = 0, e = 0, next;
  if (!proc ||
      kernel_copyout(proc + KERNEL_OFFSET_PROC_P_VMSPACE, &vmspace, sizeof(vmspace)) ||
      kernel_copyout(vmspace + KERNEL_OFFSET_VMSPACE_P_ROOT, &e, sizeof(e)) || !e)
    return -1;
  while (kernel_copyout(e + 0x10, &next, sizeof(next)) == 0 && next)
    e = next; /* leftmost = lowest address */
  uint8_t *buf = malloc(CHUNK + 64);
  if (!buf)
    return -1;
  unsigned long last = 0, skipped = 0;
  int regions = 0, others = 0;
  unsigned long by_prot[256] = {0};
  for (int guard = 0; e && guard < 200000; guard++) {
    unsigned long start, end;
    unsigned char prot;
    if (kernel_copyout(e + 0x20, &start, 8) || kernel_copyout(e + 0x28, &end, 8) ||
        kernel_copyout(e + 0x64, &prot, 1))
      break;
    if (start < last || end <= start)
      break;
    last = start;
    by_prot[prot] += end - start;
    unsigned long obj = 0, off = 0;
    kernel_copyout(e + 0x50, &obj, 8);
    kernel_copyout(e + 0x58, &off, 8);
    if (!g_dmem_obj && (prot & 1) && obj) {
      /* learn the direct-memory object and its physical delta from a CPU-readable region */
      unsigned long pa0, pl0, pa1, pl1;
      unsigned long mid = start + ((end - start) / 2 & ~0xFFFul);
      if (!kernel_proc_getpaddr(pid, start, &pa0, &pl0) &&
          !kernel_proc_getpaddr(pid, mid, &pa1, &pl1) && pa0 - off == pa1 - (off + mid - start) &&
          end - start >= (64ul << 20)) {
        g_dmem_obj = obj;
        g_dmem_delta = pa0 - off;
        say("  direct memory: object 0x%lx, physical = 0x%lx + offset\n", obj, g_dmem_delta);
      }
    }
    g_region_start = start;
    g_region_off = off;
    g_region_dmem = g_dmem_obj && obj == g_dmem_obj;
    if ((prot & 1) || (prot & 0x30)) { /* CPU readable, or mapped for the GPU */
      g_gpu = !(prot & 1);
      scan_region(pid, start, end, buf);
      *scanned += end - start;
      regions++;
    } else {
      skipped += end - start;
      others++;
    }
    if (kernel_copyout(e + 0x08, &e, sizeof(e)))
      break;
  }
  free(buf);
  say("  not scanned: %d regions, %lu MB (not CPU readable); read refused: %lu MB\n", others,
      skipped >> 20, g_unread >> 20);
  for (int p = 0; p < 256; p++)
    if (by_prot[p])
      say("  prot 0x%02x: %lu MB\n", p, by_prot[p] >> 20);
  return regions;
}

/* ---- main ---------------------------------------------------------------- */

int main(void) {
  mkdir("/data/vimod", 0777);
  g_log = fopen("/data/vimod/modelswap.txt", "w");
  char msg[256];

  if (load_patch()) {
    say("patch data unreadable\n");
    notify("vimod: patch data unreadable");
    return 1;
  }
  g_hits = malloc(sizeof(hit_t) * MAX_HITS);
  pid_t pid = find_game();
  if (pid < 0 || !g_hits) {
    say("game (" GAME_COMM ") not running\n");
    notify("vimod: start GTA VI first");
    return 1;
  }
  say("game pid %d, %u windows of %u bytes (%s)\n", pid, g_count, g_win, BLOB_FILE);

  unsigned long scanned = 0;
  int regions = scan_game(pid, &scanned);
#ifdef FINDSTR
  say("  GPU-only memory read: %lu MB; 4 KB pages that are not blank: %lu of %lu\n",
      g_gpu_read >> 20, g_gpu_nonzero / 64, g_gpu_read / 4096);
  if (g_gpu_sampled) {
    say("  first non-blank GPU bytes:");
    for (int k = 0; k < 64; k++)
      say(" %02x", g_gpu_sample[k]);
    say("\n");
  }
  snprintf(msg, sizeof(msg), "vimod: '%s' found %d times, %d distinct", FINDSTR, g_found, g_nseen);
  say("%s\n", msg);
  notify(msg);
  return 0;
#endif
  int found = 0, many = 0, ambiguous = 0;
  for (uint32_t i = 0; i < g_count; i++) {
    found += g_copies[i] > 0;
    many += g_copies[i] > MAX_COPIES;
    ambiguous += g_ambiguous[i] && g_copies[i];
  }
  say("scanned %d regions, %lu MB: %d hits, %d of %u windows found, %d in too many places, "
      "%d ambiguous\n", regions, scanned >> 20, g_nhits, found, g_count, many, ambiguous);

  /* where each hit puts the body's start; one model copy gives one base per section */
  for (int i = 0; i < g_nhits && i < 6; i++)
    say("  hit 0x%lx window +0x%x -> body at 0x%lx\n", g_hits[i].addr, OFF(g_hits[i].win),
        g_hits[i].addr - OFF(g_hits[i].win));

#ifdef PROBE
  int per[2] = {0, 0}, tot[2] = {0, 0};
  for (uint32_t i = 0; i < g_count; i++) {
    int m = OFF(i) >> 28 ? 1 : 0;
    tot[m]++;
    per[m] += g_copies[i] > 0;
  }
  snprintf(msg, sizeof(msg), "vimod probe: ganado_hi %d/%d, ganado %d/%d samples found", per[0],
           tot[0], per[1], tot[1]);
  say("%s\n", msg);
  for (int i = 0; i < g_nhits && i < 40; i++)
    say("  0x%lx  sample +0x%x\n", g_hits[i].addr, OFF(g_hits[i].win));
  notify(msg);
  return 0;
#endif
  int written = 0, failed = 0;
  for (int i = 0; i < g_nhits; i++) {
    uint32_t w = g_hits[i].win;
    if (g_copies[w] > MAX_COPIES || g_ambiguous[w])
      continue;
    uint8_t check[64];
    if (kernel_proc_copyin(pid, NEW(w), g_hits[i].addr, g_win) == 0 &&
        kernel_proc_copyout(pid, g_hits[i].addr, check, g_win) == 0 &&
        !memcmp(check, NEW(w), g_win))
      written++;
    else
      failed++;
  }
  snprintf(msg, sizeof(msg), "vimod modelswap: %d of %u windows found, %d written%s",
           found, g_count, written, failed ? ", some failed" : "");
  say("%s (%d failed)\n", msg, failed);
  notify(msg);
  if (g_log)
    fclose(g_log);
  return written ? 0 : 1;
}
