/* vimod probe: read-only. Lists which filesystems the kernel offers and how
 * GTA VI (PPSA38500) is mounted. Changes nothing except writing its report to
 * /data/vimod/probe.txt (and stdout). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>

#include <sys/sysctl.h>

static void report(FILE *o) {
  fprintf(o, "== filesystems (vfs.conflist)\n");
  size_t len = 0;
  if (sysctlbyname("vfs.conflist", NULL, &len, NULL, 0) == 0 && len) {
    struct xvfsconf *v = malloc(len);
    if (v && sysctlbyname("vfs.conflist", v, &len, NULL, 0) == 0)
      for (size_t i = 0; i < len / sizeof(*v); i++)
        fprintf(o, "%s\n", v[i].vfc_name);
    free(v);
  } else {
    fprintf(o, "vfs.conflist unavailable\n");
  }

  struct statfs *buf = 0;
  int n = getmntinfo(&buf, MNT_NOWAIT);
  fprintf(o, "== mounts with PPSA38500 (%d mounts total)\n", n);
  for (int i = 0; i < n; i++) {
    if (strstr(buf[i].f_mntfromname, "PPSA38500") ||
        strstr(buf[i].f_mntonname, "PPSA38500"))
      fprintf(o, "%s on %s (%s, flags=0x%lx)\n", buf[i].f_mntfromname,
              buf[i].f_mntonname, buf[i].f_fstypename,
              (unsigned long)buf[i].f_flags);
  }
}

int main(void) {
  report(stdout);
  mkdir("/data/vimod", 0777);
  FILE *f = fopen("/data/vimod/probe.txt", "w");
  if (f) {
    report(f);
    fclose(f);
  }
  return 0;
}
