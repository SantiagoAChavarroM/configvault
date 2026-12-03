from pathlib import Path

import pytest

from configvault.inventory import InventoryError, load_inventory, parse_inventory


def test_defaults_apply_to_every_device():
    devices = parse_inventory(
        {
            "defaults": {"device_type": "cisco_ios", "port": 22},
            "devices": [{"name": "r1", "host": "10.0.0.1"}, {"name": "sw1", "host": "sw1.lan", "port": 2222}],
        }
    )
    assert [(d.name, d.port, d.device_type) for d in devices] == [("r1", 22, "cisco_ios"), ("sw1", 2222, "cisco_ios")]


def test_example_inventory_loads():
    example = Path(__file__).parent.parent / "inventory.example.yaml"
    assert [d.name for d in load_inventory(example)] == ["r1", "r2", "r3"]


@pytest.mark.parametrize(
    "data, message",
    [
        ([], "mapping"),
        ({"devices": []}, "non-empty"),
        ({"devices": [{"host": "10.0.0.1"}]}, "'name'"),
        ({"devices": [{"name": "../etc", "host": "10.0.0.1"}]}, "'name'"),  # becomes a file name
        ({"devices": [{"name": "r1"}]}, "'host'"),
        ({"devices": [{"name": "r1", "host": "h", "port": 70000}]}, "port"),
        ({"devices": [{"name": "r1", "host": "h", "port": True}]}, "port"),
        ({"devices": [{"name": "r1", "host": "a"}, {"name": "r1", "host": "b"}]}, "Duplicate"),
    ],
)
def test_invalid_inventories(data, message):
    with pytest.raises(InventoryError, match=message):
        parse_inventory(data)


def test_missing_and_broken_files(tmp_path):
    with pytest.raises(InventoryError, match="not found"):
        load_inventory(tmp_path / "missing.yaml")
    broken = tmp_path / "broken.yaml"
    broken.write_text("devices: [unclosed")
    with pytest.raises(InventoryError, match="Invalid YAML"):
        load_inventory(broken)
