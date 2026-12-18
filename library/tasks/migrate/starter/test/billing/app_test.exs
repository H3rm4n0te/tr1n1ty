defmodule Billing.AppTest do
  # Example tests of the v3 app. The hidden tests cover every rule in TASK.md.
  use ExUnit.Case, async: false
  import Billing.TestDB
  alias Billing.{Invoices, Money, Payments}

  setup do
    fresh!(v3())
    query!("INSERT INTO customers (name, email, inserted_at, updated_at) VALUES ('Ada', 'ada@example.test', now(), now())")
    [[customer_id]] = rows("SELECT id FROM customers")
    {:ok, customer_id: customer_id}
  end

  test "create, issue and pay an invoice", %{customer_id: cid} do
    lines = [%{description: "Widget", quantity: 2, unit_price_cents: 1250}, %{description: "Discount", quantity: 1, unit_price_cents: -500}]
    assert {:ok, inv} = Invoices.create_invoice(cid, %{number: "INV-1", issued_on: ~D[2026-03-01], due_on: ~D[2026-03-31]}, lines)
    assert inv.total_cents == 2000
    assert Enum.map(inv.line_items, & &1.position) == [1, 2]

    assert {:ok, _} = Invoices.issue_invoice(inv.id)
    assert {:ok, _} = Payments.record_payment(inv.id, 1500, "card", ~U[2026-03-10 12:00:00Z])
    assert {:error, :overpayment} = Payments.record_payment(inv.id, 501, "card", ~U[2026-03-10 12:05:00Z])
    assert {:ok, _} = Payments.record_payment(inv.id, 500, "cash", ~U[2026-03-10 23:30:00Z])
    assert rows("SELECT status, paid_cents FROM invoices") == [["paid", 2000]]
    assert Payments.daily_takings(~D[2026-03-10]) == %{"card" => 1500}
    assert Payments.daily_takings(~D[2026-03-11]) == %{"cash" => 500}
  end

  test "money format" do
    assert Money.format(123_456, "EUR") == "1,234.56 EUR"
    assert Money.format(-5, "EUR") == "-0.05 EUR"
  end
end
