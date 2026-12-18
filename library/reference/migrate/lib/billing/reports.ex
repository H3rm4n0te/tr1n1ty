defmodule Billing.Reports do
  @moduledoc "Receivables reports."
  import Ecto.Query
  alias Billing.{Customer, Invoice, Repo}

  @doc "Outstanding amount of open invoices, grouped by how many days they are overdue."
  def aging(as_of) do
    from(i in Invoice, where: i.status == "open", select: {i.due_on, i.total_cents - i.paid_cents})
    |> Repo.all()
    |> Enum.reduce(%{"current" => 0, "1-30" => 0, "31-60" => 0, "61+" => 0}, fn {due_on, open}, acc ->
      days = if due_on, do: Date.diff(as_of, due_on), else: 0

      bucket =
        cond do
          days <= 0 -> "current"
          days <= 30 -> "1-30"
          days <= 60 -> "31-60"
          true -> "61+"
        end

      Map.update!(acc, bucket, &(&1 + open))
    end)
  end

  @doc "Outstanding amount per customer (every customer, also those with nothing outstanding)."
  def customer_balances do
    open =
      from(i in Invoice,
        where: i.status == "open",
        group_by: i.customer_id,
        select: %{customer_id: i.customer_id, outstanding: sum(i.total_cents - i.paid_cents)}
      )

    from(c in Customer,
      left_join: o in subquery(open), on: o.customer_id == c.id,
      select: %{customer_id: c.id, name: c.name, outstanding_cents: type(coalesce(o.outstanding, 0), :integer)},
      order_by: [desc: coalesce(o.outstanding, 0), asc: c.name, asc: c.id]
    )
    |> Repo.all()
  end
end
