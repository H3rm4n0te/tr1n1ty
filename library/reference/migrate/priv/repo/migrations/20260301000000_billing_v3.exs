defmodule Billing.Repo.Migrations.BillingV3 do
  use Ecto.Migration

  # v2 -> v3. Fully reversible.

  def up do
    # payments.paid_at: shop-local wall-clock time (Europe/Berlin) -> UTC
    execute "UPDATE payments SET paid_at = (paid_at AT TIME ZONE 'Europe/Berlin') AT TIME ZONE 'UTC'"

    create constraint(:payments, :payments_amount_must_be_positive, check: "amount_cents > 0")

    # invoices.paid_cents
    alter table(:invoices) do
      add :paid_cents, :bigint, null: false, default: 0
    end

    execute """
    UPDATE invoices i SET paid_cents = s.paid
    FROM (SELECT invoice_id, sum(amount_cents) AS paid FROM payments GROUP BY invoice_id) s
    WHERE s.invoice_id = i.id
    """

    create constraint(:invoices, :invoices_paid_cents_within_total,
             check: "paid_cents >= 0 AND paid_cents <= total_cents")

    create index(:invoices, [:customer_id, :issued_on])

    # line_items.position
    alter table(:line_items) do
      add :position, :integer
    end

    execute """
    UPDATE line_items l SET position = r.pos
    FROM (SELECT id, row_number() OVER (PARTITION BY invoice_id ORDER BY id) AS pos FROM line_items) r
    WHERE r.id = l.id
    """

    alter table(:line_items) do
      modify :position, :integer, null: false
    end

    create unique_index(:line_items, [:invoice_id, :position])
    create constraint(:line_items, :line_items_quantity_must_be_positive, check: "quantity > 0")

    execute "ALTER TABLE line_items DROP CONSTRAINT line_items_invoice_id_fkey"

    execute """
    ALTER TABLE line_items ADD CONSTRAINT line_items_invoice_id_fkey
      FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
    """
  end

  def down do
    execute "ALTER TABLE line_items DROP CONSTRAINT line_items_invoice_id_fkey"
    execute "ALTER TABLE line_items ADD CONSTRAINT line_items_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES invoices(id)"

    drop constraint(:line_items, :line_items_quantity_must_be_positive)
    drop index(:line_items, [:invoice_id, :position])

    alter table(:line_items) do
      remove :position
    end

    drop index(:invoices, [:customer_id, :issued_on])
    drop constraint(:invoices, :invoices_paid_cents_within_total)

    alter table(:invoices) do
      remove :paid_cents
    end

    drop constraint(:payments, :payments_amount_must_be_positive)
    execute "UPDATE payments SET paid_at = (paid_at AT TIME ZONE 'UTC') AT TIME ZONE 'Europe/Berlin'"
  end
end
