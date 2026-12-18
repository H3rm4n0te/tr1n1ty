defmodule Billing.Payment do
  use Ecto.Schema
  import Ecto.Changeset

  @methods ~w(card transfer cash)

  schema "payments" do
    belongs_to :invoice, Billing.Invoice
    field :amount, :float
    # shop-local wall-clock time (Europe/Berlin)
    field :paid_at, :naive_datetime
    field :method, :string
    timestamps()
  end

  def changeset(payment, attrs) do
    payment
    |> cast(attrs, [:invoice_id, :amount, :paid_at, :method])
    |> validate_required([:invoice_id, :amount, :paid_at, :method])
    |> validate_inclusion(:method, @methods)
  end
end
