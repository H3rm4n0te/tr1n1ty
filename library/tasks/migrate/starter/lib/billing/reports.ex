defmodule Billing.Reports do
  @moduledoc "Receivables reports."
  import Ecto.Query
  alias Billing.Repo

  @doc "Outstanding amount of sent invoices, grouped by how many days they are overdue."
  def aging(as_of) do
    rows =
      from(i in "invoices",
        left_join: l in "line_items", on: l.invoice_id == i.id,
        left_join: p in "payments", on: p.invoice_id == i.id,
        where: i.status == "sent",
        group_by: [i.id, i.due_on],
        select: {i.due_on, sum(l.quantity * l.unit_price) - coalesce(sum(p.amount), 0.0)}
      )
      |> Repo.all()

    Enum.reduce(rows, %{"current" => 0.0, "1-30" => 0.0, "31-60" => 0.0, "61+" => 0.0}, fn {due_on, open}, acc ->
      days = if due_on, do: Date.diff(as_of, due_on), else: 0

      bucket =
        cond do
          days <= 0 -> "current"
          days < 30 -> "1-30"
          days < 60 -> "31-60"
          true -> "61+"
        end

      Map.update!(acc, bucket, &(&1 + (open || 0.0)))
    end)
  end

  @doc "Outstanding amount per customer."
  def customer_balances do
    from(c in "customers",
      join: i in "invoices", on: i.customer_id == c.id,
      join: l in "line_items", on: l.invoice_id == i.id,
      left_join: p in "payments", on: p.invoice_id == i.id,
      where: i.status == "sent",
      group_by: [c.id, c.name],
      order_by: [desc: sum(l.quantity * l.unit_price)],
      select: %{customer_id: c.id, name: c.name, outstanding: sum(l.quantity * l.unit_price) - coalesce(sum(p.amount), 0.0)}
    )
    |> Repo.all()
  end
end
