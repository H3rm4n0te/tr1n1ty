defmodule Billing.Payments do
  @moduledoc "Payments received for invoices."
  import Ecto.Query
  alias Billing.{Invoice, LineItem, Payment, Repo}

  @doc "Records a payment for a sent invoice; marks the invoice paid when fully paid."
  def record_payment(invoice_id, amount, method, paid_at \\ NaiveDateTime.local_now()) do
    case Repo.get(Invoice, invoice_id) do
      nil ->
        {:error, :not_found}

      %Invoice{status: "sent"} = invoice ->
        total = Repo.one(from l in LineItem, where: l.invoice_id == ^invoice.id, select: sum(l.quantity * l.unit_price)) || 0.0
        paid = Repo.one(from p in Payment, where: p.invoice_id == ^invoice.id, select: sum(p.amount)) || 0.0

        if paid + amount > total do
          {:error, :overpayment}
        else
          attrs = %{invoice_id: invoice.id, amount: amount, method: method, paid_at: NaiveDateTime.truncate(paid_at, :second)}

          with {:ok, payment} <- %Payment{} |> Payment.changeset(attrs) |> Repo.insert() do
            if paid + amount == total do
              invoice |> Ecto.Changeset.change(status: "paid") |> Repo.update!()
            end

            {:ok, payment}
          end
        end

      %Invoice{} ->
        {:error, :not_open}
    end
  end

  @doc "Sum of the payments of one day, per payment method."
  def daily_takings(date) do
    from(p in Payment,
      where: fragment("?::date", p.paid_at) == ^date,
      group_by: p.method,
      select: {p.method, sum(p.amount)}
    )
    |> Repo.all()
    |> Map.new()
  end
end
