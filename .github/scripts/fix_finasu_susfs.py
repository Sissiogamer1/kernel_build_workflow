#!/usr/bin/env python3
"""Adapt FinaSU's SUSFS glue to the kernel SUSFS API in use.

FinaSU v2.2.0's kernel/feature/path_hide.c references
susfs_is_fuse_dirent_sus_path(), which susfs4ksu does not provide, and uses
the old two-argument susfs_is_inode_sus_path() signature on Linux 6.6+.
"""

import re
import sys
from pathlib import Path


def replace_once(text, old, new, description):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"unexpected path_hide.c layout: {description} count = {count}")
    return text.replace(old, new, 1)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(f"usage: {sys.argv[0]} <path_hide.c> <kernel_susfs.c>")

    path_hide_path = Path(sys.argv[1])
    susfs_c_path = Path(sys.argv[2])
    text = path_hide_path.read_text(encoding="utf-8")
    susfs_text = susfs_c_path.read_text(encoding="utf-8")
    original = text

    fuse_symbol = "susfs_is_fuse_dirent_sus_path"
    fuse_decl = f"extern bool {fuse_symbol}(struct super_block *sb, u64 ino);"
    if fuse_symbol in text and fuse_symbol not in susfs_text:
        fallback = (
            "static inline bool susfs_is_fuse_dirent_sus_path(struct super_block *sb, u64 ino)\n"
            "{\n"
            "\t(void)sb;\n"
            "\t(void)ino;\n"
            "\treturn false;\n"
            "}"
        )
        if fuse_decl in text:
            text = replace_once(text, fuse_decl, fallback, f"{fuse_symbol} declaration")
            print(f"FinaSU: added local fallback for {fuse_symbol}")
        elif not re.search(rf"\bbool\s+{fuse_symbol}\s*\([^;]*\)\s*\{{", text):
            raise SystemExit(f"unexpected path_hide.c layout: {fuse_symbol} is referenced but not declared")

    two_arg = re.search(r"\bsusfs_is_inode_sus_path\s*\(\s*struct\s+mnt_idmap\s*\*", susfs_text)
    one_arg = re.search(r"\bsusfs_is_inode_sus_path\s*\(\s*struct\s+inode\s*\*", susfs_text)
    if not two_arg and not one_arg:
        raise SystemExit("could not determine susfs_is_inode_sus_path signature from kernel SUSFS source")

    if one_arg and not two_arg and "susfs_is_inode_sus_path(file_mnt_idmap" in text:
        two_arg_decl = (
            "#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 6, 0)\n"
            "extern bool susfs_is_inode_sus_path(struct mnt_idmap *idmap, struct inode *inode);\n"
            "#else\n"
            "extern bool susfs_is_inode_sus_path(struct inode *inode);\n"
            "#endif"
        )
        two_arg_call = (
            "#if LINUX_VERSION_CODE >= KERNEL_VERSION(6, 6, 0)\n"
            "    hidden = susfs_is_inode_sus_path(file_mnt_idmap(dir), inode);\n"
            "#else\n"
            "    hidden = susfs_is_inode_sus_path(inode);\n"
            "#endif"
        )
        text = replace_once(
            text,
            two_arg_decl,
            "extern bool susfs_is_inode_sus_path(struct inode *inode);",
            "susfs_is_inode_sus_path declaration",
        )
        text = replace_once(
            text,
            two_arg_call,
            "    hidden = susfs_is_inode_sus_path(inode);",
            "susfs_is_inode_sus_path call",
        )
        print("FinaSU: matched susfs_is_inode_sus_path to the one-argument kernel API")

    if text != original:
        path_hide_path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
