defmodule Billing.Repo.Migrations.CreateLineItems do
  use Ecto.Migration

  def change do
    create table(:line_items) do
      add :invoice_id, references(:invoices), null: false
      add :description, :string, null: false
      add :quantity, :integer, null: false
      add :unit_price, :float, null: false
      timestamps()
    end

    create index(:line_items, [:invoice_id])
  end
end
