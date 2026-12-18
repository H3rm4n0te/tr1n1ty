defmodule Billing.TestDB do
  @moduledoc """
  Helpers for tests that need a database in a given schema version.

  Schema versions are ranges of migration versions (see TASK.md):
  v1 = the migrations up to #{20250101000004}, v2 = every migration up to `v2()`,
  v3 = every migration up to `v3()`.
  """
  alias Billing.Repo

  def v1, do: 20250101000004
  def v2, do: 20260101235959
  def v3, do: 20260301235959
  def v3_first, do: 20260301000000

  def migrations_path, do: Application.app_dir(:billing, "priv/repo/migrations")

  @doc "Drops everything (tables, data, schema_migrations)."
  def reset! do
    Repo.query!("DROP SCHEMA public CASCADE", [], log: false)
    Repo.query!("CREATE SCHEMA public", [], log: false)
    :ok
  end

  @doc "Runs all pending migrations up to and including `version`."
  def migrate!(version) do
    quiet_reloads()
    Ecto.Migrator.run(Repo, migrations_path(), :up, to: version, log: false)
  end

  @doc "Rolls back every applied migration whose version is >= `version`."
  def rollback!(version) do
    quiet_reloads()
    Ecto.Migrator.run(Repo, migrations_path(), :down, to: version, log: false)
  end

  # the migrator loads the migration files again on every run
  defp quiet_reloads, do: Code.put_compiler_option(:ignore_module_conflict, true)

  @doc "Fresh database at `version`."
  def fresh!(version) do
    reset!()
    migrate!(version)
  end

  def query!(sql, params \\ []), do: Repo.query!(sql, params, log: false)

  @doc "Rows of `sql` as lists."
  def rows(sql, params \\ []), do: query!(sql, params).rows

  @doc "Executes a SQL file of plain statements (no parameters), e.g. a seed."
  def load_sql!(sql) do
    sql
    |> String.split("\n")
    |> Enum.reject(&String.starts_with?(String.trim_leading(&1), "--"))
    |> Enum.join("\n")
    |> String.split(~r/;\s*(\n|$)/, trim: true)
    |> Enum.map(&String.trim/1)
    |> Enum.reject(&(&1 == ""))
    |> Enum.each(&query!/1)
  end

  @doc "Column name => {data_type, is_nullable, column_default} for a table."
  def columns(table) do
    rows(
      """
      SELECT column_name, data_type, is_nullable, column_default
      FROM information_schema.columns WHERE table_schema = 'public' AND table_name = $1
      """,
      [table]
    )
    |> Map.new(fn [name, type, null, default] -> {name, {type, null, default}} end)
  end

  @doc "Constraint name => definition, for a table."
  def constraints(table) do
    rows(
      """
      SELECT con.conname, pg_get_constraintdef(con.oid)
      FROM pg_constraint con JOIN pg_class rel ON rel.oid = con.conrelid
      JOIN pg_namespace ns ON ns.oid = rel.relnamespace
      WHERE ns.nspname = 'public' AND rel.relname = $1
      """,
      [table]
    )
    |> Map.new(fn [name, def] -> {name, def} end)
  end

  @doc "Index name => definition, for a table."
  def indexes(table) do
    rows("SELECT indexname, indexdef FROM pg_indexes WHERE schemaname = 'public' AND tablename = $1", [table])
    |> Map.new(fn [name, def] -> {name, def} end)
  end

  @doc "Counts the Repo queries made while `fun` runs (from any process). Returns {result, count}."
  def count_queries(fun) do
    counter = :counters.new(1, [])
    id = "count-queries-#{System.unique_integer([:positive])}"
    :telemetry.attach(id, [:billing, :repo, :query], fn _, _, _, c -> :counters.add(c, 1, 1) end, counter)

    try do
      result = fun.()
      {result, :counters.get(counter, 1)}
    after
      :telemetry.detach(id)
    end
  end
end
