defmodule Billing.LineItem do
  use Ecto.Schema
  import Ecto.Changeset

  schema "line_items" do
    belongs_to :invoice, Billing.Invoice
    field :position, :integer
    field :description, :string
    field :quantity, :integer
    field :unit_price_cents, :integer
    timestamps()
  end

  def changeset(line_item, attrs) do
    line_item
    |> cast(attrs, [:description, :quantity, :unit_price_cents])
    |> validate_required([:description, :quantity, :unit_price_cents])
    |> validate_number(:quantity, greater_than: 0)
    |> check_constraint(:quantity, name: :line_items_quantity_must_be_positive, message: "must be greater than 0")
    |> unique_constraint([:invoice_id, :position])
  end
end
