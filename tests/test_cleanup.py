from configvault.collector.cleanup import clean_config
from conftest import FRR_RUNNING


def test_frr_banner_lines_are_removed():
    cleaned = clean_config(FRR_RUNNING)
    assert cleaned.startswith("!\nfrr version")
    assert "Building configuration" not in cleaned
    assert "Current configuration" not in cleaned
    assert cleaned.endswith("end\n")


def test_ios_timestamps_and_ntp_drift_are_removed():
    raw = (
        "Building configuration...\r\n\r\n"
        "Current configuration : 1543 bytes\r\n"
        "!\r\n"
        "! Last configuration change at 10:21:05 UTC Thu Dec 3 2026 by netops\r\n"
        "! NVRAM config last updated at 10:21:10 UTC Thu Dec 3 2026 by netops\r\n"
        "version 15.2\r\n"
        "ntp clock-period 17179870\r\n"
        "hostname core-sw1   \r\n"
        "end\r\n"
    )
    assert clean_config(raw) == "!\nversion 15.2\nhostname core-sw1\nend\n"


def test_same_config_read_twice_is_identical():
    # The point of the cleanup: no spurious differences between two reads.
    first = FRR_RUNNING
    second = FRR_RUNNING.replace("Current configuration:", "Current configuration: 812 bytes")
    assert clean_config(first) == clean_config(second)


def test_empty_output():
    assert clean_config("Building configuration...\n\n") == ""
