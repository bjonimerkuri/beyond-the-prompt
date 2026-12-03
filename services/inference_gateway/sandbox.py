"""Prevent the offline Linux process from creating non-Unix sockets."""
import ctypes as c
import errno
import socket


class Comparison(c.Structure):
    _fields_ = [("arg", c.c_uint), ("op", c.c_int),
                ("value", c.c_uint64), ("mask", c.c_uint64)]


def restrict_to_unix_sockets():
    seccomp = c.CDLL("libseccomp.so.2")
    seccomp.seccomp_init.argtypes = [c.c_uint32]
    seccomp.seccomp_init.restype = c.c_void_p
    seccomp.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    seccomp.seccomp_rule_add_array.argtypes = [
        c.c_void_p, c.c_uint32, c.c_int, c.c_uint, c.POINTER(Comparison),
    ]
    seccomp.seccomp_load.argtypes = [c.c_void_p]
    seccomp.seccomp_release.argtypes = [c.c_void_p]
    allow = 0x7FFF0000
    deny = 0x00050000 | errno.EPERM
    not_equal = 1
    context = seccomp.seccomp_init(allow)
    if not context:
        raise RuntimeError("Cannot initialize gateway socket filter")
    try:
        comparison = Comparison(0, not_equal, socket.AF_UNIX, 0)
        for name in (b"socket", b"socketpair"):
            number = seccomp.seccomp_syscall_resolve_name(name)
            if number < 0 or seccomp.seccomp_rule_add_array(context, deny, number, 1, c.byref(comparison)):
                raise RuntimeError("Cannot configure gateway socket filter")
        # io_uring could otherwise create sockets outside the socket syscall.
        number = seccomp.seccomp_syscall_resolve_name(b"io_uring_setup")
        if number < 0 or seccomp.seccomp_rule_add_array(context, deny, number, 0, None):
            raise RuntimeError("Cannot configure gateway I/O filter")
        if seccomp.seccomp_load(context):
            raise RuntimeError("Cannot install gateway socket filter")
    finally:
        seccomp.seccomp_release(context)
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            probe = socket.socket(family)
        except PermissionError:
            continue
        probe.close()
        raise RuntimeError("Gateway network isolation test failed")
