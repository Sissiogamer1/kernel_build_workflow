#!/usr/bin/env python3
"""Restore the SUSFS setresuid entry point stripped by susfs_deinlined.sh.

FinaSU keeps CONFIG_KSU_SUSFS handlers on the direct entry path for
setresuid: kernel/hook/syscall_hook_manager.c registers the dispatcher
setresuid hook only when CONFIG_KSU_SUSFS is disabled, and
kernel/hook/setuid_hook.c expects the SUSFS kernel patch to call
ksu_handle_setresuid() before __sys_setresuid() changes credentials.

The de-inlined SUSFS patch removes that call because it drops every
ksu_* direct hook.  Without it, zygote's setresuid never reaches
ksu_handle_setresuid(), so the manager process never gets the seccomp
reboot allowance or the KernelSU driver fd and its root shell fails with
"KernelSU driver install syscall was blocked by seccomp".

Restore exactly the two hunks the official SUSFS patch adds to
kernel/sys.c when building FinaSU with SUSFS.
"""

import sys
from pathlib import Path

DECL_ANCHOR = """SYSCALL_DEFINE1(setuid, uid_t, uid)
{
\treturn __sys_setuid(uid);
}


/*
 * This function implements a generic ability to update ruid, euid,
"""

DECL_NEW = """SYSCALL_DEFINE1(setuid, uid_t, uid)
{
\treturn __sys_setuid(uid);
}

#ifdef CONFIG_KSU_SUSFS
extern int ksu_handle_setresuid(uid_t ruid, uid_t euid, uid_t suid);
#endif


/*
 * This function implements a generic ability to update ruid, euid,
"""

CALL_ANCHOR = """\tbool ruid_new, euid_new, suid_new;

\tkruid = make_kuid(ns, ruid);
"""

CALL_NEW = """\tbool ruid_new, euid_new, suid_new;

#ifdef CONFIG_KSU_SUSFS
\t(void)ksu_handle_setresuid(ruid, euid, suid);
#endif

\tkruid = make_kuid(ns, ruid);
"""


def main():
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} <kernel/sys.c>")

    path = Path(sys.argv[1])
    text = path.read_text(encoding="utf-8")

    if "\t(void)ksu_handle_setresuid(ruid, euid, suid);" in text:
        print("FinaSU: ksu_handle_setresuid hook already present")
        return

    if "ksu_handle_setresuid" in text:
        raise SystemExit("unexpected kernel/sys.c layout: partial setresuid hook present")

    for description, anchor in (("setuid declaration", DECL_ANCHOR), ("__sys_setresuid body", CALL_ANCHOR)):
        count = text.count(anchor)
        if count != 1:
            raise SystemExit(f"unexpected kernel/sys.c layout: {description} count = {count}")

    text = text.replace(DECL_ANCHOR, DECL_NEW, 1)
    text = text.replace(CALL_ANCHOR, CALL_NEW, 1)
    path.write_text(text, encoding="utf-8")
    print("FinaSU: restored ksu_handle_setresuid call in kernel/sys.c")


if __name__ == "__main__":
    main()
