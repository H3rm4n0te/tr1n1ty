defmodule Billing.Invoices do
  @moduledoc "Invoices and their line items."
  import Ecto.Query
  alias Billing.{Invoice, LineItem, Repo}

  @doc "Creates a draft invoice with its line items, atomically."
  def create_invoice(customer_id, attrs, lines) do
    attrs = Map.merge(attrs, %{customer_id: customer_id, status: "draft"})

    Repo.transaction(fn ->
      invoice =
        case %Invoice{} |> Invoice.changeset(attrs) |> Repo.insert() do
          {:ok, invoice} -> invoice
          {:error, changeset} -> Repo.rollback(changeset)
        end

      total =
        lines
        |> Enum.with_index(1)
        |> Enum.reduce(0, fn {line, position}, total ->
          changeset =
            %LineItem{invoice_id: invoice.id, position: position}
            |> LineItem.changeset(line)

          case Repo.insert(changeset) do
            {:ok, item} -> total + item.quantity * item.unit_price_cents
            {:error, changeset} -> Repo.rollback(changeset)
          end
        end)

      invoice
      |> Ecto.Changeset.change(total_cents: total)
      |> Repo.update!()
      |> Repo.preload(:line_items)
    end)
  end

  @doc "Adds a line item at the end of a draft invoice."
  def add_line_item(invoice_id, attrs) do
    Repo.transaction(fn ->
      invoice = Repo.one(from i in Invoice, where: i.id == ^invoice_id, lock: "FOR UPDATE")

      cond do
        is_nil(invoice) ->
          Repo.rollback(:not_found)

        invoice.status != "draft" ->
          Repo.rollback(:not_draft)

        true ->
          position =
            Repo.one(from l in LineItem, where: l.invoice_id == ^invoice.id, select: coalesce(max(l.position), 0)) + 1

          case %LineItem{invoice_id: invoice.id, position: position} |> LineItem.changeset(attrs) |> Repo.insert() do
            {:ok, item} ->
              invoice
              |> Ecto.Changeset.change(total_cents: invoice.total_cents + item.quantity * item.unit_price_cents)
              |> Repo.update!()

              item

            {:error, changeset} ->
              Repo.rollback(changeset)
          end
      end
    end)
  end

  @doc "Marks a draft invoice as open (sent to the customer)."
  def issue_invoice(invoice_id) do
    Repo.transaction(fn ->
      invoice = Repo.one(from i in Invoice, where: i.id == ^invoice_id, lock: "FOR UPDATE")

      cond do
        is_nil(invoice) -> Repo.rollback(:not_found)
        invoice.status != "draft" -> Repo.rollback(:not_draft)
        invoice.total_cents <= 0 -> Repo.rollback(:empty)
        true -> invoice |> Ecto.Changeset.change(status: "open") |> Repo.update!()
      end
    end)
  end

  @doc "Deletes a draft invoice; its line items are deleted by the database (ON DELETE CASCADE)."
  def delete_invoice(invoice_id) do
    Repo.transaction(fn ->
      invoice = Repo.one(from i in Invoice, where: i.id == ^invoice_id, lock: "FOR UPDATE")

      cond do
        is_nil(invoice) -> Repo.rollback(:not_found)
        invoice.status != "draft" -> Repo.rollback(:not_draft)
        true -> Repo.delete!(invoice)
      end
    end)
    |> case do
      {:ok, _} -> :ok
      error -> error
    end
  end

  @doc "Open invoices that are past their due date, for the reminder e-mails."
  def overdue_invoices(today) do
    from(i in Invoice,
      where: i.status == "open" and i.due_on < ^today,
      order_by: [asc: i.due_on, asc: i.number],
      preload: [:customer, :line_items]
    )
    |> Repo.all()
  end
end
