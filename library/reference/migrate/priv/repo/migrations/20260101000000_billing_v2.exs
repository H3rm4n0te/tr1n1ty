defmodule Billing.Repo.Migrations.BillingV2 do
  use Ecto.Migration

  # v1 -> v2. Merging duplicate customers loses data, so this step cannot be rolled back.

  def up do
    # customers: normalize e-mails, merge duplicates into the oldest row
    execute "UPDATE customers SET email = lower(btrim(email))"

    execute """
    UPDATE invoices i SET customer_id = k.keep_id
    FROM (SELECT id, min(id) OVER (PARTITION BY email) AS keep_id FROM customers) k
    WHERE i.customer_id = k.id AND k.id <> k.keep_id
    """

    execute "DELETE FROM customers c USING customers d WHERE c.email = d.email AND c.id > d.id"
    create unique_index(:customers, [:email])

    # invoices: statuses, unique numbers
    execute """
    UPDATE invoices SET status =
      CASE lower(btrim(status))
        WHEN 'sent' THEN 'open'
        WHEN 'cancelled' THEN 'void'
        WHEN 'canceled' THEN 'void'
        ELSE lower(btrim(status))
      END
    """

    create constraint(:invoices, :invoices_status_must_be_valid,
             check: "status IN ('draft', 'open', 'paid', 'void')")

    create unique_index(:invoices, [:number])

    # line items: drop empty lines, money as integer cents
    execute "DELETE FROM line_items WHERE quantity <= 0"

    alter table(:line_items) do
      add :unit_price_cents, :bigint
    end

    execute "UPDATE line_items SET unit_price_cents = round(unit_price::numeric * 100)"

    alter table(:line_items) do
      modify :unit_price_cents, :bigint, null: false
      remove :unit_price
    end

    alter table(:invoices) do
      add :total_cents, :bigint, null: false, default: 0
    end

    execute """
    UPDATE invoices i SET total_cents = s.total
    FROM (SELECT invoice_id, sum(quantity * unit_price_cents) AS total FROM line_items GROUP BY invoice_id) s
    WHERE s.invoice_id = i.id
    """

    alter table(:invoices) do
      remove :total
    end

    # payments: money as integer cents
    alter table(:payments) do
      add :amount_cents, :bigint
    end

    execute "UPDATE payments SET amount_cents = round(amount::numeric * 100)"

    alter table(:payments) do
      modify :amount_cents, :bigint, null: false
      remove :amount
    end
  end

  def down do
    raise Ecto.MigrationError, "migration to schema v2 cannot be rolled back (customers were merged)"
  end
end
