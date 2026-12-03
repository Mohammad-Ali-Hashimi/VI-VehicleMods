/* vimod vmprobe: read-only. For the game's memory regions that the CPU can read, the physical
 * address of the region's start (through the page tables) next to the raw words of the region's
 * kernel map entry, to find which entry field holds the physical (direct memory) offset. Also
 * dumps the entries of GPU-only regions. Report: stdout and /data/vimod/vmprobe.txt. */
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

extern unsigned long KERNEL_OFFSET_VMSPACE_P_ROOT;
int kernel_proc_getpaddr(int pid, unsigned long vaddr, unsigned long *paddr, unsigned long *plen);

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

static pid_t find_game(void) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t len = 0;
  if (sysctl(mib, 4, NULL, &len, NULL, 0) || !len)
    return -1;
  len += len / 4;
  struct kinfo_proc *kp = malloc(len);
  pid_t pid = -1;
  if (kp && sysctl(mib, 4, kp, &len, NULL, 0) == 0) {
    size_t step = kp->ki_structsize;
    if (step < sizeof(*kp) / 2 || step > 4 * sizeof(*kp))
      step = sizeof(*kp);
    for (size_t i = 0; i < len / step; i++) {
      struct kinfo_proc *p = (struct kinfo_proc *)((char *)kp + i * step);
      if (!strcmp(p->ki_comm, "eboot.bin"))
        pid = p->ki_pid;
    }
  }
  free(kp);
  return pid;
}

int main(void) {
  mkdir("/data/vimod", 0777);
  g_log = fopen("/data/vimod/vmprobe.txt", "w");
  pid_t pid = find_game();
  if (pid < 0) {
    say("game not running\n");
    return 1;
  }
  unsigned long proc = kernel_get_proc(pid), vmspace = 0, e = 0, next;
  kernel_copyout(proc + KERNEL_OFFSET_PROC_P_VMSPACE, &vmspace, 8);
  kernel_copyout(vmspace + KERNEL_OFFSET_VMSPACE_P_ROOT, &e, 8);
  while (kernel_copyout(e + 0x10, &next, 8) == 0 && next)
    e = next;
  say("game pid %d\n", pid);
  unsigned long last = 0;
  int shown_cpu = 0, shown_gpu = 0;
  for (int guard = 0; e && guard < 200000; guard++) {
    unsigned long w[0x20]; /* the entry's first 0x100 bytes */
    if (kernel_copyout(e, w, sizeof(w)))
      break;
    unsigned long start = w[4], end = w[5];
    unsigned char prot = ((unsigned char *)w)[0x64];
    if (start < last || end <= start)
      break;
    last = start;
    unsigned long size = end - start;
    int cpu = prot == 0xf3 || prot == 0x33, gpu = prot == 0x30;
    if ((cpu && shown_cpu < 12 && size >= (2ul << 20)) || (gpu && shown_gpu < 12)) {
      unsigned long pa = 0, pl = 0;
      int ok = kernel_proc_getpaddr(pid, start, &pa, &pl) == 0;
      unsigned long pa2 = 0, pl2 = 0;
      int ok2 = kernel_proc_getpaddr(pid, start + size / 2, &pa2, &pl2) == 0;
      say("entry 0x%lx prot 0x%02x start 0x%lx size 0x%lx paddr(start) %s0x%lx paddr(mid) %s0x%lx\n",
          e, prot, start, size, ok ? "" : "NONE ", pa, ok2 ? "" : "NONE ", pa2);
      for (int k = 6; k < 0x20; k += 4)
        say("   +%02x: %016lx %016lx %016lx %016lx\n", k * 8, w[k], w[k + 1], w[k + 2], w[k + 3]);
      if (cpu)
        shown_cpu++;
      else
        shown_gpu++;
    }
    e = w[1];
  }
  say("done\n");
  if (g_log)
    fclose(g_log);
  return 0;
}
