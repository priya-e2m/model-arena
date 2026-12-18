from app.providers.dummy import DummyProvider


def test_cost_calculation_formula():
    p = DummyProvider(
        model_key="x", display_name="X", provider="google", model_id="m",
        price_input_per_mtok=0.5, price_output_per_mtok=1.5,
    )
    # (1000 * 0.5 + 2000 * 1.5) / 1_000_000 = (500 + 3000)/1_000_000 = 0.0035
    assert p.estimate_cost(1000, 2000) == 0.0035
    assert p.estimate_cost(None, 2000) is None
