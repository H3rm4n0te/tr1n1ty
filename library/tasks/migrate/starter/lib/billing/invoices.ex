defmodule Billing.Invoices do
  @moduledoc "Invoices and their line items."
  import Ecto.Query
  alias Billing.{Customer, Invoice, LineItem, Repo}

  @doc "Creates a draft invoice with its line items."
  def create_invoice(customer_id, attrs, lines) do
    attrs = Map.merge(attrs, %{customer_id: customer_id, status: "draft"})

    with {:ok, invoice} <- %Invoice{} |> Invoice.changeset(attrs) |> Repo.insert() do
      Enum.reduce_while(lines, {:ok, invoice}, fn line, {:ok, inv} ->
        case %LineItem{} |> LineItem.changeset(Map.put(line, :invoice_id, inv.id)) |> Repo.insert() do
          {:ok, item} ->
            total = inv.total + item.quantity * item.unit_price
            {:ok, inv} = inv |> Ecto.Changeset.change(total: total) |> Repo.update()
            {:cont, {:ok, inv}}

          {:error, changeset} ->
            {:halt, {:error, changeset}}
        end
      end)
      |> case do
        {:ok, inv} -> {:ok, Repo.preload(inv, :line_items)}
        error -> error
      end
    end
  end

  @doc "Adds a line item to a draft invoice."
  def add_line_item(invoice_id, attrs) do
    case Repo.get(Invoice, invoice_id) do
      nil ->
        {:error, :not_found}

      %Invoice{status: "draft"} = invoice ->
        with {:ok, item} <-
               %LineItem{} |> LineItem.changeset(Map.put(attrs, :invoice_id, invoice.id)) |> Repo.insert() do
          invoice
          |> Ecto.Changeset.change(total: invoice.total + item.quantity * item.unit_price)
          |> Repo.update!()

          {:ok, item}
        end

      %Invoice{} ->
        {:error, :not_draft}
    end
  end

  @doc "Marks a draft invoice as sent."
  def issue_invoice(invoice_id) do
    case Repo.get(Invoice, invoice_id) do
      nil -> {:error, :not_found}
      %Invoice{status: "draft"} = invoice -> invoice |> Ecto.Changeset.change(status: "sent") |> Repo.update()
      %Invoice{} -> {:error, :not_draft}
    end
  end

  @doc "Deletes a draft invoice and its line items."
  def delete_invoice(invoice_id) do
    case Repo.get(Invoice, invoice_id) do
      nil ->
        {:error, :not_found}

      %Invoice{status: "draft"} = invoice ->
        Repo.delete_all(from l in LineItem, where: l.invoice_id == ^invoice.id)
        Repo.delete!(invoice)
        :ok

      %Invoice{} ->
        {:error, :not_draft}
    end
  end

  @doc "Sent invoices that are past their due date, for the reminder e-mails."
  def overdue_invoices(today) do
    from(i in Invoice, where: i.status == "sent" and i.due_on <= ^today, order_by: i.number)
    |> Repo.all()
    |> Enum.map(fn invoice ->
      %{invoice | customer: Repo.get!(Customer, invoice.customer_id)}
      |> Repo.preload(:line_items)
    end)
  end
end
