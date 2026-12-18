defmodule Billing.LineItem do
  use Ecto.Schema
  import Ecto.Changeset

  schema "line_items" do
    belongs_to :invoice, Billing.Invoice
    field :description, :string
    field :quantity, :integer
    field :unit_price, :float
    timestamps()
  end

  def changeset(line_item, attrs) do
    line_item
    |> cast(attrs, [:invoice_id, :description, :quantity, :unit_price])
    |> validate_required([:invoice_id, :description, :quantity, :unit_price])
  end
end
