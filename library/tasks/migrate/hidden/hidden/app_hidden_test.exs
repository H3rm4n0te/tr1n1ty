defmodule Billing.AppHiddenTest do
  use ExUnit.Case, async: false
  import Billing.TestDB
  alias Billing.{Customers, Invoices, Money, Payments, Reports}

  setup do
    fresh!(v3())
    :ok
  end

  defp errors_on(changeset) do
    Ecto.Changeset.traverse_errors(changeset, fn {msg, opts} ->
      Regex.replace(~r"%{(\w+)}", msg, fn _, key -> opts |> Keyword.get(String.to_existing_atom(key), key) |> to_string() end)
    end)
  end

  defp customer!(id, name, email \\ nil) do
    query!("INSERT INTO customers (id, name, email, inserted_at, updated_at) VALUES ($1, $2, $3, now(), now())",
      [id, name, email || "c#{id}@example.test"])
  end

  # invoice!(id, customer_id, number, status, due_on, total, paid)
  defp invoice!(id, cid, number, status, due_on, total, paid \\ 0, issued_on \\ ~D[2026-01-01]) do
    query!(
      "INSERT INTO invoices (id, customer_id, number, status, issued_on, due_on, currency, total_cents, paid_cents, inserted_at, updated_at) VALUES ($1, $2, $3, $4, $5, $6, 'EUR', $7, $8, now(), now())",
      [id, cid, number, status, issued_on, due_on, total, paid]
    )
  end

  defp line!(id, invoice_id, position, desc, qty, price) do
    query!(
      "INSERT INTO line_items (id, invoice_id, position, description, quantity, unit_price_cents, inserted_at, updated_at) VALUES ($1, $2, $3, $4, $5, $6, now(), now())",
      [id, invoice_id, position, desc, qty, price]
    )
  end

  defp payment!(id, invoice_id, cents, paid_at, method) do
    query!(
      "INSERT INTO payments (id, invoice_id, amount_cents, paid_at, method, inserted_at, updated_at) VALUES ($1, $2, $3, $4, $5, now(), now())",
      [id, invoice_id, cents, paid_at, method]
    )
  end

  defp count(table), do: rows("SELECT count(*) FROM #{table}") |> hd() |> hd()

  defp fix_sequences do
    for t <- ~w(customers invoices line_items payments), do: query!("SELECT setval('#{t}_id_seq', 1000)")
  end

  # ---------------------------------------------------------------- customers, money

  test "customers: normalized e-mail, unique and validation errors" do
    assert {:ok, c} = Customers.create_customer(%{name: "Foo", email: "  Foo@Bar.Test "})
    assert c.email == "foo@bar.test"
    assert rows("SELECT email FROM customers") == [["foo@bar.test"]]

    assert {:error, cs} = Customers.create_customer(%{name: "Foo 2", email: "FOO@bar.test"})
    assert errors_on(cs)[:email] == ["has already been taken"]

    assert {:error, cs} = Customers.create_customer(%{name: "X", email: "not an email"})
    assert errors_on(cs)[:email] == ["has invalid format"]

    assert {:error, cs} = Customers.create_customer(%{email: "x@y.test"})
    assert errors_on(cs)[:name] == ["can't be blank"]
    assert count("customers") == 1
  end

  test "money format" do
    assert Money.format(123_456, "EUR") == "1,234.56 EUR"
    assert Money.format(-5, "EUR") == "-0.05 EUR"
    assert Money.format(0, "USD") == "0.00 USD"
    assert Money.format(-100_000_000, "USD") == "-1,000,000.00 USD"
    assert Money.format(-12_345, "EUR") == "-123.45 EUR"
    assert Money.format(100_000, "EUR") == "1,000.00 EUR"
    assert Money.format(7, "CHF") == "0.07 CHF"
  end

  # ---------------------------------------------------------------- invoices

  test "create_invoice: positions, total, preload" do
    customer!(1, "Ada")
    fix_sequences()

    lines = [
      %{description: "A", quantity: 2, unit_price_cents: 250},
      %{description: "B", quantity: 1, unit_price_cents: -100},
      %{description: "C", quantity: 3, unit_price_cents: 99}
    ]

    assert {:ok, inv} = Invoices.create_invoice(1, %{number: "A-1", issued_on: ~D[2026-03-01], due_on: ~D[2026-03-31]}, lines)
    assert inv.status == "draft"
    assert inv.total_cents == 697
    assert Enum.map(inv.line_items, &{&1.position, &1.description}) == [{1, "A"}, {2, "B"}, {3, "C"}]

    assert rows("SELECT number, status, total_cents, paid_cents, currency FROM invoices") == [["A-1", "draft", 697, 0, "EUR"]]
    assert rows("SELECT position, description, quantity, unit_price_cents FROM line_items ORDER BY position") ==
             [[1, "A", 2, 250], [2, "B", 1, -100], [3, "C", 3, 99]]
  end

  test "create_invoice: invalid line or customer stores nothing" do
    customer!(1, "Ada")
    fix_sequences()

    lines = [%{description: "A", quantity: 2, unit_price_cents: 250}, %{description: "B", quantity: 0, unit_price_cents: 1}]
    assert {:error, %Ecto.Changeset{} = cs} = Invoices.create_invoice(1, %{number: "A-1", issued_on: ~D[2026-03-01]}, lines)
    assert errors_on(cs)[:quantity] == ["must be greater than 0"]
    assert {count("invoices"), count("line_items")} == {0, 0}

    lines = [%{description: "A", quantity: 2, unit_price_cents: 250}, %{quantity: 1, unit_price_cents: 1}]
    assert {:error, %Ecto.Changeset{} = cs} = Invoices.create_invoice(1, %{number: "A-2", issued_on: ~D[2026-03-01]}, lines)
    assert errors_on(cs)[:description] == ["can't be blank"]
    assert {count("invoices"), count("line_items")} == {0, 0}

    lines = [%{description: "A", quantity: 2, unit_price_cents: 250}]
    assert {:error, %Ecto.Changeset{} = cs} = Invoices.create_invoice(999_999, %{number: "A-3", issued_on: ~D[2026-03-01]}, lines)
    assert errors_on(cs)[:customer_id] == ["does not exist"]
    assert {count("invoices"), count("line_items")} == {0, 0}

    assert {:ok, _} = Invoices.create_invoice(1, %{number: "A-4", issued_on: ~D[2026-03-01]}, lines)
    assert {count("invoices"), count("line_items")} == {1, 1}
  end

  test "create_invoice: duplicate number is a changeset error" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "open", nil, 100)
    fix_sequences()

    lines = [%{description: "A", quantity: 1, unit_price_cents: 5}]
    assert {:error, %Ecto.Changeset{} = cs} = Invoices.create_invoice(1, %{number: "A-1", issued_on: ~D[2026-03-01]}, lines)
    assert errors_on(cs)[:number] == ["has already been taken"]
    assert {count("invoices"), count("line_items")} == {1, 0}
  end

  test "add_line_item: appends, updates total, error cases" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "draft", nil, 700)
    line!(1, 1, 1, "x", 2, 100)
    line!(2, 1, 2, "y", 1, 500)
    invoice!(2, 1, "A-2", "open", nil, 100)
    fix_sequences()

    assert {:ok, item} = Invoices.add_line_item(1, %{description: "z", quantity: 3, unit_price_cents: -50})
    assert item.position == 3
    assert rows("SELECT total_cents FROM invoices WHERE id = 1") == [[550]]

    assert {:error, %Ecto.Changeset{} = cs} = Invoices.add_line_item(1, %{description: "bad", quantity: -1, unit_price_cents: 5})
    assert errors_on(cs)[:quantity] == ["must be greater than 0"]
    assert {:error, :not_draft} = Invoices.add_line_item(2, %{description: "z", quantity: 1, unit_price_cents: 5})
    assert {:error, :not_found} = Invoices.add_line_item(999_999, %{description: "z", quantity: 1, unit_price_cents: 5})

    assert rows("SELECT total_cents FROM invoices WHERE id = 1") == [[550]]
    assert rows("SELECT position FROM line_items WHERE invoice_id = 1 ORDER BY position") == [[1], [2], [3]]
    assert count("line_items") == 3
  end

  test "add_line_item: concurrent calls" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "draft", nil, 500)
    line!(1, 1, 1, "x", 1, 500)
    fix_sequences()

    results =
      1..20
      |> Task.async_stream(fn i -> Invoices.add_line_item(1, %{description: "l#{i}", quantity: 1, unit_price_cents: 100 + i}) end,
        max_concurrency: 20, timeout: 20_000)
      |> Enum.map(fn {:ok, r} -> r end)

    assert Enum.all?(results, &match?({:ok, _}, &1)), inspect(Enum.reject(results, &match?({:ok, _}, &1)) |> Enum.take(2))
    assert rows("SELECT position FROM line_items WHERE invoice_id = 1 ORDER BY position") == Enum.map(1..21, &[&1])
    assert rows("SELECT total_cents FROM invoices WHERE id = 1") == [[500 + 20 * 100 + div(20 * 21, 2)]]
  end

  test "issue_invoice and delete_invoice" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "draft", nil, 700)
    line!(1, 1, 1, "x", 7, 100)
    invoice!(2, 1, "A-2", "draft", nil, 0)
    invoice!(3, 1, "A-3", "draft", nil, 300)
    line!(2, 3, 1, "x", 1, 100)
    line!(3, 3, 2, "y", 1, 200)
    invoice!(4, 1, "A-4", "open", nil, 100)
    fix_sequences()

    assert {:ok, inv} = Invoices.issue_invoice(1)
    assert inv.status == "open"
    assert rows("SELECT status FROM invoices WHERE id = 1") == [["open"]]
    assert {:error, :not_draft} = Invoices.issue_invoice(1)
    assert {:error, :empty} = Invoices.issue_invoice(2)
    assert {:error, :not_found} = Invoices.issue_invoice(999_999)

    assert :ok = Invoices.delete_invoice(3)
    assert rows("SELECT count(*) FROM line_items WHERE invoice_id = 3") == [[0]]
    assert rows("SELECT count(*) FROM invoices WHERE id = 3") == [[0]]
    assert {:error, :not_draft} = Invoices.delete_invoice(4)
    assert {:error, :not_found} = Invoices.delete_invoice(999_999)
    assert count("invoices") == 3
  end

  test "overdue_invoices: filter, order, preloads, at most 3 queries" do
    customer!(1, "Ada")
    customer!(2, "Bolt")
    customer!(3, "Cora")
    today = ~D[2026-05-15]
    invoice!(1, 2, "N-20", "open", ~D[2026-05-01], 100)
    invoice!(2, 1, "N-10", "open", ~D[2026-05-01], 100)
    invoice!(3, 3, "N-05", "open", ~D[2026-05-14], 100)
    invoice!(4, 1, "N-01", "open", ~D[2026-04-01], 100)
    invoice!(5, 2, "N-02", "open", today, 100)
    invoice!(6, 2, "N-03", "open", nil, 100)
    invoice!(7, 3, "N-04", "draft", ~D[2026-01-01], 100)
    invoice!(8, 3, "N-06", "paid", ~D[2026-01-01], 100, 100)
    invoice!(9, 3, "N-07", "void", ~D[2026-01-01], 100)
    for i <- 10..30, do: invoice!(i, 3, "Z-#{i}", "open", ~D[2026-02-01], 100)
    line!(1, 2, 2, "second", 1, 50)
    line!(2, 2, 1, "first", 1, 50)
    line!(3, 4, 3, "c", 1, 10)
    line!(4, 4, 1, "a", 1, 10)
    line!(5, 4, 2, "b", 1, 80)
    for i <- 10..30, do: line!(100 + i, i, 1, "z", 1, 100)

    {list, n} = count_queries(fn -> Invoices.overdue_invoices(today) end)
    assert n <= 3, "#{n} queries"
    numbers = Enum.map(list, & &1.number)
    assert numbers == Enum.map(10..30, &"Z-#{&1}") ++ ["N-01", "N-10", "N-20", "N-05"]

    by = Map.new(list, &{&1.number, &1})
    assert by["N-01"].customer.name == "Ada"
    assert by["N-20"].customer.name == "Bolt"
    assert by["N-05"].customer.name == "Cora"
    assert Enum.map(by["N-10"].line_items, & &1.description) == ["first", "second"]
    assert Enum.map(by["N-01"].line_items, & &1.description) == ["a", "b", "c"]
    assert by["N-20"].line_items == []
  end

  # ---------------------------------------------------------------- payments

  test "record_payment: rules and status" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "open", nil, 5000, 1000)
    payment!(1, 1, 1000, ~N[2026-04-01 10:00:00], "card")
    invoice!(2, 1, "A-2", "draft", nil, 5000)
    invoice!(3, 1, "A-3", "void", nil, 5000)
    fix_sequences()

    assert {:ok, p} = Payments.record_payment(1, 3000, "card", ~U[2026-05-01 10:00:00.123456Z])
    assert p.amount_cents == 3000
    assert rows("SELECT paid_at, amount_cents, method FROM payments WHERE id = $1", [p.id]) ==
             [[~N[2026-05-01 10:00:00], 3000, "card"]]
    assert rows("SELECT paid_cents, status FROM invoices WHERE id = 1") == [[4000, "open"]]

    assert {:error, :overpayment} = Payments.record_payment(1, 1001, "cash", ~U[2026-05-02 10:00:00Z])
    assert {:error, %Ecto.Changeset{} = cs} = Payments.record_payment(1, 0, "cash", ~U[2026-05-02 10:00:00Z])
    assert Map.has_key?(errors_on(cs), :amount_cents)
    assert {:error, %Ecto.Changeset{} = cs} = Payments.record_payment(1, 10, "bitcoin", ~U[2026-05-02 10:00:00Z])
    assert errors_on(cs)[:method] == ["is invalid"]
    assert {:error, %Ecto.Changeset{}} = Payments.record_payment(2, -5, "cash", ~U[2026-05-02 10:00:00Z])
    assert {:error, :not_open} = Payments.record_payment(2, 5, "cash", ~U[2026-05-02 10:00:00Z])
    assert {:error, :not_open} = Payments.record_payment(3, 5, "cash", ~U[2026-05-02 10:00:00Z])
    assert {:error, :not_found} = Payments.record_payment(999_999, 5, "cash", ~U[2026-05-02 10:00:00Z])

    assert {:ok, _} = Payments.record_payment(1, 1000, "transfer", ~U[2026-05-03 10:00:00Z])
    assert rows("SELECT paid_cents, status FROM invoices WHERE id = 1") == [[5000, "paid"]]
    assert {:error, :not_open} = Payments.record_payment(1, 1, "cash", ~U[2026-05-04 10:00:00Z])
    assert count("payments") == 3
  end

  test "record_payment: concurrent payments never overpay" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "open", nil, 10_000)
    invoice!(2, 1, "A-2", "open", nil, 10_000)
    fix_sequences()

    run = fn id, amount ->
      1..25
      |> Task.async_stream(fn _ -> Payments.record_payment(id, amount, "card", ~U[2026-05-01 10:00:00Z]) end,
        max_concurrency: 25, timeout: 20_000)
      |> Enum.map(fn {:ok, r} -> r end)
    end

    r1 = run.(1, 1000)
    assert Enum.count(r1, &match?({:ok, _}, &1)) == 10
    # once the invoice is paid, later calls get :not_open (checked before :overpayment)
    assert Enum.count(r1, &(&1 in [{:error, :overpayment}, {:error, :not_open}])) == 15
    assert rows("SELECT paid_cents, status FROM invoices WHERE id = 1") == [[10_000, "paid"]]

    r2 = run.(2, 700)
    assert Enum.count(r2, &match?({:ok, _}, &1)) == 14
    assert Enum.count(r2, &(&1 == {:error, :overpayment})) == 11
    assert rows("SELECT paid_cents, status FROM invoices WHERE id = 2") == [[9800, "open"]]

    assert rows("SELECT invoice_id, count(*), sum(amount_cents)::bigint FROM payments GROUP BY invoice_id ORDER BY invoice_id") ==
             [[1, 10, 10_000], [2, 14, 9800]]
  end

  test "daily_takings: Europe/Berlin business day, integer cents" do
    customer!(1, "Ada")
    invoice!(1, 1, "A-1", "open", nil, 1_000_000, 0)
    payment!(1, 1, 500, ~N[2026-07-01 22:30:00], "card")
    payment!(2, 1, 100, ~N[2026-07-01 21:59:59], "card")
    payment!(3, 1, 200, ~N[2026-07-01 00:15:00], "transfer")
    payment!(4, 1, 50, ~N[2026-06-30 22:00:00], "cash")
    payment!(5, 1, 7, ~N[2026-06-30 21:59:59], "cash")
    payment!(6, 1, 300, ~N[2026-01-10 23:00:00], "card")
    payment!(7, 1, 30, ~N[2026-01-10 22:59:59], "card")
    payment!(8, 1, 1, ~N[2026-01-11 01:00:00], "card")

    assert Payments.daily_takings(~D[2026-07-01]) == %{"card" => 100, "transfer" => 200, "cash" => 50}
    assert Payments.daily_takings(~D[2026-07-02]) == %{"card" => 500}
    assert Payments.daily_takings(~D[2026-06-30]) == %{"cash" => 7}
    assert Payments.daily_takings(~D[2026-01-11]) == %{"card" => 301}
    assert Payments.daily_takings(~D[2026-01-10]) == %{"card" => 30}
    assert Payments.daily_takings(~D[2026-03-01]) == %{}
  end

  # ---------------------------------------------------------------- reports

  test "aging buckets" do
    customer!(1, "Ada")
    as_of = ~D[2026-05-31]
    invoice!(1, 1, "A-1", "open", nil, 1000, 1)
    invoice!(2, 1, "A-2", "open", ~D[2026-05-31], 2000, 0)
    invoice!(3, 1, "A-3", "open", ~D[2026-05-30], 300, 100)
    invoice!(4, 1, "A-4", "open", ~D[2026-05-01], 4000, 0)
    invoice!(5, 1, "A-5", "open", ~D[2026-04-30], 5000, 5)
    invoice!(6, 1, "A-6", "open", ~D[2026-04-01], 600, 0)
    invoice!(7, 1, "A-7", "open", ~D[2026-03-31], 7000, 0)
    invoice!(8, 1, "A-8", "draft", ~D[2026-01-01], 800, 0)
    invoice!(9, 1, "A-9", "paid", ~D[2026-01-01], 900, 900)
    invoice!(10, 1, "A-10", "void", ~D[2026-01-01], 1000, 0)
    invoice!(11, 1, "A-11", "open", ~D[2026-06-15], 11, 0)
    line!(1, 4, 1, "a", 1, 2000)
    line!(2, 4, 2, "b", 1, 2000)
    payment!(1, 5, 5, ~N[2026-05-01 10:00:00], "card")
    payment!(2, 3, 50, ~N[2026-05-01 10:00:00], "card")
    payment!(3, 3, 50, ~N[2026-05-01 10:00:00], "card")
    line!(3, 3, 1, "a", 1, 100)
    line!(4, 3, 2, "b", 1, 200)

    assert Reports.aging(as_of) == %{"current" => 999 + 2000 + 11, "1-30" => 200 + 4000, "31-60" => 4995 + 600, "61+" => 7000}
    assert Reports.aging(~D[2025-01-01]) == %{"current" => 999 + 2000 + 200 + 4000 + 4995 + 600 + 7000 + 11, "1-30" => 0, "31-60" => 0, "61+" => 0}
  end

  test "customer balances" do
    customer!(1, "Dora")
    customer!(2, "Bolt")
    customer!(3, "Cora")
    customer!(4, "Ada")
    customer!(5, "Abe")
    invoice!(1, 1, "A-1", "open", nil, 1000, 250)
    invoice!(2, 1, "A-2", "open", nil, 500, 0)
    invoice!(3, 1, "A-3", "draft", nil, 9999, 0)
    invoice!(4, 2, "A-4", "paid", nil, 700, 700)
    invoice!(5, 3, "A-5", "open", nil, 400, 100)
    invoice!(6, 4, "A-6", "open", nil, 300, 0)
    line!(1, 1, 1, "a", 1, 500)
    line!(2, 1, 2, "b", 1, 500)
    payment!(1, 1, 125, ~N[2026-05-01 10:00:00], "card")
    payment!(2, 1, 125, ~N[2026-05-01 10:00:00], "card")
    payment!(3, 5, 100, ~N[2026-05-01 10:00:00], "card")

    assert Reports.customer_balances() == [
             %{customer_id: 1, name: "Dora", outstanding_cents: 1250},
             %{customer_id: 4, name: "Ada", outstanding_cents: 300},
             %{customer_id: 3, name: "Cora", outstanding_cents: 300},
             %{customer_id: 5, name: "Abe", outstanding_cents: 0},
             %{customer_id: 2, name: "Bolt", outstanding_cents: 0}
           ]
  end
end
