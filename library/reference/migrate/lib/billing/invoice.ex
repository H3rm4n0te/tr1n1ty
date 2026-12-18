defmodule Billing.Invoice do
  use Ecto.Schema
  import Ecto.Changeset

  @statuses ~w(draft open paid void)

  schema "invoices" do
    belongs_to :customer, Billing.Customer
    field :number, :string
    field :status, :string, default: "draft"
    field :issued_on, :date
    field :due_on, :date
    field :currency, :string, default: "EUR"
    field :total_cents, :integer, default: 0
    field :paid_cents, :integer, default: 0
    has_many :line_items, Billing.LineItem, preload_order: [asc: :position]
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
    |> unique_constraint(:number)
    |> foreign_key_constraint(:customer_id)
    |> check_constraint(:status, name: :invoices_status_must_be_valid)
  end
end
