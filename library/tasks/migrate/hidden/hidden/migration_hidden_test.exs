defmodule Billing.MigrationHiddenTest do
  use ExUnit.Case, async: false
  import Billing.TestDB

  @seed File.read!(Path.join(__DIR__, "v1_seed.sql"))
  @tables ~w(customers invoices line_items payments)

  defp seeded!(version) do
    fresh!(v1())
    load_sql!(@seed)
    migrate!(version)
  end

  defp pg_error(fun) do
    try do
      fun.()
      :no_error
    rescue
      e in Postgrex.Error -> {e.postgres[:pg_code], e.postgres[:constraint]}
    end
  end

  defp snapshot_data do
    for t <- @tables, into: %{} do
      cols =
        rows("SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = $1 ORDER BY column_name", [t])
        |> List.flatten()

      {t, rows("SELECT #{Enum.join(cols, ", ")} FROM #{t} ORDER BY id")}
    end
  end

  defp snapshot_schema do
    for t <- @tables, into: %{} do
      {t, {columns(t), constraints(t), indexes(t)}}
    end
  end

  # ---------------------------------------------------------------- v2

  test "v2 customers: e-mails normalized, duplicates merged, invoices moved" do
    seeded!(v2())

    assert rows("SELECT id, name, email FROM customers ORDER BY id") == [
             [1, "Ada Shop", "ada@example.test"],
             [2, "Bolt GmbH", "billing@bolt.example"],
             [4, "Cora", "cora@example.test"],
             [6, "Dino", "dino@example.test"],
             [7, "Eve", "eve@example.test"]
           ]

    assert rows("SELECT id, customer_id FROM invoices ORDER BY id") ==
             [[1, 1], [2, 1], [3, 2], [4, 2], [5, 4], [6, 7], [7, 2], [8, 4]]

    assert rows("SELECT id, updated_at FROM customers WHERE id = 1") == [[1, ~N[2025-02-01 10:00:01]]]
  end

  test "v2 invoice statuses" do
    seeded!(v2())

    assert rows("SELECT id, status FROM invoices ORDER BY id") == [
             [1, "open"], [2, "paid"], [3, "draft"], [4, "void"],
             [5, "void"], [6, "void"], [7, "open"], [8, "open"]
           ]
  end

  test "v2 line items: junk deleted, unit prices in cents" do
    seeded!(v2())

    assert rows("SELECT id, invoice_id, description, quantity, unit_price_cents FROM line_items ORDER BY id") == [
             [1, 1, "Widget", 3, 268],
             [2, 1, "Discount", 1, -13],
             [4, 2, "Consulting", 2, 29],
             [5, 2, "Hosting", 1, 123_450],
             [7, 3, "Thing", 4, 101],
             [8, 4, "Fee", 1, 1999],
             [9, 5, "Fee", 2, 2],
             [10, 6, "Rush", 1, 11],
             [12, 8, "Setup", 1, -1056],
             [13, 8, "Licence", 3, 3333],
             [14, 8, "Support", 2, 5000],
             [20, 1, "Extra", 1, 1]
           ]
  end

  test "v2 invoice totals" do
    seeded!(v2())

    assert rows("SELECT id, total_cents FROM invoices ORDER BY id") == [
             [1, 792], [2, 123_508], [3, 404], [4, 1999], [5, 4], [6, 11], [7, 0], [8, 18_943]
           ]
  end

  test "v2 payment amounts in cents" do
    seeded!(v2())

    assert rows("SELECT id, invoice_id, amount_cents FROM payments ORDER BY id") ==
             [[1, 2, 10_000], [2, 2, 113_458], [3, 1, 791], [4, 8, 13], [5, 1, 1], [6, 8, 12_001]]
  end

  test "v2 schema: columns, unique indexes, status check" do
    seeded!(v2())

    inv = columns("invoices")
    assert {"bigint", "NO", "0"} = inv["total_cents"]
    refute Map.has_key?(inv, "total")
    li = columns("line_items")
    assert {"bigint", "NO", _} = li["unit_price_cents"]
    refute Map.has_key?(li, "unit_price")
    pay = columns("payments")
    assert {"bigint", "NO", _} = pay["amount_cents"]
    refute Map.has_key?(pay, "amount")

    assert indexes("customers")["customers_email_index"] =~ ~r/CREATE UNIQUE INDEX .* \(email\)$/
    assert indexes("invoices")["invoices_number_index"] =~ ~r/CREATE UNIQUE INDEX .* \(number\)$/

    assert {"23505", "customers_email_index"} =
             pg_error(fn ->
               query!("INSERT INTO customers (name, email, inserted_at, updated_at) VALUES ('X', 'cora@example.test', now(), now())")
             end)

    assert {"23505", "invoices_number_index"} =
             pg_error(fn ->
               query!("INSERT INTO invoices (customer_id, number, status, issued_on, inserted_at, updated_at) VALUES (1, 'INV-1001', 'draft', '2026-01-01', now(), now())")
             end)

    assert {"23514", "invoices_status_must_be_valid"} =
             pg_error(fn ->
               query!("INSERT INTO invoices (customer_id, number, status, issued_on, inserted_at, updated_at) VALUES (1, 'N-1', 'sent', '2026-01-01', now(), now())")
             end)

    for s <- ~w(draft open paid void) do
      query!("INSERT INTO invoices (customer_id, number, status, issued_on, inserted_at, updated_at) VALUES (1, $1, $2, '2026-01-01', now(), now())", ["N-" <> s, s])
    end
  end

  # ---------------------------------------------------------------- v3

  test "v3 paid_at converted to UTC" do
    seeded!(v3())

    assert rows("SELECT id, paid_at FROM payments ORDER BY id") == [
             [1, ~N[2026-03-28 22:30:00]],
             [2, ~N[2026-03-29 01:15:00]],
             [3, ~N[2026-06-30 22:30:00]],
             [4, ~N[2026-01-15 11:00:00]],
             [5, ~N[2026-10-25 02:30:00]],
             [6, ~N[2026-10-24 23:59:59]]
           ]

    assert {"timestamp without time zone", "NO", _} = columns("payments")["paid_at"]
  end

  test "v3 paid_cents backfilled" do
    seeded!(v3())

    assert rows("SELECT id, paid_cents, total_cents FROM invoices ORDER BY id") == [
             [1, 792, 792], [2, 123_458, 123_508], [3, 0, 404], [4, 0, 1999],
             [5, 0, 4], [6, 0, 11], [7, 0, 0], [8, 12_014, 18_943]
           ]

    assert {"bigint", "NO", "0"} = columns("invoices")["paid_cents"]
  end

  test "v3 line item positions" do
    seeded!(v3())

    assert rows("SELECT id, invoice_id, position FROM line_items ORDER BY invoice_id, position") == [
             [1, 1, 1], [2, 1, 2], [20, 1, 3],
             [4, 2, 1], [5, 2, 2],
             [7, 3, 1], [8, 4, 1], [9, 5, 1], [10, 6, 1],
             [12, 8, 1], [13, 8, 2], [14, 8, 3]
           ]

    assert {"integer", "NO", _} = columns("line_items")["position"]
  end

  test "v3 schema: indexes and foreign keys" do
    seeded!(v3())

    assert indexes("line_items")["line_items_invoice_id_position_index"] =~
             ~r/CREATE UNIQUE INDEX .* \(invoice_id, "?position"?\)$/

    idx = indexes("invoices")["invoices_customer_id_issued_on_index"]
    assert idx =~ ~r/CREATE INDEX .* \(customer_id, issued_on\)$/

    assert constraints("line_items")["line_items_invoice_id_fkey"] ==
             "FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE"

    assert constraints("payments")["payments_invoice_id_fkey"] == "FOREIGN KEY (invoice_id) REFERENCES invoices(id)"
    assert constraints("invoices")["invoices_customer_id_fkey"] == "FOREIGN KEY (customer_id) REFERENCES customers(id)"
  end

  test "v3 constraints reject bad data" do
    seeded!(v3())

    assert {"23514", "line_items_quantity_must_be_positive"} =
             pg_error(fn ->
               query!("INSERT INTO line_items (invoice_id, position, description, quantity, unit_price_cents, inserted_at, updated_at) VALUES (3, 9, 'x', 0, 5, now(), now())")
             end)

    assert {"23505", "line_items_invoice_id_position_index"} =
             pg_error(fn ->
               query!("INSERT INTO line_items (invoice_id, position, description, quantity, unit_price_cents, inserted_at, updated_at) VALUES (3, 1, 'x', 1, 5, now(), now())")
             end)

    assert {"23514", "payments_amount_must_be_positive"} =
             pg_error(fn ->
               query!("INSERT INTO payments (invoice_id, amount_cents, paid_at, method, inserted_at, updated_at) VALUES (8, 0, now(), 'card', now(), now())")
             end)

    assert {"23514", "invoices_paid_cents_within_total"} =
             pg_error(fn -> query!("UPDATE invoices SET paid_cents = total_cents + 1 WHERE id = 8") end)

    assert {"23514", "invoices_paid_cents_within_total"} =
             pg_error(fn -> query!("UPDATE invoices SET paid_cents = -1 WHERE id = 3") end)

    # payments keep their invoice
    assert {"23503", "payments_invoice_id_fkey"} = pg_error(fn -> query!("DELETE FROM invoices WHERE id = 2") end)

    # line items go with their invoice
    query!("DELETE FROM invoices WHERE id = 3")
    assert rows("SELECT count(*) FROM line_items WHERE invoice_id = 3") == [[0]]

    # good rows are accepted
    query!("INSERT INTO line_items (invoice_id, position, description, quantity, unit_price_cents, inserted_at, updated_at) VALUES (4, 2, 'ok', 1, -5, now(), now())")
    query!("UPDATE invoices SET paid_cents = total_cents WHERE id = 8")
  end

  # ---------------------------------------------------------------- rollback

  test "rollback v3 -> v2 restores the v2 data" do
    seeded!(v2())
    before = snapshot_data()
    migrate!(v3())
    assert Map.has_key?(columns("invoices"), "paid_cents"), "not at v3"
    rollback!(v3_first())
    assert snapshot_data() == before

    assert rows("SELECT version FROM schema_migrations WHERE version >= #{v3_first()}") == []
  end

  test "rollback v3 -> v2 restores the v2 schema" do
    seeded!(v2())
    before = snapshot_schema()
    migrate!(v3())
    assert Map.has_key?(columns("invoices"), "paid_cents"), "not at v3"
    rollback!(v3_first())
    after_rollback = snapshot_schema()

    for t <- @tables do
      assert after_rollback[t] == before[t], "#{t} differs after rollback"
    end
  end

  test "fresh database: empty -> v3, rollback, v3 again" do
    reset!()
    migrate!(v3())
    assert Map.has_key?(columns("invoices"), "paid_cents"), "not at v3"
    rollback!(v3_first())
    migrate!(v3())

    assert rows("SELECT count(*) FROM schema_migrations WHERE version > #{v1()}") |> hd() |> hd() >= 2
    query!("INSERT INTO customers (name, email, inserted_at, updated_at) VALUES ('N', 'n@example.test', now(), now())")
    query!("INSERT INTO invoices (customer_id, number, issued_on, total_cents, inserted_at, updated_at) SELECT id, 'F-1', '2026-01-01', 500, now(), now() FROM customers")
    query!("INSERT INTO line_items (invoice_id, position, description, quantity, unit_price_cents, inserted_at, updated_at) SELECT id, 1, 'x', 1, 500, now(), now() FROM invoices")
    assert rows("SELECT status, paid_cents, currency FROM invoices") == [["draft", 0, "EUR"]]
  end
end
