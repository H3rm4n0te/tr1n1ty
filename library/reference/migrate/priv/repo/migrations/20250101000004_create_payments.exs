defmodule Billing.Repo.Migrations.CreatePayments do
  use Ecto.Migration

  def change do
    create table(:payments) do
      add :invoice_id, references(:invoices), null: false
      add :amount, :float, null: false
      # local wall-clock time of the shop (Europe/Berlin), no time zone stored
      add :paid_at, :naive_datetime, null: false
      add :method, :string, null: false
      timestamps()
    end

    create index(:payments, [:invoice_id])
  end
end
