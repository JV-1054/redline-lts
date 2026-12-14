<div align="center">
  <img src="assets/icon.svg" width="96" height="96" alt="Redline 4.14.357 for the Galaxy S10e">
</div>

<h1 align="center">Redline 4.14.357 — Galaxy S10e</h1>

<p align="center">
  One pinned kernel source, one build, one AnyKernel3 zip.<br>
  KazeSU, SUSFS v2.4.0 and NoMount, plus 500 Hz and no I/O scheduler.
</p>

> [!IMPORTANT]
> **This is a LineageOS kernel, not a bring-up tree.** It replaces the kernel
> inside the boot partition of a working Lineage install and leaves that
> install's ramdisk, header and `dtb`/`dtbo` partitions alone. The zip is a
> stock AnyKernel3 package: it reads the boot image already on the phone and
> swaps only the kernel in it. Keep the rollback image within reach.

## Status

| Area | State |
| --- | --- |
| CI pipeline | CircleCI builds `redline-4.14.357-anykernel.zip`, `Image` and the resolved config |
| Kernel source | `Infinity-X-Project/android_kernel_samsung_exynos9820` @ `lineage-24.0`, pinned to `29e78cbf` |
| Root | **KazeSU**, the `legacy` core at `4ae40695`, mounted at `drivers/kernelsu` |
| Hook backend | `CONFIG_KSU_SUSFS` — the source defconfig's own selection |
| Hiding | **SUSFS v2.4.0**, the tree's own `fs/susfs.c`, inline hooks |
| Path redirection | **NoMount v2.3.1**, the tree's own `fs/nomount` |
| Patches | One: the IPv6 temporary-address fix in `port/` |
| Device | Running. Builds from this pipeline boot, root and stay Enforcing |
| Rollback image | The boot partition as it was before any flash; see [Flashing](#flashing) |

A green pipeline proves the source, the configuration and the packaging agree
with each other. It says nothing about the hardware; that is what
[Verifying](#verifying) is for.

## Overview

The source tree is a 4.14.357 Exynos 9820 kernel that carries its own root
implementation, SUSFS and NoMount. This repository does this to it:

- it **pins** the source to one commit, so the build is repeatable;
- it **mounts the root driver** at the path the tree expects, because the tree
  carries it as a git submodule and a tarball cannot carry one;
- it builds with that source's **own** `exynos9820-beyond0lte_defconfig`, then
  changes the release string and the tick rate;
- it applies **one** patch, `port/fix-ipv6-tempaddr-414.py`, which moves a
  router advertisement's temporary address out of the NAPI softirq;
- it packages the resulting `Image` in an **unmodified AnyKernel3** zip.

## Kernel

| | |
| --- | --- |
| Device | Galaxy S10e (`SM-G970F`, `beyond0lte`) |
| SoC | Exynos 9820, arm64 |
| Release | `4.14.357-Redline` |
| Source | `Infinity-X-Project/android_kernel_samsung_exynos9820` @ `lineage-24.0` (`29e78cbf`) |
| Root driver | `LeDrew2017/KazeSU` @ `legacy` (`4ae40695`) |
| Config | `exynos9820-beyond0lte_defconfig` + `config/redline.fragment` |
| Toolchain | Clang with `LLVM_IAS=1`, on `cimg/base:2024.05` |
| Boot partition | `/dev/block/by-name/boot` (`sda14`), header v1, page 2048 |

## Components

| Component | Configuration | Notes |
| --- | --- | --- |
| Root | `CONFIG_KSU=y` | KazeSU `legacy`, mounted at `drivers/kernelsu` |
| Hook backend | `CONFIG_KSU_SUSFS=y` | The source defconfig's own selection, kept as published. The hook method is a **mutually exclusive** choice; `KSU_MANUAL_HOOK`, `KSU_TRACEPOINT_HOOK` and `KSU_TAMPER_SYSCALL_TABLE` are all explicitly unset by that defconfig |

| Hiding | `CONFIG_KSU_SUSFS=y` | The tree's own `fs/susfs.c` at v2.4.0, inline hooks |
| Path redirection | `CONFIG_NOMOUNT=y` | The tree's own `fs/nomount`, the redirection KazeMount drives |
| Release string | `CONFIG_LOCALVERSION="-Redline"` | Set by this repository; the tree ships a non-ASCII banner instead |
| Tick rate | `CONFIG_HZ_500=y` | arm64's `kernel/Kconfig.hz` offers only 100/250/300/1000 and defaults to 250, so `port/make-hz500-available.py` adds the member before it is selected. `CONFIG_HZ` derives from it |
| I/O scheduler | `CONFIG_DEFAULT_NOOP=y` | No scheduler, which is what "none" means on this hardware. `sda` is a legacy single-queue request queue, so the mq-only `"none"` name would be rejected; `noop` derives `CONFIG_DEFAULT_IOSCHED="noop"` |

## Pipeline

CircleCI (`cimg/base:2024.05`, `large` executor) runs one job on every push to
`main`:

1. **Fetch the toolchain** — Clang `r510928`.
2. **Fetch the source** — the pinned commit, then assert the version, `fs/susfs.c`,
   `fs/nomount` and the device defconfig.
3. **Mount KazeSU** — the pinned core, then place it at `KernelSU/` and recreate
   the tree's committed symlink `drivers/kernelsu -> ../KernelSU/kernel`.
4. **Assert the tree wiring** — SUSFS v2.4.0, NoMount, and that `fs/namei.c`
   really calls `susfs_is_inode_sus_path`.
5. **Apply the IPv6 fix** — `port/fix-ipv6-tempaddr-414.py`, asserted.
6. **Build the kernel** — `exynos9820-beyond0lte_defconfig`, the values applied,
   `olddefconfig`, every option asserted again, then `make Image`.
7. **Assemble the zip** — AnyKernel3 at a pinned commit, its own installer
   untouched, `anykernel/anykernel.sh` dropped in and `Image` alongside it.
8. **Publish** — `deliver/` → the `redline` artifact directory.

Every assertion names the symbol it could not find, so a failure is readable
from the log tail.

## Artifacts

| Artifact | Contents |
| --- | --- |
| `redline-4.14.357-anykernel.zip` | AnyKernel3 package containing the kernel `Image` |
| `Image` | The kernel image on its own |
| `kernel.config` | The resolved configuration the kernel was built from |

Published by CircleCI at **Artifacts → `redline`** for the job.

## Flashing

The zip is installed the ordinary way, from recovery:

```sh
adb sideload redline-4.14.357-anykernel.zip
```

AnyKernel3 reads the boot image already on the phone, replaces only the kernel
inside it and writes it back, so the ROM's own ramdisk, header and load
addresses are the ones that stay in place. The `dtb` and `dtbo` partitions are
not touched.

Recovery verifies update signatures, and an unsigned zip is rejected — the
transfer completes but nothing is written. Turn verification off on the device
(**Toggle signature verification**) before sideloading.

The rollback is the boot partition as it was before the flash. Take it before
flashing, from a rooted `adb`:

```sh
dd if=/dev/block/by-name/boot of=/data/local/tmp/boot-before.img bs=1M
adb pull /data/local/tmp/boot-before.img
```

and put it back the same way if the kernel does not come up. Recovery cannot
reach `/sdcard` while userdata is unmounted, so pull it while the ROM is booted.

### KazeSU replaces KernelSU

This kernel's root driver is **KazeSU**, not KernelSU-Next. A manager built for
KernelSU-Next will not talk to it; use the matching **KazeSU Manager**. The
userspace side lives in the core's own `manager/` directory.

## Verifying

```sh
uname -r          # 4.14.357-Redline
uname -v          # the build stamp
getenforce        # Enforcing
```

Then in the KazeSU manager: the home screen reports the kernel version, the
KazeSU version, the SUSFS version and whether root is working.

## Repository layout

| Path | Contents |
| --- | --- |
| `.circleci/config.yml` | The build: fetch, mount, patch, assert, compile, package, publish |
| `config/redline.fragment` | The configuration values this repository changes, in Kconfig syntax |
| `port/fix-ipv6-tempaddr-414.py` | The one source patch |
| `anykernel/anykernel.sh` | AnyKernel3 properties: device, block, kernel string |
| `assets/icon.svg` | Project icon |

## Attribution

| Source | Role |
| --- | --- |
| [Infinity-X-Project](https://github.com/Infinity-X-Project/android_kernel_samsung_exynos9820) | Kernel source, SUSFS v2.4.0, NoMount v2.3.1, `lineage-24.0` @ `29e78cbf` |
| [KazeSU](https://github.com/LeDrew2017/KazeSU) by LeDrew2017 | Root, `legacy` @ `4ae40695` |
| [FreeRunnerKernel](https://github.com/LeDrew2017/FreeRunnerKernel) by LeDrew2017 | The build this configuration follows; its component set |
| [AnyKernel3](https://github.com/osm0sis/AnyKernel3) by osm0sis | Packaging, pinned at `41f04bdb` |
| [SUSFS](https://gitlab.com/simonpunk/susfs4ksu) by simonpunk | Hiding, as carried by the source tree |
| [Juniper](https://github.com/JV-1054) | Pipeline and packaging |

Upstream kernel and driver code keeps its original licences (GPLv2 for the
kernel).

## Keywords

Samsung Galaxy S10e, SM-G970F, beyond0lte, Exynos 9820, LineageOS 24.0,
Linux 4.14, Redline 4.14.357, KazeSU, SUSFS, NoMount, AnyKernel3, boot.img,
CircleCI.
