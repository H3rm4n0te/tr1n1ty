defmodule Billing.Customer do
  use Ecto.Schema
  import Ecto.Changeset

  schema "customers" do
    field :name, :string
    field :email, :string
    has_many :invoices, Billing.Invoice
    timestamps()
  end

  def changeset(customer, attrs) do
    customer
    |> cast(attrs, [:name, :email])
    |> update_change(:email, &(&1 |> String.trim() |> String.downcase()))
    |> validate_required([:name, :email])
    |> validate_format(:email, ~r/^[^@\s]+@[^@\s]+$/)
    |> unique_constraint(:email)
  end
end
