"""Find the PC's address on the home network, pick a port, and make the QR code."""

import io
import socket


def _usable(addr):
    return not (addr.startswith("127.") or addr.startswith("169.254.") or addr == "0.0.0.0")


def lan_addresses():
    """IPv4 addresses phones could reach, best guess first."""
    best = None
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # A UDP "connect" sends nothing; it only asks Windows which adapter it would use.
        probe.connect(("10.255.255.255", 1))
        best = probe.getsockname()[0]
    except OSError:
        best = None
    finally:
        probe.close()

    found = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addr = info[4][0]
            if addr not in found:
                found.append(addr)
    except OSError:
        pass

    ordered = []
    if best and _usable(best):
        ordered.append(best)
    for addr in found:
        if _usable(addr) and addr not in ordered:
            ordered.append(addr)
    return ordered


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
