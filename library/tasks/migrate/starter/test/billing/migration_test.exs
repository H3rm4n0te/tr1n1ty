defmodule Billing.MigrationTest do
  # Example migration tests. The hidden tests use a bigger, messier v1 data set.
  use ExUnit.Case, async: false
  import Billing.TestDB

  @seed """
  INSERT INTO customers (id, name, email, inserted_at, updated_at) VALUES
   (1, 'Ada', ' Ada@Example.test', '2025-02-01 10:00:00', '2025-02-01 10:00:00'),
   (2, 'Ada again', 'ada@example.test', '2025-02-02 10:00:00', '2025-02-02 10:00:00');
  INSERT INTO invoices (id, customer_id, number, status, issued_on, due_on, total, inserted_at, updated_at) VALUES
   (1, 2, 'INV-1', 'Sent', '2026-01-05', '2026-02-04', 1.0, '2026-01-05 09:00:00', '2026-01-05 09:00:00');
  INSERT INTO line_items (id, invoice_id, description, quantity, unit_price, inserted_at, updated_at) VALUES
   (1, 1, 'Widget', 3, 2.675, '2026-01-05 09:00:00', '2026-01-05 09:00:00'),
   (2, 1, 'Junk', 0, 1.0, '2026-01-05 09:00:00', '2026-01-05 09:00:00'),
   (3, 1, 'Discount', 1, -0.5, '2026-01-05 09:00:00', '2026-01-05 09:00:00');
  INSERT INTO payments (id, invoice_id, amount, paid_at, method, inserted_at, updated_at) VALUES
   (1, 1, 2.0, '2026-07-01 00:30:00', 'cash', '2026-07-01 00:30:00', '2026-07-01 00:30:00');
  """

  setup do
    fresh!(v1())
    load_sql!(@seed)
    :ok
  end

  test "v1 -> v2" do
    migrate!(v2())
    assert rows("SELECT id, email FROM customers ORDER BY id") == [[1, "ada@example.test"]]
    assert rows("SELECT customer_id, status, total_cents FROM invoices") == [[1, "open", 754]]
    assert rows("SELECT id, unit_price_cents FROM line_items ORDER BY id") == [[1, 268], [3, -50]]
    assert rows("SELECT amount_cents FROM payments") == [[200]]
  end

  test "v2 -> v3 and back" do
    migrate!(v3())
    assert rows("SELECT paid_at FROM payments") == [[~N[2026-06-30 22:30:00]]]
    assert rows("SELECT paid_cents FROM invoices") == [[200]]
    assert rows("SELECT id, position FROM line_items ORDER BY id") == [[1, 1], [3, 2]]

    rollback!(v3_first())
    assert rows("SELECT paid_at FROM payments") == [[~N[2026-07-01 00:30:00]]]
    refute Map.has_key?(columns("invoices"), "paid_cents")
  end
end
