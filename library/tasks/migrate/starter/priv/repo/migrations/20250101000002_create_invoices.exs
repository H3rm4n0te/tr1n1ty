defmodule Billing.Repo.Migrations.CreateInvoices do
  use Ecto.Migration

  def change do
    create table(:invoices) do
      add :customer_id, references(:customers), null: false
      add :number, :string, null: false
      add :status, :string, null: false, default: "draft"
      add :issued_on, :date, null: false
      add :due_on, :date
      add :currency, :string, size: 3, null: false, default: "EUR"
      add :total, :float, null: false, default: 0.0
      timestamps()
    end

    create index(:invoices, [:customer_id])
  end
end
