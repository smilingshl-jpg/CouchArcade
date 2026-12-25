"""Hosting helpers: which addresses phones are given, the firewall command, the shortcut, the TV window."""

import tempfile
import unittest
from unittest import mock

from arcade import netinfo, wifi, windows
from arcade.store import Store


class WifiTests(unittest.TestCase):
    def store(self):
        return Store(tempfile.mkdtemp(prefix="arcade-test-"))

    def test_code_text(self):
        self.assertEqual(wifi.code_text("Home", "pass word"), "WIFI:T:WPA;S:Home;P:pass word;;")
        self.assertEqual(wifi.code_text('A;B', 'x,y:z"\\1'), 'WIFI:T:WPA;S:A\\;B;P:x\\,y\\:z\\"\\\\1;;')
        self.assertEqual(wifi.code_text("Cafe", ""), "WIFI:T:nopass;S:Cafe;;")

    def test_name_from_windows(self):
        text = "    State                  : connected\r\n    SSID                   : My Home 5G\r\n    AP BSSID               : aa:bb\r\n"
        self.assertEqual(wifi.name_from_netsh(text), "My Home 5G")
        self.assertEqual(wifi.name_from_netsh("There is no wireless interface on the system."), "")

    def test_saved_locked_and_read_back(self):
        store = self.store()
        first = wifi.Wifi(store)
        self.assertEqual((first.version, first.svg()), (0, None))
        self.assertTrue(first.set(" Home ", "test-pass-é1")["ok"])
        self.assertNotIn("test-pass", store.wifi_file.read_text(encoding="utf-8"))
        again = wifi.Wifi(store)
        self.assertEqual((again.name, again.password), ("Home", "test-pass-é1"))
        self.assertIn(b"<svg", again.svg())
        again.forget()
        self.assertEqual(wifi.Wifi(store).version, 0)

    def test_network_without_a_password(self):
        store = self.store()
        wifi.Wifi(store).set("Cafe", "")
        self.assertEqual((wifi.Wifi(store).name, wifi.Wifi(store).version), ("Cafe", 1))

    def test_mistakes_are_explained(self):
        code = wifi.Wifi(self.store())
        for name, password in (("", "longenough"), ("Home", "short"), ("H" * 33, "longenough"), ("Home", "x" * 64)):
            self.assertIn("error", code.set(name, password))
        self.assertEqual(code.version, 0)

    def test_a_damaged_file_is_ignored(self):
        store = self.store()
        store.save_wifi({"name": "Home", "password": "bm90IGxvY2tlZA=="})
        self.assertEqual(wifi.Wifi(store).version, 0)


class AddressTests(unittest.TestCase):
    def addresses(self, rows, best):
        with mock.patch.object(netinfo, "adapters", return_value=rows), \
                mock.patch.object(netinfo, "default_address", return_value=best):
            return netinfo.lan_addresses()

    def test_virtual_adapters_are_left_out(self):
        self.assertEqual(self.addresses([("172.31.192.1", False), ("192.168.1.20", True)], "192.168.1.20"), ["192.168.1.20"])

    def test_a_vpn_address_is_never_first(self):
        self.assertEqual(self.addresses([("192.168.1.20", True), ("10.8.0.2", False)], "10.8.0.2"), ["192.168.1.20"])

    def test_mobile_hotspot_is_offered(self):
        self.assertEqual(self.addresses([("192.168.137.1", False), ("192.168.1.20", True)], "192.168.1.20"),
                         ["192.168.1.20", "192.168.137.1"])

    def test_no_router_still_gives_something(self):
        self.assertEqual(self.addresses([("192.168.5.4", False)], None), ["192.168.5.4"])
        self.assertEqual(self.addresses([], "10.1.1.5"), ["10.1.1.5"])
        self.assertEqual(self.addresses([], None), [])

    def test_reading_the_real_adapters_does_not_crash(self):
        for address, router in netinfo.adapters():
            self.assertRegex(address, r"^\d+\.\d+\.\d+\.\d+$")
            self.assertIsInstance(router, bool)


class WindowsTests(unittest.TestCase):
    def test_firewall_command_only_opens_the_local_network(self):
        command = windows.firewall_command(r"C:\Games & More\CouchArcade.exe", 8090)
        self.assertIn("remoteip=localsubnet", command)
        self.assertIn("localport=8090", command)
        self.assertLess(command.index("delete rule"), command.index("add rule"))
        self.assertEqual(command.count('program="C:\\Games & More\\CouchArcade.exe"'), 2)
        with self.assertRaises(ValueError):
            windows.firewall_command('C:\\a" & calc & "', 8090)

    def test_shortcut_path_is_quoted(self):
        self.assertIn("'C:\\Sam''s games\\CouchArcade.exe'", windows.shortcut_script(r"C:\Sam's games\CouchArcade.exe"))

    def test_shortcut_needs_the_exe(self):
        self.assertIn("error", windows.add_shortcut())

    def test_tv_window_has_its_own_profile(self):
        command = windows.edge_command("msedge.exe", "http://127.0.0.1:8090/tv", r"C:\x\tv-window")
        self.assertIn("--start-fullscreen", command)
        self.assertIn(r"--user-data-dir=C:\x\tv-window", command)

    def test_only_the_window_we_opened_is_closed(self):
        import subprocess
        import sys
        windows.close_tv(None)
        ours = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            windows.close_tv(ours, wait=1)
            ours.wait(5)
            self.assertIsNone(other.poll())
        finally:
            other.kill()
            other.wait()
            ours.poll() is None and ours.kill()


if __name__ == "__main__":
    unittest.main()
