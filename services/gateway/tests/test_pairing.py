import json

import pytest

from dropshot_gateway.pairing import MAX_FAILURES, PairingError, PairingStore


class FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def store(tmp_path):
    return PairingStore(tmp_path / "devices.json", pin_ttl_s=600, clock=FakeClock())


def test_pin_is_six_digits(store):
    pin = store.current_pin()
    assert len(pin) == 6 and pin.isdigit()


def test_pair_issues_token_and_rotates_pin(store):
    pin = store.current_pin()
    device_id, token = store.pair(pin, "Court tablet", "192.168.1.20")
    assert store.verify(token) == device_id
    assert store.verify("not-a-token") is None
    assert store.verify(None) is None
    if store.current_pin() == pin:
        pytest.skip("the new random PIN equals the old one (1 in a million)")
    with pytest.raises(PairingError):
        store.pair(pin, "second", "192.168.1.21")  # a PIN pairs exactly one tablet


def test_only_token_hash_is_stored(store):
    _, token = store.pair(store.current_pin(), "Tab", "10.0.0.5")
    saved = store.path.read_text(encoding="utf-8")
    assert token not in saved
    reloaded = PairingStore(store.path, clock=FakeClock())
    assert reloaded.verify(token) is not None
    assert json.loads(saved)["devices"]


def test_wrong_pin_locks_after_max_failures(store):
    wrong = "000000" if store.current_pin() != "000000" else "111111"
    for _ in range(MAX_FAILURES):
        with pytest.raises(PairingError) as err:
            store.pair(wrong, "x", "10.0.0.9")
        assert err.value.code == "invalid"
    with pytest.raises(PairingError) as err:
        store.pair(store.current_pin(), "x", "10.0.0.9")  # even the right PIN is refused while locked
    assert err.value.code == "locked"
    store.clock.t += 61
    device_id, _ = store.pair(store.current_pin(), "x", "10.0.0.9")
    assert device_id.startswith("tab-")


def test_lockout_is_per_client(store):
    wrong = "000000" if store.current_pin() != "000000" else "111111"
    for _ in range(MAX_FAILURES):
        with pytest.raises(PairingError):
            store.pair(wrong, "x", "10.0.0.9")
    store.pair(store.current_pin(), "x", "10.0.0.10")


def test_pin_expires(store):
    store.current_pin()
    store.clock.t += 601
    assert store.pin_expires_in() == 0
    store.current_pin()  # an expired PIN is replaced on the next read
    assert store.pin_expires_in() == pytest.approx(600)


def test_revoke(store):
    device_id, token = store.pair(store.current_pin(), "Tab", "10.0.0.5")
    assert store.revoke(device_id)
    assert store.verify(token) is None
    assert not store.revoke(device_id)
    assert store.listing() == []
