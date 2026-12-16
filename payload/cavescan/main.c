/* vimod cavescan: print which parts of the game's code-cave area (eboot text padding,
 * 0x08F692DC..0x08F6C000) are in use, so a menu stub can be placed where nothing else is.
 * Read-only. Build: sh payload/build.sh cavescan */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <sys/types.h>
#include <sys/user.h>
#include <unistd.h>
#include <ps5/kernel.h>
#include <ps5/mdbg.h>

#define FROM 0x08F69000ul
#define TO 0x08F6C000ul

static int pids(pid_t *out, int max) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t len = 0;
  if (sysctl(mib, 4, NULL, &len, NULL, 0) || !len) return 0;
  len += len / 4;
  char *kp = malloc(len);
  int n = 0;
  if (kp && sysctl(mib, 4, kp, &len, NULL, 0) == 0) {
    size_t step = ((struct kinfo_proc *)kp)->ki_structsize;
    for (size_t i = 0; i < len / step && n < max; i++) {
      struct kinfo_proc *p = (struct kinfo_proc *)(kp + i * step);
      if (!strcmp(p->ki_comm, "eboot.bin")) out[n++] = p->ki_pid;
    }
  }
  free(kp);
  return n;
}

int main(void) {
  pid_t ps[64];
  int n = pids(ps, 64);
  static uint8_t buf[TO - FROM], head[16];
  for (int k = 0; k < n; k++) {
    intptr_t h = 0, base = 0;
    if (kernel_dynlib_handle(ps[k], "eboot.bin", (uint32_t *)&h) == 0)
      base = kernel_dynlib_mapbase_addr(ps[k], (uint32_t)h);
    /* the game: its image holds VI-Patch's cheat table pointer area; take the one whose
     * cave area reads and whose text starts at base 0x400000 or the mapbase */
    if (!base) continue;
    if (mdbg_copyout(ps[k], base + 0x09ECE1D0ul, head, 16)) continue;
    if (mdbg_copyout(ps[k], base + FROM, buf, sizeof(buf))) continue;
    uint64_t t2 = *(uint64_t *)(head + 0);
    printf("pid %d base 0x%lx cheat[0]=0x%lx\n", ps[k], (unsigned long)base, (unsigned long)t2);
    /* print used spans at 16-byte granularity */
    long start = -1;
    for (unsigned long i = 0; i <= sizeof(buf); i += 16) {
      int used = 0;
      if (i < sizeof(buf))
        for (int j = 0; j < 16; j++) if (buf[i + j]) { used = 1; break; }
      if (used && start < 0) start = (long)i;
      if (!used && start >= 0) {
        printf("  used 0x%08lx..0x%08lx (%lu bytes)\n", FROM + start, FROM + i, i - start);
        start = -1;
      }
    }
  }
  return 0;
}
