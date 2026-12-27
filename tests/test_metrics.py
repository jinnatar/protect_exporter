from datetime import datetime, timezone
from ipaddress import ip_address
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock

from prometheus_client import REGISTRY, Gauge

from protect_exporter import metrics


def camera(camera_id: str, name: str | None):
    timestamp = datetime(2025, 4, 27, tzinfo=timezone.utc)
    return SimpleNamespace(
        id=camera_id,
        name=name,
        mac="00:00:00:00:00:01",
        host=ip_address("192.0.2.1"),
        type="camera",
        hardware_revision=1,
        firmware_version="1.0",
        firmware_build=8,
        state="CONNECTED",
        up_since=timestamp,
        connected_since=timestamp,
        last_seen=timestamp,
        wired_connection_state=SimpleNamespace(phy_rate=100),
        stats=SimpleNamespace(rx_bytes=45, tx_bytes=30),
    )


class TestCameraMetrics(TestCase):
    def setUp(self):
        self.response = MagicMock()
        self.response.nvr.name = "Recorder"

    def tearDown(self):
        for gauge in vars(metrics).values():
            if isinstance(gauge, Gauge):
                gauge.clear()

    def update(self, *cameras: SimpleNamespace):
        self.response.cameras = {c.id: c for c in cameras}
        metrics.extract_metrics(self.response)
        return [
            sample
            for metric in REGISTRY.collect()
            for sample in metric.samples
            if sample.name.startswith("protect_camera_")
        ]

    def test_rename_and_remove_by_id(self):
        first = camera("a", "Front")
        second = camera("b", "Entrance")
        before = self.update(first, second)

        first.name = second.name
        after = self.update(first, second)
        self.assertCountEqual(
            [(s.name, s.labels["id"]) for s in after],
            [(s.name, s.labels["id"]) for s in before],
        )
        self.assertEqual({s.labels["name"] for s in after}, {"Entrance"})
        self.assertEqual({s.labels["id"] for s in self.update(second)}, {"b"})
        self.assertEqual(self.update(), [])

    def test_changed_info_and_missing_optional_metrics(self):
        device = camera("a", None)
        device.up_since = None
        device.stats.rx_bytes = None
        self.update(device)

        device.firmware_build = 9
        device.state = "DISCONNECTED"
        self.update(device)
        samples = self.update(device)
        info = [s.labels for s in samples if s.name == "protect_camera_info"]
        self.assertEqual([labels["build"] for labels in info], ["9"])
        self.assertEqual(info[0]["name"], "Unknown")
        connected = [s.value for s in samples if s.name == "protect_camera_connected"]
        self.assertEqual(connected, [0])
        self.assertEqual(self.update(), [])
