defmodule Billing.Invoice do
  use Ecto.Schema
  import Ecto.Changeset

  @statuses ~w(draft sent paid void)

  schema "invoices" do
    belongs_to :customer, Billing.Customer
    field :number, :string
    field :status, :string, default: "draft"
    field :issued_on, :date
    field :due_on, :date
    field :currency, :string, default: "EUR"
    field :total, :float, default: 0.0
    has_many :line_items, Billing.LineItem
    has_many :payments, Billing.Payment
    timestamps()
  end

  def statuses, do: @statuses

  def changeset(invoice, attrs) do
    invoice
    |> cast(attrs, [:customer_id, :number, :status, :issued_on, :due_on, :currency])
    |> validate_required([:customer_id, :number, :status, :issued_on, :currency])
    |> validate_inclusion(:status, @statuses)
    |> validate_length(:currency, is: 3)
  end
end
