"""Find the PC's address on the home network, pick a port, and make the QR code."""

import ctypes
import io
import socket

HOTSPOT = "192.168.137.1"     # the PC's own address when it shares a Windows mobile hotspot


def _usable(addr):
    return bool(addr) and not (addr.startswith("127.") or addr.startswith("169.254.") or addr == "0.0.0.0")


# ---- the Windows list of network adapters (GetAdaptersInfo) ----
class _IpString(ctypes.Structure):
    pass


_IpString._fields_ = [("next", ctypes.POINTER(_IpString)), ("address", ctypes.c_char * 16),
                      ("mask", ctypes.c_char * 16), ("context", ctypes.c_ulong)]


class _Adapter(ctypes.Structure):
    pass


_Adapter._fields_ = [
    ("next", ctypes.POINTER(_Adapter)), ("combo", ctypes.c_ulong), ("name", ctypes.c_char * 260),
    ("description", ctypes.c_char * 132), ("address_length", ctypes.c_uint), ("address", ctypes.c_ubyte * 8),
    ("index", ctypes.c_ulong), ("type", ctypes.c_uint), ("dhcp", ctypes.c_uint),
    ("current", ctypes.POINTER(_IpString)), ("addresses", _IpString), ("gateways", _IpString),
    ("dhcp_server", _IpString), ("has_wins", ctypes.c_int), ("wins1", _IpString), ("wins2", _IpString),
    ("lease_start", ctypes.c_longlong), ("lease_end", ctypes.c_longlong)]


def _strings(item):
    found = []
    while True:
        found.append(item.address.decode("ascii", "ignore"))
        if not item.next:
            return found
        item = item.next.contents


def adapters():
    """[(address, has_router)] for every adapter, or [] if Windows will not say."""
    try:
        call = ctypes.windll.iphlpapi.GetAdaptersInfo
        size = ctypes.c_ulong(0)
        call(None, ctypes.byref(size))
        if not size.value:
            return []
        room = ctypes.create_string_buffer(size.value + 4096)
        size.value = len(room)
        if call(room, ctypes.byref(size)) != 0:
            return []
        rows = []
        item = ctypes.cast(room, ctypes.POINTER(_Adapter))
        while item:
            adapter = item.contents
            router = any(_usable(g) for g in _strings(adapter.gateways))
            rows += [(a, router) for a in _strings(adapter.addresses) if _usable(a)]
            item = adapter.next
        return rows
    except Exception:
        return []


def default_address():
    """The address Windows uses to reach the internet."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("8.8.8.8", 53))       # a UDP "connect" sends nothing, it only picks an adapter
        return probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()


def lan_addresses():
    """IPv4 addresses phones could reach, best guess first.

    Virtual adapters (WSL, Hyper-V) have no router, so they are left out. Phones can't reach them.
    """
    rows = adapters()
    good = [a for a, router in rows if router]
    good += [a for a, _ in rows if a == HOTSPOT and a not in good]
    if not good:                              # no router at all: a cable, or Windows would not say
        good = [a for a, _ in rows]
    best = default_address()
    if _usable(best) and (best in good or not good):
        good = [best] + [a for a in good if a != best]
    return good


def free_port(preferred=8090, tries=10):
    """The preferred port, or the next free one after it."""
    for port in range(preferred, preferred + tries):
        test = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            test.bind(("0.0.0.0", port))
            return port
        except OSError:
            continue
        finally:
            test.close()
    raise OSError(f"No free port between {preferred} and {preferred + tries - 1}")


def qr_svg(text):
    """The QR code for text, as an SVG picture."""
    import qrcode
    import qrcode.image.svg

    code = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    code.add_data(text)
    code.make(fit=True)
    image = code.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    out = io.BytesIO()
    image.save(out)
    return out.getvalue()
