# ADR-0011: Unit price from pack price — rounding

- Status: Accepted (owner decision, 2026-12-03)
- Date: 2026-12-03

## Decision
- Price per physical unit = pack price ÷ units per pack, computed with `Decimal` and rounded
  `ROUND_HALF_UP` to **4 decimal places**.
- The original pack price, pack quantity and units per pack are always retained unchanged for
  reconciliation; the rounding remainder `pack price − unit price × units per pack` is recorded,
  not silently absorbed.
- Never multiply a pack price by a physical quantity.

Example: a 5-pack at 42.41 EUR → 8.4820 EUR per unit, remainder 0.0000. A 3-pack at 10.00 EUR
→ 3.3333 EUR per unit, remainder 0.0001.

## Consequences
Sales-order line totals in InvenTree may differ from the marketplace total by the recorded
remainder; reconciliation uses the retained pack values. Tax and fees are not part of this rule.
