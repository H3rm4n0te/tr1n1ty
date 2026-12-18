defmodule Billing.GradeFormatter do
  @moduledoc false
  use GenServer

  def init(_opts), do: {:ok, System.get_env("GRADE_RESULTS")}

  def handle_cast({:test_finished, %ExUnit.Test{} = test}, path) do
    {status, note} =
      case test.state do
        nil -> {"pass", ""}
        {:failed, [{kind, reason, stack} | _]} -> {"fail", Exception.format_banner(kind, reason, stack)}
        {:failed, other} -> {"fail", inspect(other)}
        {:invalid, mod} -> {"error", "setup_all failed in #{inspect(mod)}"}
        other -> {"skip", inspect(other)}
      end

    note = note |> String.replace(~r/\s+/, " ") |> String.slice(0, 300)

    if path do
      File.write!(path, Jason.encode!(%{name: Atom.to_string(test.name), status: status, note: note}) <> "\n", [:append])
    end

    {:noreply, path}
  end

  def handle_cast(_event, path), do: {:noreply, path}
end

ExUnit.start(formatters: [ExUnit.CLIFormatter, Billing.GradeFormatter], timeout: 30_000, max_cases: 1)
