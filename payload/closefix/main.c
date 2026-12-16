/* vimod closefix: VI-Patch's "close game fix" alone, for GTA VI PPSA38500 01.002.001.
 * One byte at eboot +0x065743B2: `mov dword [rbx+0x20], 0x20` becomes `..., 0x01` (VI-Patch group gX,
 * as Vice Mod Menu applies it), so closing the game from the PS button does not take long.
 * Checks the 16 bytes around it against the stock eboot before writing; undone by a game restart.
 * Build: sh payload/build.sh closefix */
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

#define RVA 0x065743B2ul
static const uint8_t BEFORE[8] = {0x18, 0xff, 0xff, 0xff, 0xff, 0xc7, 0x43, 0x20};
static const uint8_t AFTER[7] = {0x00, 0x00, 0x00, 0x44, 0x89, 0x73, 0x28};
#define OFF 0x20
#define ON 0x01

typedef struct { char unused[45]; char message[3075]; } notify_request_t;
int sceKernelSendNotificationRequest(int, notify_request_t *, size_t, int);
static void notify(const char *msg) {
  notify_request_t req;
  memset(&req, 0, sizeof(req));
  strncpy(req.message, msg, sizeof(req.message) - 1);
  sceKernelSendNotificationRequest(0, &req, sizeof(req), 0);
}

int main(void) {
  int mib[4] = {CTL_KERN, KERN_PROC, KERN_PROC_PROC, 0};
  size_t len = 0;
  if (sysctl(mib, 4, NULL, &len, NULL, 0) || !len) return 1;
  len += len / 4;
  char *kp = malloc(len);
  if (!kp || sysctl(mib, 4, kp, &len, NULL, 0)) return 1;
  size_t step = ((struct kinfo_proc *)kp)->ki_structsize;
  int done = 0;
  for (size_t i = 0; i < len / step && !done; i++) {
    struct kinfo_proc *p = (struct kinfo_proc *)(kp + i * step);
    if (strcmp(p->ki_comm, "eboot.bin")) continue;
    uint32_t h = 0;
    if (kernel_dynlib_handle(p->ki_pid, "eboot.bin", &h)) continue;
    intptr_t base = kernel_dynlib_mapbase_addr(p->ki_pid, h);
    uint8_t b[16];
    if (!base || mdbg_copyout(p->ki_pid, base + RVA - 8, b, sizeof(b))) continue;
    if (memcmp(b, BEFORE, 8) || memcmp(b + 9, AFTER, 7)) continue;
    if (b[8] == ON) {
      printf("pid %d: close game fix already on\n", p->ki_pid);
      notify("Close game fix: already on");
      done = 1;
      break;
    }
    if (b[8] != OFF) {
      printf("pid %d: unexpected byte 0x%02x, nothing written\n", p->ki_pid, b[8]);
      continue;
    }
    uint8_t on = ON;
    int rc = mdbg_copyin(p->ki_pid, &on, base + RVA, 1);
    if (rc) rc = kernel_proc_copyin(p->ki_pid, &on, base + RVA, 1);
    uint8_t now = 0;
    mdbg_copyout(p->ki_pid, base + RVA, &now, 1);
    printf("pid %d base 0x%lx: write rc=%d, byte now 0x%02x\n", p->ki_pid, (unsigned long)base, rc, now);
    notify(now == ON ? "Close game fix: on" : "Close game fix: write failed");
    done = 1;
  }
  free(kp);
  if (!done) {
    printf("game not found (start GTA VI 01.002.001 first)\n");
    notify("Close game fix: game not found");
  }
  return done ? 0 : 1;
}
