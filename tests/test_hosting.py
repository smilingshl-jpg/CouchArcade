"""Hosting helpers: which addresses phones are given, the firewall command, the shortcut, the TV window."""

import unittest
from unittest import mock

from arcade import netinfo, windows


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


if __name__ == "__main__":
    unittest.main()
