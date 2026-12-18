defmodule Billing.Payments do
  @moduledoc "Payments received for invoices."
  import Ecto.Query
  alias Billing.{Invoice, Payment, Repo}

  @doc "Records a payment for an open invoice; marks the invoice paid when fully paid."
  def record_payment(invoice_id, amount_cents, method, paid_at \\ DateTime.utc_now()) do
    Repo.transaction(fn ->
      invoice = Repo.one(from i in Invoice, where: i.id == ^invoice_id, lock: "FOR UPDATE")
      attrs = %{amount_cents: amount_cents, method: method, paid_at: DateTime.truncate(paid_at, :second)}
      changeset = Payment.changeset(%Payment{}, attrs)

      cond do
        is_nil(invoice) ->
          Repo.rollback(:not_found)

        not changeset.valid? ->
          Repo.rollback(changeset)

        invoice.status != "open" ->
          Repo.rollback(:not_open)

        invoice.paid_cents + amount_cents > invoice.total_cents ->
          Repo.rollback(:overpayment)

        true ->
          payment = changeset |> Ecto.Changeset.put_change(:invoice_id, invoice.id) |> Repo.insert!()
          paid = invoice.paid_cents + amount_cents
          status = if paid == invoice.total_cents, do: "paid", else: invoice.status
          invoice |> Ecto.Changeset.change(paid_cents: paid, status: status) |> Repo.update!()
          payment
      end
    end)
  end

  @doc "Sum of the payments of one shop-local (Europe/Berlin) calendar day, per payment method."
  def daily_takings(date) do
    from(p in Payment,
      where: fragment("((? AT TIME ZONE 'UTC') AT TIME ZONE 'Europe/Berlin')::date", p.paid_at) == ^date,
      group_by: p.method,
      select: {p.method, type(sum(p.amount_cents), :integer)}
    )
    |> Repo.all()
    |> Map.new()
  end
end
