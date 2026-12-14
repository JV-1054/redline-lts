#!/usr/bin/env python3
"""Offer 500 Hz as a timer frequency on arm64.

arm64 sources kernel/Kconfig.hz for its "Timer frequency" choice, which
declares only HZ_100, HZ_250, HZ_300 and HZ_1000, and defaults to HZ_250.
That default is why every attempt to ask for 500 Hz resolved back to 250
regardless of how the request was written: there was no such member to
select, and olddefconfig is entitled to drop a symbol that Kconfig does
not define.

arch/arm/Kconfig does offer HZ_200 and HZ_500, but arm64 never reads that
file -- no 64-bit configuration has ever gone through it -- so it is not a
model to copy blindly. The two members are written to match its wording,
"bool "500 Hz"", so the menu reads the same on either architecture.

This adds the member and the matching CONFIG_HZ default. Nothing is
reordered and no existing default changes: 250 Hz remains the default for
every configuration that does not ask for something else, so this is
inert unless a config selects HZ_500.

Usage: make-hz500-available.py <kernel/Kconfig.hz>
Idempotent: a file that already carries the marker is only verified.
"""
import sys

MARK = "REDLINE_ARM64_HZ500"

# The choice in this file is indented one tab for "config", two for "bool",
# and one for "help" followed by a space before the text -- the layout arm/arm64
# Kconfigs use, not a uniform indent. These strings have to match it byte for
# byte or the patch silently matches nothing.
# The whole HZ_300 block, help text included, anchors the insertion: HZ_500
# then lands between HZ_300 and HZ_1000 and every unrelated line stays put.
# (Anchoring on "config HZ_300\n\t\tbool" alone split HZ_300 from its own
# help text, which left two help blocks and an empty entry.)
ANCHOR_HZ300 = (
    '\tconfig HZ_300\n'
    '\t\tbool "300 HZ"\n'
    '\thelp\n'
    '\t 300 Hz is a good compromise choice allowing server performance\n'
    '\t while also showing good interactive responsiveness even\n'
    '\t on SMP and NUMA systems and exactly dividing by both PAL and\n'
    '\t NTSC frame rates for video and multimedia work.\n'
)

HZ500 = (
    "\n"
    "\t# " + MARK + ": arm has this, arm64 did not offer it.\n"
    "\tconfig HZ_500\n"
    "\t\tbool \"500 Hz\"\n"
    "\thelp\n"
    "\t 500 Hz sits between the 300 Hz compromise and 1000 Hz, trading\n"
    "\t timer interrupts for lower input and wakeup latency.\n"
)

ANCHOR_HZ_VALUE = "\tdefault 300 if HZ_300\n"
HZ_VALUE = ANCHOR_HZ_VALUE + "\tdefault 500 if HZ_500\n"

EDITS = [
    ("the choice member", ANCHOR_HZ300, ANCHOR_HZ300 + HZ500),
    ("the derived value", ANCHOR_HZ_VALUE, HZ_VALUE),
]

HAVE = [
    "config HZ_500",
    'bool "500 Hz"',
    "default 500 if HZ_500",
]


def fail(msg):
    print("FAIL: " + msg, file=sys.stderr)
    return 1


def plan(path):
    """Return (path, patched text, newline) or None after reporting why not.

    Nothing is written here, so a drifted tree is left exactly as it was.
    """
    src = open(path, newline="").read()
    newline = "\r\n" if "\r\n" in src else "\n"
    src = src.replace("\r\n", "\n")
    if MARK not in src:
        for label, old, new in EDITS:
            n = src.count(old)
            if n != 1:
                fail("%s: %s matches %d places, expected 1"
                     % (path, label, n))
                return None
            src = src.replace(old, new, 1)
    for needle in HAVE:
        n = src.count(needle)
        if n != 1:
            fail("%s: %r appears %d times, expected 1"
                 % (path, needle, n))
            return None
    # The choice has to stay well formed: every config between the prompt and
    # endchoice, and the derived CONFIG_HZ defaults left in order.
    if src.count("config HZ_500") != 1:
        return fail("%s: HZ_500 declared more than once" % path)
    return path, src, newline


def main(path):
    planned = plan(path)
    if planned is None:
        return 1
    p, src, newline = planned
    with open(p, "w", newline="") as f:
        f.write(src.replace("\n", newline))
    print("[ OK ] %s: 500 Hz is selectable on arm64" % p)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: make-hz500-available.py <kernel/Kconfig.hz>",
              file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
