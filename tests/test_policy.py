from app import tools
from app.db import get_conn


def policy(**kwargs):
    with get_conn() as conn:
        return tools.evaluate_policy(conn, **kwargs)


def test_deck_example_inverter_overheating_is_critical_amc_gold_4h():
    p = policy(site="Andheri depot", asset="inverter #14", issue="overheating issue hai")
    assert p["allowed"]
    assert p["asset"]["asset_id"] == "INV-14"
    assert (p["severity"], p["coverage"], p["sla_hours"]) == ("critical", "amc_gold", 4)
    assert p["escalate_to_supervisor"]


def test_serial_number_alone_finds_asset():
    p = policy(site="site 402", serial_no="sn 8821", issue="pump seal leak")
    assert p["asset"]["asset_id"] == "PUMP-402-A"


def test_serial_from_other_site_is_blocked():
    p = policy(site="402", serial_no="SN-5514", issue="noise")
    assert not p["allowed"]
    assert "belongs to ANDHERI-DEPOT" in p["blocked_reasons"][0]


def test_missing_asset_is_reported_as_single_field():
    p = policy(site="402", issue="noise")
    assert p["missing_fields"] == ["asset or serial_no"]


def test_expired_amc_is_chargeable():
    p = policy(site="215", asset="chiller", issue="not cooling")
    assert p["coverage"] == "chargeable"


def test_warranty_claim_blocked_when_warranty_expired():
    p = policy(site="402", asset="pump", issue="seal", ticket_type="warranty_claim")
    assert not p["allowed"]


def test_confirmation_words():
    assert tools.is_confirmation("haan kar do")
    assert tools.is_confirmation("Yes, confirm")
    assert not tools.is_confirmation("nahi, cancel karo")
    assert not tools.is_confirmation("site 402 pump seal replaced serial SN-8821 ok")
    assert tools.is_cancellation("nahi")
