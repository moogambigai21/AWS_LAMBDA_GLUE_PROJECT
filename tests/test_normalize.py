from src.processing.normalize import _normalize_record, _validate_record


def test_normalize_record_maps_fields_and_extras() -> None:
    vendor_cfg = {
        "schema_mapping": {
            "sale_id": "id",
            "sale_ts": "sold_at",
            "amount": "amt",
            "currency": "currency",
        },
        "defaults": {"currency": "USD"},
    }

    input_record = {
        "id": "S-100",
        "sold_at": "2026-04-18T10:00:00Z",
        "amt": "15.4",
        "unknown_col": "x",
    }

    normalized = _normalize_record(input_record, "vendor_a", "2026-04-18", vendor_cfg)

    assert normalized["sale_id"] == "S-100"
    assert normalized["amount"] == "15.4"
    assert normalized["currency"] == "USD"
    assert normalized["extra_payload"]["unknown_col"] == "x"


def test_validate_record_rejects_invalid_amount() -> None:
    record = {
        "sale_id": "S-200",
        "vendor": "vendor_a",
        "sale_ts": "2026-04-18T10:00:00Z",
        "amount": "-1",
        "currency": "USD",
    }

    dq = {
        "required_columns": ["sale_id", "vendor", "sale_ts", "amount", "currency"],
        "amount_min": 0,
    }

    valid, errors = _validate_record(record, dq)

    assert valid is False
    assert "amount_below_min" in errors
