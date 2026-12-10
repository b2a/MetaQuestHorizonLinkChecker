"""Unit-Tests für Parser und Diagnose-Funktionen in checks.py."""

from __future__ import annotations

import unittest
from unittest.mock import patch

import checks


class TestParsers(unittest.TestCase):
    def test_parse_link_speed_mbps(self) -> None:
        self.assertEqual(checks._parse_link_speed_mbps("1 Gbps"), 1000.0)
        self.assertEqual(checks._parse_link_speed_mbps("2.5 Gbps"), 2500.0)
        self.assertEqual(checks._parse_link_speed_mbps("2,5 Gbps"), 2500.0)
        self.assertEqual(checks._parse_link_speed_mbps("100 Mbps"), 100.0)
        self.assertIsNone(checks._parse_link_speed_mbps(""))
        self.assertIsNone(checks._parse_link_speed_mbps(None))

    def test_normalize_network_category(self) -> None:
        self.assertEqual(checks._normalize_category(0), "Public")
        self.assertEqual(checks._normalize_category(1), "Private")
        self.assertEqual(checks._normalize_category(2), "DomainAuthenticated")
        self.assertEqual(checks._normalize_category("Private"), "Private")
        self.assertIsNone(checks._normalize_category(None))

    def test_wifi_details_german_windows(self) -> None:
        sample_de = (
            "    Name                   : WLAN\n"
            "    SSID                   : MeinRouter_5G\n"
            "    BSSID                  : aa:bb:cc:dd:ee:ff\n"
            "    Kanal                  : 44\n"
            "    Empfangsrate (MBit/s)  : 1201\n"
        )
        with patch("checks.run_cmd") as mock_cmd:
            mock_cmd.return_value.stdout = sample_de
            d = checks._get_wifi_details()
        self.assertEqual(d["ssid"], "MeinRouter_5G")
        self.assertEqual(d["frequency"], "5 GHz")
        self.assertEqual(d["rate_mbps"], 1201.0)

    def test_wifi_details_english_windows(self) -> None:
        sample_en = (
            "    SSID                   : OfficeWiFi\n"
            "    Channel                : 6\n"
            "    Receive rate (Mbps)    : 144.4\n"
        )
        with patch("checks.run_cmd") as mock_cmd:
            mock_cmd.return_value.stdout = sample_en
            d = checks._get_wifi_details()
        self.assertEqual(d["ssid"], "OfficeWiFi")
        self.assertEqual(d["frequency"], "2.4 GHz")
        self.assertEqual(d["rate_mbps"], 144.4)

    def test_parse_arp_for_quest(self) -> None:
        arp_out = (
            "Schnittstelle: 192.168.178.10 --- 0x5\n"
            "  Internetadresse       Physische Adresse     Typ\n"
            "  192.168.178.1         aa-bb-cc-11-22-33     dynamisch\n"
            "  192.168.178.42        78-c4-ab-12-34-56     dynamisch\n"
        )
        self.assertEqual(checks.parse_arp_for_quest(arp_out), "192.168.178.42")
        self.assertIsNone(checks.parse_arp_for_quest("192.168.1.1  aa-bb-cc-dd-ee-ff"))

    def test_parse_ping_german(self) -> None:
        ping_de = (
            "Ping wird ausgeführt für 192.168.178.42 mit 32 Bytes Daten:\n"
            "Antwort von 192.168.178.42: Bytes=32 Zeit=3ms TTL=64\n"
            "Antwort von 192.168.178.42: Bytes=32 Zeit=4ms TTL=64\n"
            "Antwort von 192.168.178.42: Bytes=32 Zeit=2ms TTL=64\n"
            "Antwort von 192.168.178.42: Bytes=32 Zeit=3ms TTL=64\n"
            "    Pakete: Gesendet = 4, Empfangen = 4, Verloren = 0 (0% Verlust),\n"
        )
        res = checks.parse_ping_output(ping_de)
        self.assertTrue(res["reachable"])
        self.assertEqual(res["avg_ms"], 3.0)
        self.assertEqual(res["jitter_ms"], 2.0)
        self.assertEqual(res["loss_pct"], 0)

    def test_parse_ping_english_unreachable(self) -> None:
        ping_en = (
            "Request timed out.\n"
            "    Packets: Sent = 4, Received = 0, Lost = 4 (100% loss),\n"
        )
        res = checks.parse_ping_output(ping_en)
        self.assertFalse(res["reachable"])
        self.assertEqual(res["loss_pct"], 100)


if __name__ == "__main__":
    unittest.main()
