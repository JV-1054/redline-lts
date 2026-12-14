#!/usr/bin/env python3
"""Stop 4.14 building RFC 4941 temporary addresses in the NAPI softirq.

Seen on device (dmesg, -Redline), once per boot, about 30 s in:

    BUG: sleeping function called from invalid context at mm/slab.h:424
    in_atomic(): 1, irqs_disabled(): 0, pid: 20, name: ksoftirqd/1
    kmem_cache_alloc_trace+0x54
      ipv6_add_addr -> ipv6_create_tempaddr -> manage_tempaddrs
      -> addrconf_prefix_rcv_add_addr -> addrconf_prefix_rcv
      -> ndisc_router_discovery ... dhd_napi_poll -> __do_softirq

Android sets net.ipv6.conf.wlan0.use_tempaddr=2, so every router
advertisement asks for a privacy address while the receive softirq is
still running.

The lineage-23.2 tree already backports the 4.19 can_block flag, but the
router advertisement path passes `true` and manage_tempaddrs() calls
ipv6_create_tempaddr() inline, so the allocation still happens in the
softirq. Upstream 5.0's flush_tempaddr() is unavailable here: it needs the
work member 4.19 added to struct inet6_ifaddr, and this addrconf.c is a
hand-carried 4.19 backport over 4.14 headers.

So only the create a router advertisement triggers is handed to the
addrconf workqueue, which already exists and already takes the RTNL.
Periodic regeneration stays on the timer path, which can sleep. A flag in
inet6_dev coalesces the flood of advertisements into one pass.

Usage: fix-ipv6-tempaddr-414.py <net/ipv6/addrconf.c> <include/net/if_inet6.h>
Idempotent: a file that already carries the marker is only verified.
"""
import sys

MARK = "REDLINE_414_TEMPADDR"

# One name per thing, used verbatim by both the patch and its check, so a
# typo in either shows up as a failed check rather than a silent no-op.
FLAG = "IF_TEMPADDR_PENDING"
WORK = "tempaddr_work"
WORK_FN = "ipv6_create_tempaddr_work"
INLINE = "\t\tipv6_create_tempaddr(ifp);\n"

INCLUDE_OLD = "#include <linux/slab.h>\n"
INCLUDE_NEW = INCLUDE_OLD + "#include <linux/workqueue.h>\n"

PROTO_OLD = "static void ipv6_gen_rnd_iid(struct in6_addr *addr);\n"
PROTO_NEW = (PROTO_OLD
             + "static int ipv6_create_tempaddr(struct inet6_ifaddr *ifp);\n"
             + "static void " + WORK_FN + "(struct work_struct *work);\n")

CALL_OLD = ("\t\tread_unlock_bh(&idev->lock);\n" + INLINE
            + "\t} else {\n\t\tread_unlock_bh(&idev->lock);\n\t}\n}\n")
CALL_NEW = ("\t\tread_unlock_bh(&idev->lock);\n"
            "\t\t/* " + MARK + ": in the NAPI softirq. The address is created on\n"
            "\t\t * the addrconf workqueue, which takes the RTNL first.\n"
            "\t\t */\n"
            "\t\tif (!test_and_set_bit(" + FLAG
            + ", (unsigned long *)&idev->if_flags))\n"
            "\t\t\tqueue_work(addrconf_wq, &idev->" + WORK + ");\n"
            "\t} else {\n\t\tread_unlock_bh(&idev->lock);\n\t}\n}\n"
            "\n"
            "static void " + WORK_FN + "(struct work_struct *work)\n"
            "{\n"
            "\tstruct inet6_dev *idev = container_of(work, struct inet6_dev,\n"
            "\t\t\t\t\t      " + WORK + ");\n"
            "\tstruct inet6_ifaddr *ifp;\n"
            "\n"
            "\trtnl_lock();\n"
            "\tif (test_and_clear_bit(" + FLAG
            + ", (unsigned long *)&idev->if_flags)) {\n"
            "\t\twrite_lock_bh(&idev->lock);\n"
            "\t\tlist_for_each_entry(ifp, &idev->addr_list, if_list) {\n"
            "\t\t\tif (!(ifp->flags & IFA_F_MANAGETEMPADDR) ||\n"
            "\t\t\t    (ifp->flags & IFA_F_TEMPORARY))\n"
            "\t\t\t\tcontinue;\n"
            "\t\t\tin6_ifa_hold(ifp);\n"
            "\t\t\twrite_unlock_bh(&idev->lock);\n"
            "\t\t\tipv6_create_tempaddr(ifp);\n"
            "\t\t\tin6_ifa_put(ifp);\n"
            "\t\t\twrite_lock_bh(&idev->lock);\n"
            "\t\t\tbreak;\n"
            "\t\t}\n"
            "\t\twrite_unlock_bh(&idev->lock);\n"
            "\t}\n"
            "\trtnl_unlock();\n"
            "}\n")

