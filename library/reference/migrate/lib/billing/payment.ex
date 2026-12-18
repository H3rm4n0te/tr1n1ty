defmodule Billing.Payment do
  use Ecto.Schema
  import Ecto.Changeset

  @methods ~w(card transfer cash)

  schema "payments" do
    belongs_to :invoice, Billing.Invoice
    field :amount_cents, :integer
    field :paid_at, :utc_datetime
    field :method, :string
    timestamps()
  end

  def changeset(payment, attrs) do
    payment
    |> cast(attrs, [:amount_cents, :paid_at, :method])
    |> validate_required([:amount_cents, :paid_at, :method])
    |> validate_number(:amount_cents, greater_than: 0)
    |> validate_inclusion(:method, @methods)
    |> check_constraint(:amount_cents, name: :payments_amount_must_be_positive, message: "must be greater than 0")
  end
end
