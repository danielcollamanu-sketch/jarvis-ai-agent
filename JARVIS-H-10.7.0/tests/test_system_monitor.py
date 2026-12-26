from tools.system_monitor import SystemMonitor


def test_system_monitor_returns_passive_snapshot():
    data = SystemMonitor().snapshot()
    assert data["platform"]
    assert data["python"]
    assert data["cpu_count"] >= 1
    assert "disk_free_gb" in data
    assert "captured_at" in data
    assert "process_count" in data or data["psutil_available"] is False