INIT_OLD = ("\tsetup_timer(&ndev->rs_timer, addrconf_rs_timer,\n"
            "\t\t    (unsigned long)ndev);\n")
INIT_NEW = INIT_OLD + "\tINIT_WORK(&ndev->" + WORK + ", " + WORK_FN + ");\n"

FLAG_OLD = "/* inet6_dev.if_flags */\n"
FLAG_NEW = FLAG_OLD + "#define " + FLAG + "\t0x08\t/* " + MARK.lower() + " */\n"

MEMBER_OLD = "\tunsigned long\t\ttstamp; /* ipv6InterfaceTable update timestamp */\n"
MEMBER_NEW = "\tstruct work_struct\t" + WORK + ";\n" + MEMBER_OLD

ADDRCONF_EDITS = [
    ("include <linux/workqueue.h>", INCLUDE_OLD, INCLUDE_NEW),
    ("prototypes", PROTO_OLD, PROTO_NEW),
    ("the router advertisement's create", CALL_OLD, CALL_NEW),
    ("the work", INIT_OLD, INIT_NEW),
]
HEADER_EDITS = [
    ("the flag", FLAG_OLD, FLAG_NEW),
    ("the work member", MEMBER_OLD, MEMBER_NEW),
]

# What must exist afterwards, exactly once each. The one surviving inline
# create is the call inside the work function.
ADDRCONF_HAVE = [
    "#include <linux/workqueue.h>",
    "static void " + WORK_FN + "(struct work_struct *work);",
    "\t\tif (!test_and_set_bit(" + FLAG,
    "queue_work(addrconf_wq, &idev->" + WORK + ");",
    "\tINIT_WORK(&ndev->" + WORK + ", " + WORK_FN + ");",
]
HEADER_HAVE = ["#define " + FLAG, "\tstruct work_struct\t" + WORK + ";"]


def fail(msg):
    print("FAIL: " + msg, file=sys.stderr)
    return 1


def plan(path, edits, have, guard):
    """Return (path, patched text, newline) or None after reporting why not.

    Nothing is written here: both files must plan cleanly before either is
    touched, so a drifted tree is left exactly as it was.
    """
    src = open(path, newline="").read()
    newline = "\r\n" if "\r\n" in src else "\n"
    src = src.replace("\r\n", "\n")
    if guard not in src:
        for label, old, new in edits:
            n = src.count(old)
            if n != 1:
                fail("%s: %s matches %d places, expected 1"
                     % (path, label, n))
                return None
            src = src.replace(old, new, 1)
    for needle in have:
        n = src.count(needle)
        if n != 1:
            fail("%s: %r appears %d times, expected 1"
                 % (path, needle, n))
            return None
    return path, src, newline


def main(addrconf, header):
    planned = [
        plan(addrconf, ADDRCONF_EDITS, ADDRCONF_HAVE, MARK),
        plan(header, HEADER_EDITS, HEADER_HAVE, "#define " + FLAG),
    ]
    if None in planned:
        return 1
    for path, src, newline in planned:
        with open(path, "w", newline="") as f:
            f.write(src.replace("\n", newline))
    print("[ OK ] %s: a router advertisement's temporary address is created "
          "on the addrconf workqueue" % addrconf)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: fix-ipv6-tempaddr-414.py <net/ipv6/addrconf.c> "
              "<include/net/if_inet6.h>", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
